package com.stephensookra.everyheir.core

import java.math.BigInteger
import java.time.temporal.ChronoUnit

/** One share a settled death passes: to [heir], [num]/[den] of the decedent's holding, under [quote]. */
data class StateShare(val heir: String, val num: Long, val den: Long, val quote: String)

/**
 * A death worked out under one era. [methodQuotes] are the lines on how the shares divide that the
 * engine adds to its assumptions (state deaths only); [assumptions] is what a Georgia settle assumed.
 */
data class SettledDeath(
    val person: String,
    val era: String,
    val shares: List<StateShare>,
    val methodQuotes: List<Statute> = emptyList(),
    val assumptions: List<String> = emptyList(),
)

/**
 * A port of web/src/engine/state-settle.ts (itself a port of the Python StateGraph): one death on land
 * in a state other than Georgia, with the same refusal codes, the same sentences and the same shares.
 */
internal object StateSettle {
    private const val descendantsQuote = "children-first-degree"
    private const val spouseAlone = "spouse-alone"
    private const val spouseWithDescendants = "spouse-and-descendants"

    // Python's 120-hour test: seven calendar dates apart, since the dates have no times.
    private val sevenDayStates = setOf("NY", "NC", "SC", "TX", "VA")

    // An election that changes the ordinary outright shares (engine.py checks the same two answers).
    private val elections = setOf("child_part", "dower")
    private val maxInt64: BigInteger = BigInteger.valueOf(Long.MAX_VALUE)
    private val half = Rational.of(1, 2)

    private class Planned(val heir: String, val share: Rational, val quote: String)

    /** The decedent's own record: the death_context row, person_evidence and, on Alabama land, alabama_person_evidence. */
    private class Facts(
        val id: String,
        val name: String,
        val diedFrom: CivilDate,
        val diedTo: CivilDate,
        val specialRightsResolved: Boolean?,
        val alabamaParentsComplete: Boolean?,
        val alabamaSurvivalConfirmed: Boolean?,
    )

    private fun days(later: CivilDate, earlier: CivilDate): Long = ChronoUnit.DAYS.between(earlier, later)

    private fun lastAlive(aliveOn: CivilDate?, diedFrom: CivilDate?): CivilDate? = listOfNotNull(aliveOn, diedFrom).maxOrNull()

    private fun homestead(person: String, tract: GraphTract, death: String = person) {
        if (tract.yes?.contains(person) == true) throw refusal(death, "fl_homestead", "${tract.id} was $person's homestead")
        if (tract.no?.contains(person) != true) {
            throw refusal(death, "fl_homestead_unknown", "the record does not say if ${tract.id} was $person's homestead")
        }
    }

    /** The trial writes are private. Check newly reached tracts before accepting the trial. */
    fun checkFloridaTransfers(g: FamilyGraph, person: String) {
        for (row in g.floridaSettledHomesteads(person)) homestead(row.person, row.tract, person)
    }

    private fun checkDepth(g: FamilyGraph, x: String, name: String) {
        if (g.descentOverBound(x)) throw refusal(x, "descent_too_deep", "$name has a descendant more than 30 generations down")
    }

    // Port of StateGraph._al_survival_confirmed. The estate record confirms the five-day rule. The dates
    // must still span five weekdays, counted from the day after the last death date.
    private fun alabamaSurvivalConfirmed(ctx: Facts, aliveOn: CivilDate?, diedFrom: CivilDate?): Boolean {
        val last = lastAlive(aliveOn, diedFrom)
        if (ctx.alabamaSurvivalConfirmed != true || last == null || last <= ctx.diedTo) return false
        val total = days(last, ctx.diedTo)
        val weekday = ctx.diedTo.dayOfWeek.value - 1
        var weekdays = (total / 7) * 5
        for (i in 1..(total % 7)) if ((weekday + i) % 7 < 5) weekdays++
        return weekdays >= 5
    }

