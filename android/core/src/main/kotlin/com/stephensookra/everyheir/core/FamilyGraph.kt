package com.stephensookra.everyheir.core

/**
 * A refusal, as the web's ReplayRefusal carries one: the death it is about (null for a fact that
 * could not be entered), its codes, and the engine's sentence for each code where it has one.
 */
class StateStop(
    val death: String?,
    val codes: List<String>,
    val messages: List<String> = emptyList(),
) : Exception("refused${death?.let { " $it" }.orEmpty()}: ${codes.joinToString()}")

internal fun refusal(x: String?, code: String, message: String? = null) =
    StateStop(x, listOf(code), listOfNotNull(message))

/** Relate's 64-bit integers overflowed: the store answers "integer out of range". */
internal class IntegerOutOfRange : Exception("integer out of range")

/**
 * The rules a partition's graph holds: Georgia's eras and survivorship rule, or one other state's
 * eras. They are the Rule nodes the web loads into each state's graph.
 */
internal sealed interface PartitionRules {
    data class Georgia(val rules: GeorgiaRules) : PartitionRules
    data class Other(val state: String, val eras: List<StateEra>) : PartitionRules

    /** The ids of the rule eras a death range touches, in start order (death_context.cypher). */
    fun touching(from: CivilDate, to: CivilDate): List<String> = when (this) {
        is Georgia -> rules.eras.filter { it.start <= to && (it.endBefore == null || from < it.endBefore) }.map { it.id }
        is Other -> eras.sortedBy { it.start }.filter { it.start <= to && (it.endBefore == null || from < it.endBefore) }.map { it.id }
    }

    /** The statute a share cites and its era's title, as path_citations.cypher reads them. */
    fun citation(rule: String, quote: String): Pair<Statute, String>? = when (this) {
        is Georgia -> rules.statute(rule, quote)?.let { it to rules.titles.getValue(rule) }
        is Other -> eras.firstOrNull { it.id == rule }?.let { era -> era.quotes.firstOrNull { it.id == quote }?.let { it to era.title } }
    }
}

internal class GraphPerson(
    val id: String,
    val name: String,
    val bornFrom: CivilDate?,
    val bornTo: CivilDate?,
    val diedFrom: CivilDate?,
    val diedTo: CivilDate?,
    val aliveOn: CivilDate?,
    val sex: String?,
    val spouseElection: String?,
) {
    var descendantsComplete: Boolean? = null
    var specialRightsResolved: Boolean? = null
    var alabamaParentsComplete: Boolean? = null
    var alabamaSurvivalConfirmed: Boolean? = null

    fun copy() = GraphPerson(id, name, bornFrom, bornTo, diedFrom, diedTo, aliveOn, sex, spouseElection).also {
        it.descendantsComplete = descendantsComplete
        it.specialRightsResolved = specialRightsResolved
        it.alabamaParentsComplete = alabamaParentsComplete
        it.alabamaSurvivalConfirmed = alabamaSurvivalConfirmed
    }
}

internal data class Held(val person: String, val tract: String, val num: Long, val den: Long)

internal data class Passed(
    val from: String,
    val to: String,
    val num: Long,
    val den: Long,
    val rule: String,
    val quote: String,
    val diedFrom: CivilDate,
    val diedTo: CivilDate,
)

internal data class GraphTract(val id: String, val name: String, val yes: List<String>? = null, val no: List<String>? = null)

/** One holdings row (holdings.cypher). */
internal data class OwnerRow(val owner: String, val name: String, val num: Long, val den: Long, val paths: Long, val diedUnsettled: Boolean)

/** One path behind an owner's holding (owner_path_steps.cypher): the first holder's share and each step. */
internal data class OwnerPathRow(val owner: String, val start: String, val heldNum: Long, val heldDen: Long, val ids: List<String>, val steps: List<Passed>)

/**
 * One state's family graph in memory. Each read below answers what the Cypher statement it names
 * answers on the web's Relate graph, with the same bounds (30 generations, 30 deaths in a row) and
 * the same order, so the state worksheet reads the same rows the web worker reads.
 */
