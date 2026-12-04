package com.stephensookra.everyheir.core

/** The decisions before and after reading the family, in the engine's order. */
object Settle {
    const val descentBound = 30
    const val chainBound = 30
    const val spouseWithDescendants = "spouse-and-descendants"
    const val spouseAlone = "spouse-alone"
    const val descendantsQuote = "children-first-degree"
    const val outOfRange = "share_arithmetic_out_of_range"

    fun era(ctx: DeathContext, development: Boolean, descentOverBound: () -> Boolean): Outcome<Era> {
        val from = ctx.diedFrom
        val to = ctx.diedTo
        if (from == null || to == null) return noDeathDate(ctx.name)
        if (ctx.settled) return refuse("already_settled", "${ctx.name}'s death is already settled")
        if (descentOverBound()) return Outcome.Refused(listOf(descentTooDeep(ctx.name)))
        val span = span(from, to)
        val found = ctx.eras.firstOrNull()
            ?: return refuse("no_era", "no rule era has been entered for a death on $span")
        if (ctx.eras.size > 1) {
            val ids = codePointSorted(ctx.eras.map { it.id }).joinToString(", ")
            return refuse("era_span", "the death date range $span crosses rule eras ($ids)")
        }
        if (found.start > from || (found.endBefore != null && to >= found.endBefore)) {
            return refuse("era_span", "the death date range $span runs outside ${found.id}")
        }
        found.gapCode?.let { return refuse(it, "$span falls in ${found.title}: ${found.gapReason}") }
        if (!found.verified) {
            val problems = joinedOr(found.problems, "not verified")
            return refuse("unverified_era", "rule era ${found.id} is not verified: $problems")
        }
        if (!found.personChecked && !development) {
            val problems = joinedOr(found.personProblems, "no recorded check")
            return refuse(
                "not_person_checked",
                "rule era ${found.id} has no recorded check that still counts: $problems",
            )
        }
        return Outcome.Ok(found)
    }

    /**
     * The reads the settle makes partway through, each only where the engine makes it. The caller
     * runs them: on the store inside its transaction, or from a test's recorded rows.
     */
    class Reads(
        /** The survivorship_rule rows for the death's dates. */
        val survivorship: () -> List<SurvivorshipRule>,
        /** One person's person_dates row. */
        val personDates: (String) -> PersonDates,
        /** kin_over_bound's over column. */
        val kinOverBound: () -> Boolean,
        /** The remote_kin rows. */
        val remoteKin: () -> List<RemoteKin>,
        /** One of the era's quotes by id, as quotes_cited returns it. */
        val quote: (String) -> QuoteText,
    )

    /**
     * "Survived 120 hours or more after birth": a child is shown alive that long when a day it was
     * alive (or its death day) is at least seven days after its latest possible birth day.
     */
    const val afterBirthDays = 7L

