package com.stephensookra.everyheir.core

/*
 * The nearest-degree rule, ported from plan_by_degree in src/everyheir/engine.py: who takes an
 * estate that no spouse and no line of descent takes, by O.C.G.A. 53-2-1(c)(4) to (c)(8), with
 * the half-blood counted as the whole-blood ((b)(2)). The same classes in the same order, the same
 * shares, the same reasons and sentences. The Swift core's Degree.swift is the same port.
 */

/**
 * One remote_kin.cypher row: a relative reached by one path up from the decedent to a common
 * ancestor ([up], from the decedent) and one path down from that ancestor to the relative ([down],
 * from the ancestor; only the ancestor when the relative is the ancestor).
 */
data class RemoteKin(
    val id: String,
    val name: String,
    val status: String,
    val up: List<String>,
    val down: List<String>,
    val birthUnrecorded: Boolean = false,
) {
    val rise: Int get() = up.size - 1
    val fall: Int get() = down.size - 1
}

/** An heir who takes through a half-blood head, and the person that head shares one parent with. */
data class HalfBlood(val heir: String, val head: String, val other: String)

/** Who takes under the nearest-degree rule, and what the shares rest on. */
class DegreePlan(
    val shares: List<PlannedShare>,
    /** The row each heir is reached by: its CHILD_OF links up to the common ancestor and down. */
    val paths: Map<String, RemoteKin>,
    /** In share order, as the engine's dict keeps them. */
    val halfBlood: List<HalfBlood>,
) {
    // The engine compares two plans as dataclasses: its half-blood dict ignores order.
    override fun equals(other: Any?): Boolean =
        other is DegreePlan && shares == other.shares && paths == other.paths &&
            halfBlood.associateBy { it.heir } == other.halfBlood.associateBy { it.heir }

    override fun hashCode(): Int = shares.hashCode() * 31 + paths.hashCode()
}

sealed interface DegreeOutcome {
    data class Ok(val plan: DegreePlan) : DegreeOutcome
    data class Refused(val reasons: List<Reason>) : DegreeOutcome
}

object Degree {
    const val nearestDegree = "nearest-degree"
    const val parentsQuote = "parents-second-degree"
    const val siblingsQuote = "siblings-third-degree"
    const val niecesAndNephewsQuote = "nieces-and-nephews"
    const val grandparentsQuote = "grandparents-fourth-degree"
    const val unclesAndAuntsQuote = "uncles-and-aunts-fifth-degree"
    const val firstCousinsQuote = "first-cousins"
    const val remoteDegreesQuote = "remote-degrees"
    const val halfBloodQuote = "half-blood"
    const val afterBornQuote = "after-born-children"

    /** The engine's by_degree: does this era settle a death with no spouse and no line of descent by degree? */
    fun byDegree(era: Era): Boolean = nearestDegree in era.quoteIds

    /** The engine's _blocked: why these relatives can't be counted. */
    private fun blocked(ids: List<String>, status: Map<String, String>, names: Map<String, String>, who: String): List<Reason> =
        ids.mapNotNull { kin ->
            when (status[kin]) {
                "unclear" -> Settle.unclear(names.getValue(kin), who)
                "birth_unclear" -> Reason("birth_unclear", "${names.getValue(kin)}'s birth date range overlaps $who's death")
                "born_after" -> Reason("born_after", "${names.getValue(kin)} was born after $who died")
                else -> null
            }
        }