internal class FamilyGraph(val rules: PartitionRules) {
    val people = LinkedHashMap<String, GraphPerson>()
    val childOf = mutableListOf<Pair<String, String>>()
    val married = mutableListOf<Pair<String, String>>()
    val diedWith = mutableListOf<Pair<String, String>>()
    val held = mutableListOf<Held>()
    val tracts = LinkedHashMap<String, GraphTract>()
    val passed = mutableListOf<Passed>()
    val settledUnder = LinkedHashMap<String, String>()

    fun copy(): FamilyGraph = FamilyGraph(rules).also { g ->
        people.forEach { (id, p) -> g.people[id] = p.copy() }
        g.childOf += childOf
        g.married += married
        g.diedWith += diedWith
        g.held += held
        g.tracts.putAll(tracts)
        g.passed += passed
        g.settledUnder.putAll(settledUnder)
    }

    fun person(id: String): GraphPerson? = people[id]
    fun name(id: String): String = people[id]?.name ?: id

    private fun childrenOf(parent: String): List<String> = childOf.filter { it.second == parent }.map { it.first }
    private fun parentsOf(child: String): List<String> = childOf.filter { it.first == child }.map { it.second }

    /** Whether [k] descends from [d] within 30 generations, the reachability test the state statements use. */
    fun descendsFrom(k: String, d: String, bound: Int = 30): Boolean {
        var frontier = setOf(k)
        val seen = mutableSetOf<String>()
        repeat(bound) {
            frontier = frontier.flatMap { parentsOf(it) }.filter { seen.add(it) }.toSet()
            if (d in frontier) return true
            if (frontier.isEmpty()) return false
        }
        return false
    }

    fun diedWith(a: String, b: String): Boolean = diedWith.any { (p, q) -> (p == a && q == b) || (p == b && q == a) }

    /** deaths.cypher: every recorded death, by date, then name, then id. */
    fun deaths(): List<String> = people.values.filter { it.diedFrom != null }.sortedWith(
        compareBy<GraphPerson>({ it.diedFrom }, { it.diedTo }).thenComparing({ it.name }, Settle::codePointCompare)
            .thenComparing({ it.id }, Settle::codePointCompare),
    ).map { it.id }

    fun settled(x: String): Boolean = passed.any { it.from == x } || x in settledUnder

    /** The status CASE that descendants.cypher and remote_kin.cypher share. */
    private fun bloodStatus(r: GraphPerson, x: GraphPerson): String {
        val from = x.diedFrom
        val to = x.diedTo
        return when {
            r.diedTo != null && from != null && r.diedTo < from -> "predeceased"
            r.bornFrom != null && to != null && r.bornFrom > to -> "born_after"
            r.bornTo != null && from != null && r.bornTo >= from -> "birth_unclear"
            r.diedFrom != null && to != null && r.diedFrom > to -> "survives"
            r.aliveOn != null && to != null && r.aliveOn > to -> "survives"
            diedWith(r.id, x.id) -> "simultaneous"
            else -> "unclear"
        }
    }

    /** spouses.cypher. */
    fun spouses(x: String): List<Kin> {
        val me = people.getValue(x)
        return married.mapNotNull { (a, b) -> if (a == x) b else if (b == x) a else null }.map { id ->
            val s = people.getValue(id)
            val status = when {
                s.bornFrom != null && me.diedTo != null && s.bornFrom > me.diedTo -> "born_after"
                s.diedTo != null && me.diedFrom != null && s.diedTo < me.diedFrom -> "predeceased"
                s.diedFrom != null && me.diedTo != null && s.diedFrom > me.diedTo -> "survives"
                s.aliveOn != null && me.diedTo != null && s.aliveOn > me.diedTo -> "survives"
                diedWith(s.id, x) -> "simultaneous"
                else -> "unclear"
            }
            Kin(s.id, s.name, status, sex = s.sex, bornFrom = s.bornFrom, bornTo = s.bornTo)
        }.sortedWith { a, b -> Settle.codePointCompare(a.id, b.id) }
    }