    fun plan(
        ctx: DeathContext,
        era: Era,
        spouseRows: List<Kin>,
        descendantRows: List<Kin>,
        development: Boolean,
        reads: Reads,
    ): Outcome<Plan> {
        val from = ctx.diedFrom
        val to = ctx.diedTo
        val name = ctx.name
        if (from == null || to == null) return noDeathDate(name)

        // Keep the first position of each id and the last row for that id, like the engine.
        val together = (spouseRows + descendantRows).filter { it.status == "simultaneous" }.associateBy { it.id }
        val survivorship = if (together.isEmpty()) null else when (
            val outcome = survivorshipRule(name, from, to, together.values.map { it.name }, reads.survivorship(), development)
        ) {
            is Outcome.Refused -> return outcome
            is Outcome.Ok -> outcome.value
        }
        fun mark(rows: List<Kin>): List<Kin> =
            rows.map { if (it.id in together) it.copy(status = "predeceased") else it }

        val spouses = mark(spouseRows)
        var descendants = mark(descendantRows)
        var afterBornLines = emptyList<String>()
        if (Degree.afterBornQuote in era.quoteIds) {
            val (counted, lines) = afterBorn(ctx, descendants, reads)
            descendants = counted
            afterBornLines = lines
        }
        val (spouse, reasons) = checkFamily(era, name, ctx.election, spouses, descendants, ctx.id)
        if (reasons.isNotEmpty()) return Outcome.Refused(reasons)
        val dyingTogether = together.values.map { it.name }

        val hasLines = liveLines(ctx.id, childrenByParent(descendants)).isNotEmpty()
        if (spouse == null && !hasLines && Degree.byDegree(era)) {
            return settleByDegree(ctx, era, survivorship, dyingTogether, development, reads)
        }
        val takes = spouse != null && spouseTakes(era, ctx.election, hasLines)
        val planned = planShares(era, ctx.id, spouse.takeIf { takes }, descendants)
        checkShares(planned, name)?.let { return Outcome.Refused(listOf(it)) }

        val names = (spouses + descendants).associate { it.id to it.name }
        val unrecorded = descendants.filter { it.birthUnrecorded }.map { it.id }.toSet()
        // Every child link a share passes through, each once, in the order the plan reaches them.
        // As Python's dict, the last row per id wins and a null parent stays a key; an empty or
        // null parent means the decedent, as Python's `or x` reads it.
        val parentOf = HashMap<String, String?>()
        for (kin in descendants) parentOf[kin.id] = kin.parent
        val linked = mutableListOf<Pair<String, String>>()
        for (part in planned) {
            var at = part.heir
            while (parentOf.containsKey(at) && at != ctx.id) {
                val link = at to (parentOf[at]?.takeIf { it.isNotEmpty() } ?: ctx.id)
                if (link !in linked) linked.add(link)
                at = link.second
            }
        }
        val assumptions = buildList {
            if (spouse != null) add("${spouse.name} is treated as married to $name at the death, as entered")
            for (part in planned.filter { it.heir in unrecorded }) {
                add("${names.getValue(part.heir)}'s birth date is not recorded; treated as born before $name died")
            }
            for ((child, parent) in linked) add(linkAssumption(names.getValue(child), names[parent] ?: name))
            addAll(afterBornLines)
            if (survivorship != null) addAll(survivorshipLines(survivorship, dyingTogether, name))
            if (spouse != null && !takes) {
                add(
                    if (ctx.election == "dower") {
                        "${spouse.name} took dower, so she has no share of the fee; the land is subject to her dower"
                    } else {
                        "the record shows ${spouse.name} made no election of a child's part, so she has no share of the fee"
                    },
                )
            }
        }
        return Outcome.Ok(Plan(ctx.id, era.id, planned, assumptions, era.personChecked && survivorship?.personChecked != false))
    }

    /**
     * The engine's _finish checks on a plan before anything is written: the shares sum to exactly 1,
     * each is above 0 and at most 1, and each fits 64-bit integers.
     */
    private fun checkShares(planned: List<PlannedShare>, name: String): Reason? {
        if (planned.fold(Rational.zero) { sum, part -> sum + part.share } != Rational.one) return notOne(name)
        if (planned.any { it.share <= Rational.zero || it.share > Rational.one }) {
            return Reason(
                "share_out_of_bounds",
                "a share in $name's estate is not above 0 and at most 1, so the era's rule values cannot be right",
            )
        }
        if (planned.any { !it.share.fitsInt64 }) return outOfRangeReason(name)
        return null
    }

    /** The engine's survivorship_lines: how a simultaneous-death rule treats each person who died with the decedent. */
    fun survivorshipLines(rule: SurvivorshipRule, together: List<String>, decedent: String): List<String> =
        together.map { kin ->
            "no evidence shows whether $kin or $decedent died first, so under" +
                " ${rule.cite} $kin is treated as dying before $decedent in $decedent's estate:" +
                " \"${rule.quoteText}\" (${rule.quoteUrl})"
        }

    /**
     * The engine's _before_anniversary: is [day] before the [months]-month anniversary of [start]?
     * Past the last date Python's date can hold (year 9999), every date is before it.
     */
    private fun beforeAnniversary(day: CivilDate, start: CivilDate, months: Long): Boolean {
        val anniversary = start.plusMonths(months)
        if (anniversary.year > 9999) return true
        return day < anniversary
    }