    private fun checkSurvival(g: FamilyGraph, state: String, x: String, ctx: Facts, kin: List<Pair<Kin, Boolean>>) {
        for ((relative, isDescendant) in kin) {
            val name = relative.name
            if (isDescendant && relative.status == "born_after") {
                throw refusal(x, "state_heir_class_unmodeled", "$name was born after ${ctx.name} died")
            }
            if (relative.status == "simultaneous") {
                throw refusal(x, "state_survivorship_unconfirmed", "the record cannot order the deaths of $name and ${ctx.name}")
            }
            if (relative.status != "survives") continue
            val dates = g.personDates(relative.id)
            if (isDescendant && dates.bornTo == null) throw refusal(x, "birth_unclear", "$name's birth date is unrecorded")
            if (state == "AL" && !alabamaSurvivalConfirmed(ctx, dates.aliveOn, dates.diedFrom)) {
                throw refusal(
                    x, "state_survivorship_unconfirmed",
                    "the record does not establish five days of survival under Ala. Code § 43-8-43 for $name after ${ctx.name}'s death",
                )
            }
            if (state in sevenDayStates && days(lastAlive(dates.aliveOn, dates.diedFrom)!!, ctx.diedTo) < 7) {
                throw refusal(
                    x, "state_survivorship_unconfirmed",
                    "the recorded dates do not establish 120 hours of survival for $name after ${ctx.name}'s death",
                )
            }
        }
    }

    private fun floridaSpouseQuote(g: FamilyGraph, x: String, ctx: Facts, spouse: Kin): String {
        checkDepth(g, spouse.id, spouse.name)
        val rows = g.floridaDescendants(x, spouse.id)
        fun unconfirmed() = refusal(
            x, "fl_descendants_unconfirmed", "the record does not establish the descendant facts needed for Fla. Stat. 732.102",
        )
        if (rows.firstOrNull()?.spouseComplete != true) throw unconfirmed()
        var spouseOnly = false
        var uncertain = false
        var spouseLineUncertain = false
        for (row in rows) {
            if (row.ofDecedent && row.ofSpouse) continue
            val survives = row.bornTo != null && row.bornTo < ctx.diedFrom &&
                listOf(row.aliveOn, row.diedFrom).any { it != null && it > ctx.diedTo }
            if (row.ofDecedent) {
                if (survives) return "spouse-nonshared-decedent"
                if (row.diedTo == null || row.diedTo >= ctx.diedFrom) uncertain = true
            } else if (survives) {
                spouseOnly = true
            } else {
                spouseLineUncertain = true
            }
        }
        if (uncertain) throw unconfirmed()
        // One surviving descendant of the spouse alone meets subsection (4), whatever the others' status.
        if (spouseOnly) return "spouse-nonshared-spouse"
        if (spouseLineUncertain) throw unconfirmed()
        return spouseWithDescendants
    }

    private fun branches(descendants: List<Kin>): Map<String, List<Kin>> {
        val children = LinkedHashMap<String, MutableList<Kin>>()
        for (kin in descendants) children.getOrPut(kin.parent.orEmpty()) { mutableListOf() } += kin
        return children
    }

    private fun liveLines(parent: String, children: Map<String, List<Kin>>) = Settle.liveLines(parent, children)

    // Port of by_representation: pool the shares of deceased branches before going down a generation.
    private fun byRepresentation(x: String, children: Map<String, List<Kin>>): List<Planned> {
        val plan = mutableListOf<Planned>()
        var remainder = Rational.one
        var generation = liveLines(x, children)
        while (generation.isNotEmpty()) {
            val part = remainder.dividedBy(generation.size)
            val next = mutableListOf<Kin>()
            for (kin in generation) {
                if (kin.status == "survives") {
                    plan += Planned(kin.id, part, descendantsQuote)
                    remainder -= part
                } else {
                    next += liveLines(kin.id, children)
                }
            }
            generation = next
        }
        return plan
    }