    /** descendants.cypher: one row per path, through people who died first or with the decedent. */
    fun descendants(x: String): List<Kin> {
        val me = people.getValue(x)
        val rows = mutableListOf<Kin>()
        fun walk(node: String, depth: Int) {
            for (child in childrenOf(node)) {
                val d = people.getValue(child)
                rows += Kin(d.id, d.name, bloodStatus(d, me), node, depth, birthUnrecorded = d.bornFrom == null)
                val passes = (d.diedTo != null && me.diedFrom != null && d.diedTo < me.diedFrom) || diedWith(d.id, x)
                if (depth < 30 && passes) walk(child, depth + 1)
            }
        }
        walk(x, 1)
        return rows.sortedWith(
            compareBy<Kin> { it.depth }.thenComparing({ it.id }, Settle::codePointCompare)
                .thenComparing({ it.parent.orEmpty() }, Settle::codePointCompare),
        )
    }

    /** descent_over_bound.cypher: anyone 31 CHILD_OF steps below. */
    fun descentOverBound(x: String): Boolean {
        fun down(node: String, depth: Int): Boolean =
            if (depth == 31) true else childrenOf(node).any { down(it, depth + 1) }
        return down(x, 0)
    }

    /** remote_kin.cypher: every relative through a common ancestor, ordered as the statement orders them. */
    fun remoteKin(x: String): List<RemoteKin> {
        val me = people.getValue(x)
        val ups = mutableListOf<List<String>>()
        fun up(path: List<String>) {
            if (path.size > 31) return
            if (path.size > 1) ups += path
            for (parent in parentsOf(path.last())) up(path + parent)
        }
        up(listOf(x))
        val rows = mutableListOf<Pair<String, RemoteKin>>()
        for (upPath in ups) {
            val ancestor = upPath.last()
            fun down(path: List<String>) {
                if (x in path) return
                val r = people.getValue(path.last())
                rows += ancestor to RemoteKin(r.id, r.name, bloodStatus(r, me), upPath, path, r.bornFrom == null)
                if (path.size <= 30) for (child in childrenOf(path.last())) down(path + child)
            }
            down(listOf(ancestor))
        }
        val byList = Comparator<List<String>> { a, b ->
            for (i in 0 until minOf(a.size, b.size)) {
                val c = Settle.codePointCompare(a[i], b[i])
                if (c != 0) return@Comparator c
            }
            a.size.compareTo(b.size)
        }
        return rows.sortedWith(
            compareBy<Pair<String, RemoteKin>>({ it.second.up.size }, { it.second.down.size })
                .thenComparing({ it.second.id }, Settle::codePointCompare)
                .thenComparing({ it.first }, Settle::codePointCompare)
                .thenComparing({ it.second.up }, byList)
                .thenComparing({ it.second.down }, byList),
        ).map { it.second }
    }

    /** kin_over_bound.cypher. */
    fun kinOverBound(x: String): Boolean {
        fun upTo(node: String, depth: Int): Boolean = depth == 31 || parentsOf(node).any { upTo(it, depth + 1) }
        if (upTo(x, 0)) return true
        val ancestors = mutableSetOf<String>()
        fun collect(node: String, depth: Int) {
            if (depth == 30) return
            for (parent in parentsOf(node)) {
                ancestors += parent
                collect(parent, depth + 1)
            }
        }
        collect(x, 0)
        fun down(node: String, depth: Int): Boolean {
            if (node == x) return false
            if (depth == 31) return true
            return childrenOf(node).any { down(it, depth + 1) }
        }
        return ancestors.any { down(it, 0) }
    }

    /** person_dates.cypher, the dates the settle reads. */
    fun personDates(id: String): PersonDates = people.getValue(id).let { PersonDates(it.bornTo, it.diedFrom, it.aliveOn) }

    /** The PASSED_TO walk: does [from] reach [to] in 1 to 30 steps? */
    fun passesTo(from: String, to: String): Boolean {
        var frontier = setOf(from)
        val seen = mutableSetOf<String>()
        repeat(30) {
            frontier = passed.filter { it.from in frontier }.map { it.to }.filter { seen.add(it) }.toSet()
            if (to in frontier) return true
            if (frontier.isEmpty()) return false
        }
        return false
    }

    /** held_tracts.cypher: each tract the person holds, or reached through settled shares, by id. */
    fun heldTracts(person: String): List<GraphTract> = held.filter { it.person == person || passesTo(it.person, person) }
        .map { tracts.getValue(it.tract) }.distinctBy { it.id }.sortedWith { a, b -> Settle.codePointCompare(a.id, b.id) }