    /**
     * The engine's _after_born: each child born after the death counts as a child in being at it
     * when the record shows the birth before the ten-month anniversary of the earliest possible
     * death day and the child alive at least seven days after the latest possible birth day.
     */
    private fun afterBorn(ctx: DeathContext, descendants: List<Kin>, reads: Reads): Pair<List<Kin>, List<String>> {
        if (descendants.none { it.status == "born_after" && it.depth == 1 }) return descendants to emptyList()
        val name = ctx.name
        // A day the decedent was alive inside the death range moves the earliest death day.
        val own = reads.personDates(ctx.id)
        val earliest = listOfNotNull(ctx.diedFrom, own.aliveOn).maxOrNull() ?: return descendants to emptyList()
        val out = mutableListOf<Kin>()
        val lines = mutableListOf<String>()
        var cited: QuoteText? = null
        for (kin in descendants) {
            if (kin.status != "born_after" || kin.depth != 1) {
                out += kin
                continue
            }
            val dates = reads.personDates(kin.id)
            val bornTo = dates.bornTo
            val aliveUntil = listOfNotNull(dates.diedFrom, dates.aliveOn).maxOrNull()
            if (bornTo != null && beforeAnniversary(bornTo, earliest, 10) && aliveUntil != null &&
                java.time.temporal.ChronoUnit.DAYS.between(bornTo, aliveUntil) >= afterBirthDays
            ) {
                out += kin.copy(status = "survives")
                val quote = cited ?: reads.quote(Degree.afterBornQuote)
                cited = quote
                lines += "${kin.name} was born after $name died. The record shows the birth before the" +
                    " ten-month anniversary of the death and ${kin.name} alive at least seven days" +
                    " after the birth, so 120 hours of life with every date on one clock, and" +
                    " conception before the death is assumed, which a family has no field to" +
                    " record. So under ${quote.cite} ${kin.name} is treated as a child in being at" +
                    " the death: \"${quote.text}\" (${quote.url})"
            } else {
                out += kin
            }
        }
        return out to lines
    }

    /** The engine's _settle_by_degree: kin_over_bound is asked first, so no relative is cut off. */
    private fun settleByDegree(
        ctx: DeathContext,
        era: Era,
        found: SurvivorshipRule?,
        earlier: List<String>,
        development: Boolean,
        reads: Reads,
    ): Outcome<Plan> {
        val x = ctx.id
        val name = ctx.name
        if (reads.kinOverBound()) return Outcome.Refused(listOf(kinTooDeep(name)))
        var rows = reads.remoteKin()
        val simultaneous = LinkedHashMap<String, String>()
        for (r in rows) if (r.status == "simultaneous") simultaneous[r.id] = r.name
        var together = codePointSorted(simultaneous.keys).map { it to simultaneous.getValue(it) }
        if (together.isNotEmpty()) {
            // Whichever died first, the same shares: then no simultaneous-death rule is needed.
            val first = rows.map { if (it.status == "simultaneous") it.copy(status = "predeceased") else it }
            val after = rows.map { if (it.status == "simultaneous") it.copy(status = "survives") else it }
            if (Degree.planByDegree(x, name, first) == Degree.planByDegree(x, name, after)) {
                rows = first
                together = emptyList()
            }
        }
        var survivorship = found
        var dying = earlier
        if (together.isNotEmpty()) {
            if (survivorship == null) {
                val from = ctx.diedFrom ?: return noDeathDate(name)
                val to = ctx.diedTo ?: return noDeathDate(name)
                survivorship = when (
                    val outcome = survivorshipRule(name, from, to, together.map { it.second }, reads.survivorship(), development)
                ) {
                    is Outcome.Refused -> return outcome
                    is Outcome.Ok -> outcome.value
                }
            }
            rows = rows.map { if (it.status == "simultaneous") it.copy(status = "predeceased") else it }
            dying = dying + together.map { it.second }
        }
        val plan = when (val outcome = Degree.planByDegree(x, name, rows)) {
            is DegreeOutcome.Refused -> return Outcome.Refused(outcome.reasons)
            is DegreeOutcome.Ok -> outcome.plan
        }
        val planned = plan.shares
        checkShares(planned, name)?.let { return Outcome.Refused(listOf(it)) }

        val names = HashMap<String, String>()
        for (r in rows) names[r.id] = r.name
        names[x] = name
        val linked = mutableListOf<ChildLink>()
        for (part in planned) {
            val path = plan.paths.getValue(part.heir)
            val links = path.up.zipWithNext { child, parent -> ChildLink(child, parent) } +
                path.down.zipWithNext { parent, child -> ChildLink(child, parent) }
            linked += links.filter { it !in linked }
        }
        val assumptions = buildList {
            for (part in planned.filter { plan.paths.getValue(it.heir).birthUnrecorded }) {
                add("${names.getValue(part.heir)}'s birth date is not recorded; treated as born before $name died")
            }
            for (link in linked) add(kinLinkAssumption(names.getValue(link.child), names.getValue(link.parent)))
            for (part in planned.filter { it.quote == Degree.parentsQuote }) {
                add(
                    "${names.getValue(part.heir)} is treated as not having lost the right to inherit from $name by" +
                        " abandoning $name as a minor child, which a family has no field to record",
                )
            }
            if (Degree.halfBloodQuote in era.quoteIds) {
                val pairs = plan.halfBlood.map { it.head to it.other }.distinct()
                if (pairs.isNotEmpty()) {
                    val half = reads.quote(Degree.halfBloodQuote)
                    for ((head, other) in pairs) {
                        add(
                            "${names.getValue(head)} has one parent in common with ${names.getValue(other)} in the" +
                                " record; under ${half.cite} the half-blood are treated equally with the" +
                                " whole-blood, so the share is the same either way: \"${half.text}\" (${half.url})",
                        )
                    }
                }
            }
            if (survivorship != null) addAll(survivorshipLines(survivorship, dying, name))
        }
        return Outcome.Ok(Plan(x, era.id, planned, assumptions, era.personChecked && survivorship?.personChecked != false))
    }