    // Port of by_branch_representation: split at the nearest surviving degree and keep a dead heir's
    // share in that heir's branch.
    private fun byBranchRepresentation(
        x: String, children: Map<String, List<Kin>>, amount: Rational, nearestEachBranch: Boolean = true,
    ): List<Planned> {
        val plan = mutableListOf<Planned>()
        fun give(parent: String, amount: Rational, startAtNearest: Boolean) {
            var lines = liveLines(parent, children)
            while (startAtNearest && lines.isNotEmpty() && lines.none { it.status == "survives" }) {
                lines = lines.flatMap { liveLines(it.id, children) }
            }
            for (kin in lines) {
                val part = amount.dividedBy(lines.size)
                if (kin.status == "survives") plan += Planned(kin.id, part, descendantsQuote) else give(kin.id, part, nearestEachBranch)
            }
        }
        give(x, amount, true)
        return plan
    }

    private fun northCarolina(x: String, ctx: Facts, spouse: Kin?, descendants: List<Kin>): List<Planned> {
        if (spouse != null && ctx.specialRightsResolved != true) {
            throw refusal(x, "state_special_rights_unresolved", "North Carolina spousal rights")
        }
        val children = branches(descendants)
        val lines = liveLines(x, children)
        if (lines.isEmpty()) throw refusal(x, "state_heir_class_unmodeled", "North Carolina requires parent facts")
        val multiple = lines.size > 1
        val plan = mutableListOf<Planned>()
        var balance = Rational.one
        if (spouse != null) {
            val part = if (multiple) Rational.of(1, 3) else half
            plan += Planned(spouse.id, part, if (multiple) "spouse-multiple-lines" else spouseWithDescendants)
            balance -= part
        }
        return plan + byRepresentation(x, children).map {
            Planned(it.heir, it.share * balance, if (multiple) "descendants-multiple-lines" else descendantsQuote)
        }
    }

    // South Carolina, Texas, Virginia and Alabama need the estate record to establish ordinary outright
    // shares, and refuse an election that changes them.
    private fun checkOrdinaryShares(x: String, ctx: Facts, election: String?, code: String, state: String) {
        if (ctx.specialRightsResolved != true || election in elections) {
            throw refusal(x, code, "the estate record does not establish ordinary outright shares for ${ctx.name}'s $state land")
        }
    }

    private fun southCarolina(x: String, ctx: Facts, election: String?, spouse: Kin?, descendants: List<Kin>): List<Planned> {
        if (spouse == null && descendants.none { it.status == "survives" }) {
            throw refusal(x, "state_heir_class_unmodeled", "South Carolina requires parent facts")
        }
        checkOrdinaryShares(x, ctx, election, "sc_ordinary_shares_unconfirmed", "South Carolina")
        val children = branches(descendants)
        if (spouse == null) return byBranchRepresentation(x, children, Rational.one)
        val plan = byBranchRepresentation(x, children, half)
        if (plan.isEmpty()) return listOf(Planned(spouse.id, Rational.one, spouseAlone))
        return listOf(Planned(spouse.id, half, spouseWithDescendants)) + plan
    }

    private fun texas(x: String, ctx: Facts, election: String?, spouse: Kin?, descendants: List<Kin>): List<Planned> {
        val hasDescendants = descendants.any { it.status == "survives" }
        if (spouse == null && !hasDescendants) throw refusal(x, "state_heir_class_unmodeled", "Tex. Est. Code § 201.001(c)-(h)")
        checkOrdinaryShares(x, ctx, election, "tx_ordinary_shares_unconfirmed", "Texas")
        if (spouse != null && hasDescendants) {
            throw refusal(
                x, "tx_life_estate_possible",
                "Tex. Est. Code § 201.002(b)(3) may give the spouse a life estate in separate land. Community land follows § 201.003.",
            )
        }
        if (spouse != null) {
            throw refusal(
                x, "tx_property_class_required", "Tex. Est. Code §§ 201.002(c)-(d) and 201.003(b)(1) can give different shares",
            )
        }
        return byBranchRepresentation(x, branches(descendants), Rational.one)
    }