    data class FloridaRow(
        val id: String, val ofDecedent: Boolean, val ofSpouse: Boolean, val spouseComplete: Boolean?,
        val bornTo: CivilDate?, val diedTo: CivilDate?, val aliveOn: CivilDate?, val diedFrom: CivilDate?,
    )

    /** fl_descendants.cypher. */
    fun floridaDescendants(decedent: String, spouse: String): List<FloridaRow> {
        val s = people.getValue(spouse)
        return people.values.mapNotNull { k ->
            val ofD = descendsFrom(k.id, decedent)
            val ofS = descendsFrom(k.id, spouse)
            if (!ofD && !ofS) null else FloridaRow(k.id, ofD, ofS, s.descendantsComplete, k.bornTo, k.diedTo, k.aliveOn, k.diedFrom)
        }.sortedWith { a, b -> Settle.codePointCompare(a.id, b.id) }
    }

    data class OutsideRow(val spouseComplete: Boolean?, val bornTo: CivilDate?, val aliveOn: CivilDate?, val diedFrom: CivilDate?)

    /** va_nonshared_descendants.cypher. */
    fun nonsharedDescendants(decedent: String, spouse: String): List<OutsideRow> {
        val d = people.getValue(decedent)
        val s = people.getValue(spouse)
        return people.values.filter { k ->
            descendsFrom(k.id, decedent) && !descendsFrom(k.id, spouse) &&
                (k.diedTo == null || (d.diedFrom != null && k.diedTo >= d.diedFrom))
        }.map { OutsideRow(s.descendantsComplete, it.bornTo, it.aliveOn, it.diedFrom) }
    }

    /** alabama_parents.cypher: the person's parents by id. */
    fun alabamaParents(person: String): List<GraphPerson> =
        parentsOf(person).map { people.getValue(it) }.sortedWith { a, b -> Settle.codePointCompare(a.id, b.id) }

    data class HomesteadRow(val person: String, val tract: GraphTract)

    /** fl_settled_homesteads.cypher. */
    fun floridaSettledHomesteads(origin: String): List<HomesteadRow> {
        val rows = mutableListOf<HomesteadRow>()
        for (d in settledUnder.keys) {
            if (!passesTo(origin, d)) continue
            for (h in held) {
                val t = tracts.getValue(h.tract)
                if (!(d == h.person || passesTo(h.person, d))) continue
                // NOT (d.id IN t.homestead_no) is null, so false, for a tract with no answers list.
                val no = t.no ?: continue
                if (d in no) continue
                rows += HomesteadRow(d, t)
            }
        }
        return rows.distinctBy { it.person to it.tract.id }.sortedWith(
            compareBy<HomesteadRow, String>(Settle::codePointCompare) { it.person }
                .thenComparing({ it.tract.id }, Settle::codePointCompare),
        )
    }

    /** chain_over_bound.cypher: a holder reaching someone through 31 settled shares. */
    fun chainOverBound(): Boolean {
        fun reach(node: String, depth: Int): Boolean = depth == 31 || passed.filter { it.from == node }.any { reach(it.to, depth + 1) }
        return held.map { it.person }.distinct().any { reach(it, 0) }
    }

    /** sum_shares.cypher in Relate's 64-bit integers: null when the person passed nothing. */
    fun sumShares(x: String): Pair<Long, Long>? {
        val parts = passed.filter { it.from == x }.map { it.num to it.den }
        if (parts.isEmpty()) return null
        return parts.fold(0L to 1L) { s, f -> add64(s, f) }
    }

    /** Every path from a first holder down the shares settled by [asOf] (the walk holdings.cypher makes). */
    private fun walkPaths(tract: String, asOf: CivilDate): List<Pair<Held, List<Passed>>> {
        val out = mutableListOf<Pair<Held, List<Passed>>>()
        for (h in held.filter { it.tract == tract }) {
            fun walk(node: String, steps: List<Passed>) {
                val next = passed.filter { it.from == node && it.diedTo <= asOf }
                if (next.isEmpty()) {
                    out += h to steps
                    return
                }
                if (steps.size == 30) return
                for (e in next) walk(e.to, steps + e)
            }
            walk(h.person, emptyList())
        }
        return out
    }