    /** The engine's kin_link_assumption: what a nearest-degree share assumes about each CHILD_OF link of its path. */
    fun kinLinkAssumption(child: String, parent: String): String =
        "$child is treated as a birth child of $parent: not adopted out, and not born outside" +
            " the marriage without proof, as entered."

    /** The engine's _kin_too_deep: asked before the relative reads. */
    fun kinTooDeep(name: String) = Reason(
        "descent_too_deep",
        "$name has a relative more than $descentBound generations up, or more than" +
            " $descentBound down from a common ancestor, more than the relative reads follow",
    )

    /**
     * The engine's `link_assumption`: what a settled share assumes about one child link. The
     * family has no field for adoption, birth outside the marriage or a killer, so it is stated.
     */
    fun linkAssumption(child: String, parent: String): String =
        "$child is treated as a birth child able to inherit from $parent: not adopted out," +
            " not born outside the marriage without proof, not the parent's killer, as entered."

    /** A child link as entered: [child] is a child of [parent]. */
    data class ChildLink(val child: String, val parent: String)

    /**
     * The child links of one share's line of descent, from the person who gave it ([from]) down
     * to the heir ([to]), top first, as the web's `childLineAssumptions` finds them. Empty when
     * [to] is [from] or is not below [from] (a spouse).
     */
    fun childLinks(from: String, to: String, links: List<ChildLink>): List<ChildLink> {
        val visited = mutableSetOf<String>()
        fun line(child: String): List<ChildLink>? {
            if (child == from) return emptyList()
            if (!visited.add(child)) return null
            for (link in links) {
                if (link.child != child) continue
                line(link.parent)?.let { return it + link }
            }
            return null
        }
        return line(to).orEmpty()
    }

    /** The link sentences for one share's line ([childLinks]), each name from [names], or the id. */
    fun childLine(from: String, to: String, links: List<ChildLink>, names: Map<String, String>): List<String> =
        childLinks(from, to, links).map { linkAssumption(names[it.child] ?: it.child, names[it.parent] ?: it.parent) }

    private fun survivorshipRule(
        name: String,
        from: CivilDate,
        to: CivilDate,
        others: List<String>,
        rules: List<SurvivorshipRule>,
        development: Boolean,
    ): Outcome<SurvivorshipRule> {
        val who = codePointSorted(others).joinToString(", ")
        val rule = rules.singleOrNull { it.covers(from, to) }
            ?: return refuse(
                "simultaneous_death_rule_unread",
                "no evidence shows whether $who or $name died first, and no single" +
                    " simultaneous-death rule has been read for a death on ${span(from, to)}",
            )
        if (!rule.verified) {
            return refuse(
                "unverified_survivorship_rule",
                "rule ${rule.id} is not verified: ${joinedOr(rule.problems, "not verified")}",
            )
        }
        if (!rule.personChecked && !development) {
            val problems = joinedOr(rule.personProblems, "no recorded check")
            return refuse(
                "not_person_checked",
                "rule ${rule.id} has no recorded check that still counts: $problems",
            )
        }
        return Outcome.Ok(rule)
    }