    // Port of StateGraph._has_nonshared_descendant: whether a qualifying descendant of the person who
    // died is outside the spouse's line, or the reason the record cannot say.
    private fun hasNonsharedDescendant(
        g: FamilyGraph, state: String, x: String, ctx: Facts, spouse: Kin, code: String, message: String,
    ): Boolean {
        checkDepth(g, spouse.id, spouse.name)
        val rows = g.nonsharedDescendants(x, spouse.id)
        if (rows.isEmpty()) return false
        if (rows[0].spouseComplete == true) {
            for (row in rows) {
                if (row.bornTo == null || row.bornTo >= ctx.diedFrom) continue
                if (state == "AL") {
                    if (alabamaSurvivalConfirmed(ctx, row.aliveOn, row.diedFrom)) return true
                    continue
                }
                val last = lastAlive(row.aliveOn, row.diedFrom)
                if (last != null && days(last, ctx.diedTo) >= 7) return true
            }
        }
        throw refusal(x, code, message)
    }

    private fun virginia(g: FamilyGraph, x: String, ctx: Facts, election: String?, spouse: Kin?, descendants: List<Kin>): List<Planned> {
        if (spouse == null && descendants.none { it.status == "survives" }) {
            throw refusal(x, "state_heir_class_unmodeled", "Va. Code § 64.2-200(A)(3)-(5), (B)-(C)")
        }
        checkOrdinaryShares(x, ctx, election, "va_ordinary_shares_unconfirmed", "Virginia")
        val children = branches(descendants)
        if (spouse == null) return byBranchRepresentation(x, children, Rational.one, false)
        val nonshared = hasNonsharedDescendant(
            g, "VA", x, ctx, spouse, "va_descendants_unconfirmed",
            "the record does not establish whether a qualifying descendant of ${ctx.name} is outside ${spouse.name}'s line" +
                " under Va. Code § 64.2-200(A)(1)",
        )
        if (!nonshared) return listOf(Planned(spouse.id, Rational.one, spouseAlone))
        return listOf(Planned(spouse.id, Rational.of(1, 3), spouseWithDescendants)) +
            byBranchRepresentation(x, children, Rational.of(2, 3), false).map { Planned(it.heir, it.share, "descendants-with-spouse") }
    }

    private fun alabamaSpouseWithoutDescendants(g: FamilyGraph, x: String, ctx: Facts, spouse: Kin): List<Planned> {
        val possible = g.alabamaParents(x).filter { it.diedTo == null || it.diedTo >= ctx.diedFrom }
        if (possible.any { alabamaSurvivalConfirmed(ctx, it.aliveOn, it.diedFrom) }) {
            throw refusal(x, "al_estate_value_required", "Ala. Code § 43-8-41(2) gives the spouse a dollar amount plus a fraction")
        }
        if (possible.isNotEmpty()) {
            throw refusal(
                x, "state_survivorship_unconfirmed",
                "the record does not establish whether a parent of ${ctx.name} survived for five days under Ala. Code § 43-8-43",
            )
        }
        if (ctx.alabamaParentsComplete != true) {
            throw refusal(
                x, "al_parents_unconfirmed",
                "the record does not account for every eligible parent of ${ctx.name} under Ala. Code § 43-8-41(1)-(2)",
            )
        }
        return listOf(Planned(spouse.id, Rational.one, spouseAlone))
    }

    private fun alabama(g: FamilyGraph, x: String, ctx: Facts, election: String?, spouse: Kin?, descendants: List<Kin>): List<Planned> {
        val hasDescendants = descendants.any { it.status == "survives" }
        if (spouse == null && !hasDescendants) throw refusal(x, "state_heir_class_unmodeled", "Ala. Code § 43-8-42(2)-(4)")
        checkOrdinaryShares(x, ctx, election, "al_ordinary_shares_unconfirmed", "Alabama")
        if (spouse == null) return byBranchRepresentation(x, branches(descendants), Rational.one)
        if (!hasDescendants) return alabamaSpouseWithoutDescendants(g, x, ctx, spouse)
        val nonshared = hasNonsharedDescendant(
            g, "AL", x, ctx, spouse, "al_descendants_unconfirmed",
            "the record does not establish whether ${ctx.name} has surviving issue outside ${spouse.name}'s line" +
                " under Ala. Code § 43-8-41(3)-(4)",
        )
        if (!nonshared) {
            throw refusal(x, "al_estate_value_required", "Ala. Code § 43-8-41(3) gives the spouse a dollar amount plus a fraction")
        }
        return listOf(Planned(spouse.id, half, spouseWithDescendants)) + byBranchRepresentation(x, branches(descendants), half)
    }