    /**
     * The engine's plan_by_degree: parents, then siblings (the descendants of a dead sibling per
     * stirpes, or, when no sibling survives, the nieces and nephews in equal shares), then
     * grandparents, then uncles and aunts (the children of a dead one per stirpes, or, when none
     * survives, the first cousins), then the surviving relatives with the fewest steps up to a
     * common ancestor and down.
     */
    fun planByDegree(decedent: String, who: String, rows: List<RemoteKin>): DegreeOutcome {
        val names = HashMap<String, String>()
        val status = HashMap<String, String>()
        val first = LinkedHashMap<String, RemoteKin>()
        for (r in rows) {
            names[r.id] = r.name
            status[r.id] = r.status
            first.putIfAbsent(r.id, r)
        }

        fun at(rise: Int, fall: Int): List<String> =
            Settle.codePointSorted(rows.filter { it.rise == rise && it.fall == fall }.map { it.id }.toSet())
        fun equal(ids: List<String>, quote: String): List<PlannedShare> =
            ids.map { PlannedShare(it, Rational.reciprocal(ids.size), quote) }
        fun allPredeceased(ids: List<String>): Boolean = ids.all { status[it] == "predeceased" }
        fun between(path: List<String>): List<String> = if (path.size > 2) path.subList(1, path.size - 1) else emptyList()

        val parents = at(1, 0)
        val grandparents = at(2, 0)
        val parentsOf = parents.associateWith { p ->
            rows.filter { it.rise == 2 && it.fall == 1 && it.id == p }.map { it.down[0] }.toSet()
        }

        // The row a share passes down: the first whose people between the common ancestor and the
        // heir all died first.
        fun counted(heir: String): RemoteKin =
            rows.firstOrNull { it.id == heir && allPredeceased(between(it.down)) } ?: first.getValue(heir)

        fun done(shares: List<PlannedShare>, half: List<HalfBlood>): DegreeOutcome {
            val paths = LinkedHashMap<String, RemoteKin>()
            for (s in shares) paths[s.heir] = counted(s.heir)
            return DegreeOutcome.Ok(DegreePlan(shares, paths, half))
        }

        // (c)(4) parents.
        blocked(parents, status, names, who).takeIf { it.isNotEmpty() }?.let { return DegreeOutcome.Refused(it) }
        val aliveParents = parents.filter { status[it] == "survives" }
        if (aliveParents.isNotEmpty()) return done(equal(aliveParents, parentsQuote), emptyList())

        // The heads under one root and the descendants of each dead head who could take, keyed by
        // parent, down to [deepest] steps from the root (null: no limit).
        fun tree(rise: Int, heads: List<String>, deepest: Int? = null): Pair<Map<String, List<Kin>>, List<Reason>> {
            val children = LinkedHashMap<String, MutableList<Kin>>()
            children[""] = heads.map { Kin(it, names.getValue(it), status.getValue(it)) }.toMutableList()
            val below = LinkedHashMap<String, MutableSet<String>>()
            for (r in rows) {
                if (r.rise == rise && r.fall >= 2 && r.down[1] in heads &&
                    (deepest == null || r.fall <= deepest) && allPredeceased(between(r.down))
                ) {
                    below.getOrPut(r.id) { LinkedHashSet() }.add(r.down[r.down.size - 2])
                }
            }
            for ((kin, seen) in below) if (kin in heads) seen.add("")

            fun reachable(kin: String): Boolean {
                if (status[kin] != "predeceased") return true
                if (deepest != null && kin !in heads) return false
                return rows.any { r ->
                    kin in between(r.down) && status[r.id] != "predeceased" &&
                        allPredeceased(r.down.subList(r.down.indexOf(kin), r.down.size - 1)) &&
                        (deepest == null || r.down[r.down.size - 2] == kin)
                }
            }

            val reasons = Settle.codePointSorted(below.keys).filter { below.getValue(it).size > 1 && reachable(it) }.map {
                Reason("two_lines_of_descent", "${names.getValue(it)} descends from $who's kin by two lines")
            }
            for ((kin, seen) in below) {
                if (seen.size != 1) continue
                val parent = seen.first()
                children.getOrPut(parent) { mutableListOf() }.add(Kin(kin, names.getValue(kin), status.getValue(kin), parent = parent))
            }
            for (kins in children.values) kins.sortWith { a, b -> Settle.codePointCompare(a.id, b.id) }
            return children to reasons
        }

        // Everyone under [parent] whose share could matter, down to [depth] levels.
        fun reached(children: Map<String, List<Kin>>, parent: String, depth: Int?): List<String> {
            val out = mutableListOf<String>()
            for (kin in children[parent].orEmpty()) {
                out += kin.id
                if (kin.status == "predeceased" && (depth == null || depth > 1)) {
                    out += reached(children, kin.id, depth?.minus(1))
                }
            }
            return out
        }

        // Each head who shares only one parent with the person they're a sibling of.
        fun halfHeads(heads: List<String>, rise: Int): Map<String, String> {
            val half = LinkedHashMap<String, String>()
            for (head in heads) {
                val sideways = rows.filter { it.id == head && it.rise == rise && it.fall == 1 }
                val via = sideways.map { if (rise == 2) it.up[it.up.size - 2] else decedent }.toSet()
                val shared = sideways.map { it.down[0] }.toSet()
                for (person in Settle.codePointSorted(via)) {
                    val own = if (rise == 2) parentsOf[person].orEmpty() else parents.toSet()
                    if (own.size == 2 && (shared intersect own).size == 1) half[head] = person
                }
            }
            return half
        }

        // The head an heir takes through.
        fun through(heir: String, heads: List<String>, children: Map<String, List<Kin>>): String? =
            heads.firstOrNull { heir == it || heir in reached(children, it, null) }

        fun halfList(
            shares: List<PlannedShare>,
            heads: List<String>,
            children: Map<String, List<Kin>>,
            halves: Map<String, String>,
        ): List<HalfBlood> {
            val out = LinkedHashMap<String, HalfBlood>()
            for (s in shares) {
                val head = through(s.heir, heads, children) ?: continue
                val other = halves[head] ?: continue
                out[s.heir] = HalfBlood(s.heir, head, other)
            }
            return out.values.toList()
        }

        // (c)(5) siblings, then nieces and nephews.
        val siblings = at(1, 1)
        val (kids, siblingReasons) = tree(1, siblings)
        if (siblingReasons.isNotEmpty()) return DegreeOutcome.Refused(siblingReasons)
        blocked(reached(kids, "", null), status, names, who).takeIf { it.isNotEmpty() }?.let { return DegreeOutcome.Refused(it) }
        if (Settle.liveLines("", kids).isNotEmpty()) {
            val shares = mutableListOf<PlannedShare>()
            fun give(parent: String, amount: Rational, quote: String) {
                val heirs = Settle.liveLines(parent, kids)
                for (kin in heirs) {
                    if (kin.status == "survives") shares += PlannedShare(kin.id, amount.dividedBy(heirs.size), quote)
                    else give(kin.id, amount.dividedBy(heirs.size), quote)
                }
            }
            if (kids.getValue("").any { it.status == "survives" }) {
                give("", Rational.one, siblingsQuote)
            } else {
                val nieces = kids.getValue("").flatMap { sibling ->
                    kids[sibling.id].orEmpty().filter {
                        it.status == "survives" || (it.status == "predeceased" && Settle.liveLines(it.id, kids).isNotEmpty())
                    }
                }
                for (kin in nieces) {
                    val part = Rational.reciprocal(nieces.size)
                    if (kin.status == "survives") shares += PlannedShare(kin.id, part, niecesAndNephewsQuote)
                    else give(kin.id, part, niecesAndNephewsQuote)
                }
            }
            return done(shares, halfList(shares, siblings, kids, halfHeads(siblings, 1)))
        }

        // (c)(6) grandparents.
        blocked(grandparents, status, names, who).takeIf { it.isNotEmpty() }?.let { return DegreeOutcome.Refused(it) }
        val aliveGrandparents = grandparents.filter { status[it] == "survives" }
        if (aliveGrandparents.isNotEmpty()) return done(equal(aliveGrandparents, grandparentsQuote), emptyList())

        // (c)(7) uncles and aunts, then first cousins.
        val uncles = at(2, 1).filter { it !in parents }
        val (cousinTree, uncleReasons) = tree(2, uncles, 2)
        if (uncleReasons.isNotEmpty()) return DegreeOutcome.Refused(uncleReasons)
        blocked(reached(cousinTree, "", 2), status, names, who).takeIf { it.isNotEmpty() }?.let { return DegreeOutcome.Refused(it) }
        val halves = halfHeads(uncles, 2)
        if (uncles.any { status[it] == "survives" }) {
            val shares = mutableListOf<PlannedShare>()
            val heads = uncles.filter { u ->
                status[u] == "survives" || cousinTree[u].orEmpty().any { it.status == "survives" }
            }
            for (head in heads) {
                val part = Rational.reciprocal(heads.size)
                if (status[head] == "survives") {
                    shares += PlannedShare(head, part, unclesAndAuntsQuote)
                    continue
                }
                val takers = cousinTree[head].orEmpty().filter { it.status == "survives" }.map { it.id }
                shares += takers.map { PlannedShare(it, part.dividedBy(takers.size), unclesAndAuntsQuote) }
            }
            return done(shares, halfList(shares, uncles, cousinTree, halves))
        }
        val cousins = Settle.codePointSorted(
            uncles.flatMap { u -> cousinTree[u].orEmpty().filter { it.status == "survives" }.map { it.id } }.toSet(),
        )
        if (cousins.isNotEmpty()) {
            val shares = equal(cousins, firstCousinsQuote)
            return done(shares, halfList(shares, uncles, cousinTree, halves))
        }

        // (c)(8) the more remote degrees: the fewest steps up to a common ancestor and down.
        val degree = LinkedHashMap<String, Int>()
        for (r in rows) degree[r.id] = minOf(degree[r.id] ?: (r.rise + r.fall), r.rise + r.fall)
        val survivors = degree.keys.filter { status[it] == "survives" }
        val nearest = survivors.minOfOrNull { degree.getValue(it) }
        val blocking = setOf("unclear", "birth_unclear", "born_after")
        val doubtful = Settle.codePointSorted(
            degree.keys.filter { status.getValue(it) in blocking && (nearest == null || degree.getValue(it) <= nearest) },
        )
        blocked(doubtful, status, names, who).takeIf { it.isNotEmpty() }?.let { return DegreeOutcome.Refused(it) }
        if (nearest == null) {
            return DegreeOutcome.Refused(
                listOf(Reason("no_heirs_in_scope", "no spouse, descendant or other relative in the record survived $who")),
            )
        }
        val takers = Settle.codePointSorted(survivors.filter { degree.getValue(it) == nearest })
        val paths = LinkedHashMap<String, RemoteKin>()
        for (kin in takers) paths[kin] = rows.filter { it.id == kin }.minBy { it.rise + it.fall }
        return DegreeOutcome.Ok(DegreePlan(equal(takers, remoteDegreesQuote), paths, emptyList()))
    }
}