    fun checkFamily(
        era: Era,
        name: String,
        election: String?,
        spouses: List<Kin>,
        descendants: List<Kin>,
        decedent: String,
    ): Pair<Kin?, List<Reason>> {
        // Spouse by spouse, as the engine checks them: one born after the death, then one whose
        // survival the record cannot show.
        val reasons = spouses.mapNotNull {
            when (it.status) {
                "born_after" -> spouseBornAfter(it, name)
                "unclear" -> unclear(it.name, name)
                else -> null
            }
        }.toMutableList()
        val surviving = spouses.filter { it.status == "survives" }
        if (surviving.size > 1) {
            val who = surviving.joinToString(", ") { it.name }
            reasons += Reason("two_spouses", "more than one spouse survived $name: $who")
        }

        val byId = descendants.groupBy { it.id }
        for (id in codePointSorted(byId.keys)) {
            val rows = byId.getValue(id)
            if (rows.size > 1) {
                reasons += Reason("two_lines_of_descent", "${rows.first().name} descends from $name by ${rows.size} lines")
            }
        }
        val afterBorn = Degree.afterBornQuote in era.quoteIds
        for (kin in descendants) {
            when (kin.status) {
                "born_after" -> reasons += if (kin.depth == 1 && afterBorn) {
                    Reason(
                        "posthumous_child",
                        "${kin.name} was born after $name died, and the record does not show the birth" +
                            " before the ten-month anniversary of the death and a day ${kin.name} was alive" +
                            " at least seven days after the birth, the engine's test for 120 hours of life",
                    )
                } else if (kin.depth == 1) {
                    Reason("posthumous_child", "${kin.name} was born after $name died; not modeled")
                } else {
                    Reason("born_after", "${kin.name} was born after $name died")
                }
                "birth_unclear" -> reasons += Reason("birth_unclear", "${kin.name}'s birth date range overlaps $name's death")
                "unclear" -> reasons += unclear(kin.name, name)
            }
        }
        if (reasons.isNotEmpty()) return null to reasons

        val spouse = surviving.firstOrNull()
        val children = childrenByParent(descendants)
        val lines = liveLines(decedent, children)
        if (spouse == null && lines.isEmpty() && Degree.byDegree(era)) {
            // Settled by degree (Degree.planByDegree), or refused there.
        } else if (spouse == null && lines.isEmpty()) {
            reasons += Reason("no_heirs_in_scope", "no spouse or descendant survived $name; other relatives are not covered")
        } else if (spouse == null && children[decedent].orEmpty().none { it.status == "survives" }) {
            reasons += Reason(
                "all_children_predeceased",
                "every child of $name died first and no spouse survived; the statute's" +
                    " nearest-degree rule for that case is not modeled",
            )
        }
        val rule = era.spouse
        if (spouse != null && rule != null) {
            if (rule.appliesTo == "widow" && spouse.sex != "F") {
                reasons += Reason("spouse_not_covered", "this rule era covers widows only; ${spouse.name} is not recorded as one")
            }
            if (rule.requiresElection && lines.isNotEmpty() && election == null) {
                reasons += Reason("election_unknown", "the record does not say whether ${spouse.name} took dower or a child's part")
            }
            if (lines.isNotEmpty() && lines.size in rule.unsettledLineCounts && spouseTakes(era, election, true)) {
                reasons += Reason(
                    "shares_count_unsettled",
                    "$name left a spouse and exactly ${lines.size} child lines; whether the" +
                        " statute's count of shares includes the spouse is not settled, and the two readings give different shares",
                )
            }
        }
        return spouse to reasons
    }

    fun spouseTakes(era: Era, election: String?, hasLines: Boolean): Boolean =
        !hasLines || era.spouse?.requiresElection != true || election == "child_part"