    private fun floridaOrNewYork(
        g: FamilyGraph, state: String, x: String, ctx: Facts, spouse: Kin?, descendants: List<Kin>,
    ): List<Planned> {
        // EPTL 5-1.2 can bar the spouse (engine.py reads the same answer). Only a Yes lets a spouse take: a
        // No doesn't establish a disqualification, so it refuses like no answer.
        if (state == "NY" && spouse != null && ctx.specialRightsResolved != true) {
            throw refusal(x, "state_special_rights_unresolved", "New York spousal disqualification (EPTL 5-1.2)")
        }
        if (descendants.none { it.status == "survives" }) {
            if (spouse == null) throw refusal(x, "state_heir_class_unmodeled", "no spouse or descendant survived")
            return listOf(Planned(spouse.id, Rational.one, spouseAlone))
        }
        val children = branches(descendants)
        if (state == "NY") {
            if (spouse != null) {
                throw refusal(x, "ny_estate_value_required", "the spouse's dollar entitlement cannot be divided into land shares")
            }
            return byRepresentation(x, children)
        }
        val plan = mutableListOf<Planned>()
        if (spouse != null) {
            val clause = floridaSpouseQuote(g, x, ctx, spouse)
            plan += Planned(spouse.id, if (clause == spouseWithDescendants) Rational.one else half, clause)
            if (clause == spouseWithDescendants) return plan
        }
        fun split(parent: String, amount: Rational) {
            val lines = liveLines(parent, children)
            if (lines.isEmpty()) return
            val part = amount.dividedBy(lines.size)
            for (kin in lines) {
                if (kin.status == "survives") plan += Planned(kin.id, part, descendantsQuote) else split(kin.id, part)
            }
        }
        split(x, if (spouse != null) half else Rational.one)
        return plan
    }

    private fun plan(
        g: FamilyGraph, state: String, x: String, ctx: Facts, election: String?, spouse: Kin?, descendants: List<Kin>,
    ): List<Planned> = when (state) {
        "NC" -> northCarolina(x, ctx, spouse, descendants)
        "SC" -> southCarolina(x, ctx, election, spouse, descendants)
        "TX" -> texas(x, ctx, election, spouse, descendants)
        "VA" -> virginia(g, x, ctx, election, spouse, descendants)
        "AL" -> alabama(g, x, ctx, election, spouse, descendants)
        else -> floridaOrNewYork(g, state, x, ctx, spouse, descendants)
    }

    /** The settle's family checks (settle.ts checkFamily), before an era that tests after-born children. */
    private fun checkFamily(name: String, spouses: List<Kin>, descendants: List<Kin>): Pair<List<Reason>, List<Kin>> {
        val reasons = mutableListOf<Reason>()
        for (s in spouses) {
            if (s.status == "born_after") {
                val first = s.bornFrom?.toString()
                val last = s.bornTo?.toString()
                val whenBorn = if (first == last) "on $first" else "between $first and $last"
                reasons += Reason("spouse_born_after", "${s.name} was born $whenBorn, after $name died")
            } else if (s.status == "unclear") {
                reasons += Settle.unclear(s.name, name)
            }
        }
        val surviving = spouses.filter { it.status == "survives" }
        if (surviving.size > 1) {
            reasons += Reason("two_spouses", "more than one spouse survived $name: ${surviving.joinToString(", ") { it.name }}")
        }
        val counts = LinkedHashMap<String, Int>()
        for (kin in descendants) counts[kin.id] = (counts[kin.id] ?: 0) + 1
        for (id in Settle.codePointSorted(counts.keys)) {
            val count = counts.getValue(id)
            if (count <= 1) continue
            val who = descendants.first { it.id == id }.name
            reasons += Reason("two_lines_of_descent", "$who descends from $name by $count lines")
        }
        for (kin in descendants) {
            if (kin.status == "born_after" && kin.depth == 1) {
                reasons += Reason("posthumous_child", "${kin.name} was born after $name died; not modeled")
            } else if (kin.status == "born_after") {
                reasons += Reason("born_after", "${kin.name} was born after $name died")
            }
            if (kin.status == "birth_unclear") reasons += Reason("birth_unclear", "${kin.name}'s birth date range overlaps $name's death")
            if (kin.status == "unclear") reasons += Settle.unclear(kin.name, name)
        }
        return reasons to surviving
    }