    private fun endOf(path: Pair<Held, List<Passed>>) = path.second.lastOrNull()?.to ?: path.first.person

    /** holdings.cypher: each owner's exact share on [asOf], in 64-bit arithmetic as Relate does it. */
    fun holdings(tract: String, asOf: CivilDate): List<OwnerRow> {
        val parts = LinkedHashMap<String, MutableList<Pair<Long, Long>>>()
        for (path in walkPaths(tract, asOf)) {
            var z = path.first.num to path.first.den
            for (e in path.second) z = times64(z, e.num to e.den)
            parts.getOrPut(endOf(path)) { mutableListOf() } += z
        }
        return parts.map { (owner, list) ->
            val total = list.fold(0L to 1L) { s, f -> add64(s, f) }
            val o = people.getValue(owner)
            OwnerRow(owner, o.name, total.first, total.second, list.size.toLong(), o.diedTo != null && o.diedTo <= asOf)
        }.sortedWith { a, b -> Settle.codePointCompare(a.owner, b.owner) }
    }

    /** owner_path_steps.cypher: every path behind holdings on [asOf], by owner, then length, then ids. */
    fun ownerPaths(tract: String, asOf: CivilDate): List<OwnerPathRow> {
        val byIds = Comparator<List<String>> { a, b ->
            for (i in 0 until minOf(a.size, b.size)) {
                val c = Settle.codePointCompare(a[i], b[i])
                if (c != 0) return@Comparator c
            }
            a.size.compareTo(b.size)
        }
        return walkPaths(tract, asOf).map { (h, steps) ->
            OwnerPathRow(endOf(h to steps), h.person, h.num, h.den, listOf(h.person) + steps.map { it.to }, steps)
        }.sortedWith(
            compareBy<OwnerPathRow, String>(Settle::codePointCompare) { it.owner }.thenBy { it.steps.size }.thenComparing({ it.ids }, byIds),
        )
    }

    /** holdings_unclear.cypher: people in the tract's chain whose death range holds [asOf], by id. */
    fun holdingsUnclear(tract: String, asOf: CivilDate): List<GraphPerson> {
        val chain = LinkedHashSet<String>()
        for (h in held.filter { it.tract == tract }) {
            chain += h.person
            var frontier = setOf(h.person)
            repeat(30) {
                frontier = passed.filter { it.from in frontier }.map { it.to }.toSet()
                chain += frontier
            }
        }
        return chain.map { people.getValue(it) }.filter { o ->
            o.diedFrom != null && o.diedTo != null && o.diedFrom <= asOf && asOf < o.diedTo
        }.sortedWith { a, b -> Settle.codePointCompare(a.id, b.id) }
    }

    companion object {
        private fun gcd(a: Long, b: Long): Long {
            var x = a
            var y = b
            while (y != 0L) {
                val t = x % y
                x = y
                y = t
            }
            return x
        }

        private fun <T> exact(work: () -> T): T = try {
            work()
        } catch (_: ArithmeticException) {
            throw IntegerOutOfRange()
        }

        /** holdings.cypher's product step: cancel across first, then multiply, each step in 64 bits. */
        fun times64(z: Pair<Long, Long>, e: Pair<Long, Long>): Pair<Long, Long> = exact {
            val g1 = gcd(z.first, e.second)
            val g2 = gcd(e.first, z.second)
            Math.multiplyExact(z.first / g1, e.first / g2) to Math.multiplyExact(z.second / g2, e.second / g1)
        }

        /** The sum step holdings.cypher and sum_shares.cypher share: over the gcd, then reduced, in 64 bits. */
        fun add64(s: Pair<Long, Long>, f: Pair<Long, Long>): Pair<Long, Long> = exact {
            val g = gcd(s.second, f.second)
            val n = Math.addExact(Math.multiplyExact(s.first, f.second / g), Math.multiplyExact(f.first, s.second / g))
            val d = Math.multiplyExact(s.second / g, f.second)
            val k = gcd(if (n < 0) Math.negateExact(n) else n, d)
            n / k to d / k
        }
    }
}