    fun planShares(era: Era, decedent: String, spouse: Kin?, descendants: List<Kin>): List<PlannedShare> {
        val children = childrenByParent(descendants)
        val lines = liveLines(decedent, children)
        val planned = mutableListOf<PlannedShare>()
        var rest = Rational.one
        if (spouse != null) {
            if (lines.isEmpty()) return listOf(PlannedShare(spouse.id, Rational.one, spouseAlone))
            val rule = requireNotNull(era.spouse) { "era ${era.id} has no spouse rule" }
            require(rule.floorDen != 0L) { "era ${era.id} has an invalid spouse floor" }
            val childsPart = Rational.reciprocal(lines.size + 1)
            val floor = Rational.of(rule.floorNum, rule.floorDen)
            val share = maxOf(childsPart, floor)
            // When the floor beats a child's part, the share rests on the clause that sets it.
            val quote = (if (floor > childsPart) rule.floorQuote else null) ?: spouseWithDescendants
            planned += PlannedShare(spouse.id, share, quote)
            rest -= share
        }

        fun give(parent: String, amount: Rational) {
            val heirs = liveLines(parent, children)
            for (kin in heirs) {
                val part = amount.dividedBy(heirs.size)
                if (kin.status == "survives") planned += PlannedShare(kin.id, part, descendantsQuote)
                else give(kin.id, part)
            }
        }
        give(decedent, rest)
        return planned
    }

    fun liveLines(parent: String, children: Map<String, List<Kin>>): List<Kin> =
        children[parent].orEmpty().filter {
            it.status == "survives" || (it.status == "predeceased" && liveLines(it.id, children).isNotEmpty())
        }

    private fun childrenByParent(descendants: List<Kin>): Map<String, List<Kin>> =
        descendants.groupBy { it.parent.orEmpty() }

    fun descentTooDeep(name: String) = Reason(
        "descent_too_deep",
        "$name has a descendant more than $descentBound generations down, more than the descendant reads follow",
    )

    fun chainTooDeep(name: String) = Reason(
        "chain_too_deep",
        "settling $name's estate would pass a share through more than $chainBound" +
            " deaths in a row from its first holder, more than the holdings reads follow",
    )

    fun outOfRangeReason(name: String) =
        Reason(outOfRange, "a share in $name's estate is too small to write exactly in 64-bit integers")

    fun sumIsOne(num: String, den: String): Boolean {
        val n = Rational.wireInteger(num)
        val d = Rational.wireInteger(den)
        return n == Rational.one.num && d == Rational.one.den
    }

    fun earlierDeathRefused(blocked: String) =
        Reason("earlier_death_refused", "not replayed: the death of $blocked was refused first")

    fun notOne(name: String) = Reason("shares_do_not_sum", "the shares for $name's death do not add up to exactly 1")

    private fun noDeathDate(name: String) = refuse("no_death_date", "$name has no recorded date of death")

    // The engine's spouse_born_after sentence: "on" one birth day, or "between" the range's ends.
    // Python reads the range only when born_from is set and prints a missing end as None; the read
    // sets born_after only when born_from is set.
    private fun spouseBornAfter(spouse: Kin, decedent: String): Reason {
        val first = spouse.bornFrom?.toString() ?: "None"
        val last = if (spouse.bornFrom == null) "None" else spouse.bornTo?.toString() ?: "None"
        val whenBorn = if (first == last) "on $first" else "between $first and $last"
        return Reason("spouse_born_after", "${spouse.name} was born $whenBorn, after $decedent died")
    }

    internal fun unclear(who: String, decedent: String) = Reason(
        "survivorship_unclear",
        "the record does not show whether $who outlived $decedent: no date places them alive," +
            " or dead, on a day after $decedent's last possible death day",
    )

    private fun span(from: CivilDate, to: CivilDate) = if (from == to) "$from" else "$from to $to"
    private fun joinedOr(items: List<String>, fallback: String) = if (items.isEmpty()) fallback else items.joinToString("; ")

    internal fun codePointSorted(items: Collection<String>): List<String> = items.sortedWith(::codePointCompare)

    /** Python's string order: by Unicode code point. */
    internal fun codePointCompare(left: String, right: String): Int {
        val a = left.codePoints().iterator()
        val b = right.codePoints().iterator()
        while (a.hasNext() && b.hasNext()) {
            val order = a.nextInt().compareTo(b.nextInt())
            if (order != 0) return order
        }
        return a.hasNext().compareTo(b.hasNext())
    }
}