    private fun checkedShare(x: String, name: String, heir: String, share: Rational, quote: String): StateShare {
        if (share.num.signum() <= 0 || share.num > share.den) {
            throw refusal(
                x, "share_out_of_bounds",
                "a share in $name's estate is not above 0 and at most 1, so the era's rule values cannot be right",
            )
        }
        if (share.num > maxInt64 || share.den > maxInt64) {
            throw refusal(x, "share_arithmetic_out_of_range", "a share in $name's estate is too small to write exactly in 64-bit integers")
        }
        return StateShare(heir, share.num.toLong(), share.den.toLong(), quote)
    }

    fun settle(g: FamilyGraph, state: String, eras: List<StateEra>, x: String): SettledDeath {
        val person = g.person(x) ?: throw refusal(x, "unknown_person", "this person has not been entered")
        val diedFrom = person.diedFrom ?: throw refusal(x, "no_death_date", "${person.name} has no death date")
        val diedTo = person.diedTo!!
        if (g.settled(x)) throw refusal(x, "already_settled", "${person.name}'s death is settled")
        val covering = eras.filter { it.start <= diedFrom && (it.endBefore == null || diedTo < it.endBefore) }
        if (covering.isEmpty()) throw refusal(x, "state_era_unavailable", "no dated rule covers the full death date range")
        if (g.rules.touching(diedFrom, diedTo).size > 1) throw refusal(x, "era_span", "the death date range crosses rule eras")
        val era = covering.first()
        era.gapCode?.let { throw refusal(x, it, era.gapReason) }
        if (!era.verified) throw refusal(x, "unverified_era", "the rule did not pass its source checks")
        if (!era.personChecked) throw refusal(x, "not_person_checked", "the rule has no recorded person check that still counts")
        val tracts = g.heldTracts(x)
        if (tracts.isEmpty()) throw refusal(x, "bad_value", "${person.name} holds no tract in this state")
        if (state == "FL") for (tract in tracts) homestead(x, tract)
        val ctx = Facts(
            x, person.name, diedFrom, diedTo, person.specialRightsResolved,
            if (state == "AL") person.alabamaParentsComplete else null,
            if (state == "AL") person.alabamaSurvivalConfirmed else null,
        )
        if (person.descendantsComplete != true) {
            throw refusal(x, "state_descendants_incomplete", "the record does not confirm a complete list of ${ctx.name}'s descendants")
        }
        checkDepth(g, x, ctx.name)
        val spouses = g.spouses(x)
        val descendants = g.descendants(x)
        checkSurvival(g, state, x, ctx, spouses.map { it to false } + descendants.map { it to true })
        val (reasons, surviving) = checkFamily(ctx.name, spouses, descendants)
        if (reasons.isNotEmpty()) throw StateStop(x, reasons.map { it.code }, reasons.map { it.message })
        val shares = plan(g, state, x, ctx, person.spouseElection, surviving.firstOrNull(), descendants)
            .map { checkedShare(x, ctx.name, it.heir, it.share, it.quote) }
        if (shares.any { share -> era.quotes.none { it.id == share.quote } }) {
            throw refusal(x, "unverified_era", "the rule lacks a required quote")
        }
        // Match the method lines in StateGraph._settle's assumptions, including their order.
        val methodQuotes = mutableListOf<Statute>()
        if (shares.any { it.quote == descendantsQuote || it.quote == "descendants-multiple-lines" || it.quote == "descendants-with-spouse" }) {
            for (methodId in if (state == "TX") listOf("per-capita", "representation") else listOf("representation")) {
                methodQuotes += era.quotes.firstOrNull { it.id == methodId }
                    ?: throw refusal(x, "unverified_era", "the rule lacks a required quote")
            }
        }
        return SettledDeath(x, era.id, shares, methodQuotes)
    }

    /**
     * A Georgia death, as the web's settle(db, x) works it out on the Georgia partition: the core's
     * Settle.era and Settle.plan, reading this graph's rows where the store would be read.
     */
    fun settleGeorgia(g: FamilyGraph, rules: GeorgiaRules, x: String): SettledDeath {
        val person = g.person(x) ?: throw refusal(x, "unknown_person", "this person has not been entered")
        val touching = if (person.diedFrom != null && person.diedTo != null) {
            g.rules.touching(person.diedFrom, person.diedTo).toSet()
        } else {
            emptySet()
        }
        val ctx = DeathContext(
            x, person.name, person.diedFrom, person.diedTo, person.spouseElection, g.settled(x),
            rules.eras.filter { it.id in touching },
        )
        val era = when (val outcome = Settle.era(ctx, false) { g.descentOverBound(x) }) {
            is Outcome.Refused -> throw StateStop(x, outcome.reasons.map { it.code }, outcome.reasons.map { it.message })
            is Outcome.Ok -> outcome.value
        }
        val reads = Settle.Reads(
            survivorship = { rules.survivorship.filter { it.covers(person.diedFrom!!, person.diedTo!!) } },
            personDates = { g.personDates(it) },
            kinOverBound = { g.kinOverBound(x) },
            remoteKin = { g.remoteKin(x) },
            quote = { id ->
                val statute = rules.statute(era.id, id) ?: throw refusal(x, "unverified_era", "the rule lacks a required quote")
                QuoteText(statute.cite, statute.text, statute.url)
            },
        )
        val plan = when (val outcome = Settle.plan(ctx, era, g.spouses(x), g.descendants(x), false, reads)) {
            is Outcome.Refused -> throw StateStop(x, outcome.reasons.map { it.code }, outcome.reasons.map { it.message })
            is Outcome.Ok -> outcome.value
        }
        val shares = plan.shares.map { part ->
            val (num, den) = part.share.int64Parts ?: throw StateStop(
                x, listOf(Settle.outOfRange), listOf(Settle.outOfRangeReason(person.name).message),
            )
            StateShare(part.heir, num, den, part.quote)
        }
        return SettledDeath(x, era.id, shares, assumptions = plan.assumptions)
    }

    /** replay.ts writeDeath: write the shares, then check they sum to 1 and stay within the chain bound. */
    fun writeDeath(g: FamilyGraph, death: SettledDeath) {
        val x = death.person
        val person = g.people.getValue(x)
        val name = person.name
        g.settledUnder[x] = death.era
        for (share in death.shares) {
            g.passed += Passed(x, share.heir, share.num, share.den, death.era, share.quote, person.diedFrom!!, person.diedTo!!)
        }
        val total = try {
            g.sumShares(x)
        } catch (_: IntegerOutOfRange) {
            throw refusal(x, "share_arithmetic_out_of_range", "a share in $name's estate is too small to write exactly in 64-bit integers")
        }
        if (total != (1L to 1L)) throw refusal(x, "shares_do_not_sum", "the shares for $name's death do not add up to exactly 1")
        if (g.chainOverBound()) {
            throw refusal(
                x, "chain_too_deep",
                "settling $name's estate would pass a share through more than 30 deaths in a row from its first holder," +
                    " more than the holdings reads follow",
            )
        }
    }
}
