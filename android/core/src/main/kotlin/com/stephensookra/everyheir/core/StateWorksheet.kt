package com.stephensookra.everyheir.core

import java.math.BigInteger

/** One step of a line of descent: a death passing [share] from [from] to [to] under [statute]. */
data class StatePathStep(
    val from: String,
    val to: String,
    val share: Rational,
    /** The line's share after this step. */
    val running: Rational,
    val statute: Statute,
    val eraTitle: String,
    val deathFrom: CivilDate,
    val deathTo: CivilDate,
)

/** One line from a first holder ([start], who held [initial]) to the owner. */
data class StatePathLine(val start: String, val initial: Rational, val steps: List<StatePathStep>, val product: Rational)

data class StateOwner(val owner: String, val share: Rational, val diedUnsettled: Boolean, val lines: List<StatePathLine>)

/** Why a tract shows no owners, or a later death that could not be worked out: codes, the person, the engine's sentences. */
data class StateTractStop(val codes: List<String>, val about: String? = null, val messages: List<String> = emptyList())

sealed interface StateTract {
    val id: String
    val name: String
    val state: String

    /** The owners on the date. [later]: a death after the date that this state's rules could not work out. */
    data class Shares(
        override val id: String,
        override val name: String,
        override val state: String,
        val owners: List<StateOwner>,
        val methodQuotes: List<Statute>,
        val later: StateTractStop?,
    ) : StateTract

    /** No owners: a death on or before the date was stopped, or (with [entry]) a fact could not be entered. */
    data class Stopped(
        override val id: String,
        override val name: String,
        override val state: String,
        val stop: StateTractStop,
        val entry: Boolean = false,
    ) : StateTract
}

/** The land page's answer for one date: each tract in the order the family names it. */
data class StateWorksheet(
    val asOf: String,
    val tracts: List<StateTract>,
    val people: List<Pair<String, String>>,
    /** The people whose deaths were worked out, in any state. */
    val settled: List<String>,
) {
    fun name(id: String): String = people.firstOrNull { it.first == id }?.second ?: id
}

/**
 * A port of web/src/engine/state-worksheet.ts: the family is entered into one graph per state, each
 * state's deaths are worked out under that state's rules (Georgia's through the core's Settle), and
 * each tract's owners are read on the date. A fact one state's graph refuses stops only that state's
 * tracts, as in the Python state report.
 */
class StateWorksheets(private val book: StateRuleBook) {
    private val maxHolding: BigInteger = BigInteger.ONE.shiftLeft(63)

    private class DeathOutcome(val person: String, val settled: Boolean, val codes: List<String>, val messages: List<String>)

    /** Reads the worksheet, or throws a [StateStop] for a date or family the web refuses as a whole. */
    fun read(family: StateFamily, asOf: String): StateWorksheet {
        if (civilDate(asOf) == null) throw refusal(null, "bad_value")
        val first = family.people.flatMap { listOfNotNull(it.born?.first, it.died?.first, it.aliveOn) }
            .filter { it.isNotEmpty() }.sorted().firstOrNull()
        if (first != null && asOf < first) throw refusal("", "as_of_before_record", "Use $first or a later date.")
        val states = LinkedHashMap<String, MutableList<StateFamily.Holding>>()
        val tractStates = LinkedHashMap<String, String>()
        for (holding in family.holdings) {
            val state = holding.state ?: States.georgia
            if (tractStates[holding.tract]?.let { it != state } == true) {
                throw refusal(holding.person, "bad_value", "all holdings of a tract need the same state")
            }
            tractStates[holding.tract] = state
            states.getOrPut(state) { mutableListOf() } += holding
        }
        val names = family.people.associate { it.id to it.name }
        val settled = mutableListOf<String>()
        val tracts = states.flatMap { (state, holdings) ->
            try {
                val (partition, done) = readPartition(family, state, holdings, asOf)
                settled += done
                partition
            } catch (stop: StateStop) {
                val about = stop.death?.let { names[it] }
                holdings.map { it.tract }.distinct().map { id ->
                    StateTract.Stopped(
                        id, holdings.first { it.tract == id }.tractName, state,
                        StateTractStop(stop.codes, about, stop.messages), entry = true,
                    )
                }
            }
        }
        val byId = tracts.associateBy { it.id }
        return StateWorksheet(asOf, tractStates.keys.map { byId.getValue(it) }, family.people.map { it.id to it.name }, settled)
    }

    private fun rulesFor(state: String): PartitionRules = if (state == States.georgia) {
        PartitionRules.Georgia(book.georgia)
    } else {
        if (state !in States.names) throw refusal(null, "bad_value")
        PartitionRules.Other(state, book.erasFor(state))
    }

    private fun day(value: String?): CivilDate? {
        if (value == null) return null
        return civilDate(value) ?: throw refusal(null, "bad_value")
    }

    private fun span(value: Pair<String, String>?): Pair<CivilDate?, CivilDate?> {
        if (value == null) return null to null
        if (value.first.isEmpty() || value.second.isEmpty()) throw refusal(null, "bad_value")
        val from = day(value.first)!!
        val to = day(value.second)!!
        if (from > to) throw refusal(null, "bad_date_range")
        return from to to
    }

    /** edit-facts.ts applyChange for add_person: dates, sex, election, then a repeated id. */
    private fun addPerson(g: FamilyGraph, p: StateFamily.Person): GraphPerson {
        val (bornFrom, bornTo) = span(p.born)
        val (diedFrom, diedTo) = span(p.died)
        val aliveOn = day(p.aliveOn)
        if (diedTo != null && ((bornFrom != null && bornFrom > diedTo) || (aliveOn != null && aliveOn > diedTo))) {
            throw refusal(null, "bad_date_range")
        }
        if (p.sex != null && p.sex != "F" && p.sex != "M") throw refusal(null, "bad_value")
        if (p.spouseElection != null && p.spouseElection !in setOf("child_part", "dower", "none")) throw refusal(null, "bad_value")
        if (p.id in g.people) throw refusal(null, "duplicate_person")
        return GraphPerson(p.id, p.name, bornFrom, bornTo, diedFrom, diedTo, aliveOn, p.sex, p.spouseElection).also { g.people[p.id] = it }
    }

    /** add_child with a yes to the eligibility question, behind guard_add_child.cypher. */
    private fun addChild(g: FamilyGraph, child: String, parent: String) {
        val c = g.person(child) ?: throw refusal(null, "unknown_person")
        val p = g.person(parent) ?: throw refusal(null, "unknown_person")
        if (child == parent || g.descendsFrom(parent, child)) throw refusal(null, "cycle")
        if (c.bornTo != null && p.bornFrom != null && c.bornTo < p.bornFrom) throw refusal(null, "child_born_before_parent")
        if ((child to parent) in g.childOf) throw refusal(null, "already_linked")
        val marriedInLine = g.married.flatMap { listOf(it, it.second to it.first) }.any { (d, u) ->
            (d == child || g.descendsFrom(d, child)) && (u == parent || g.descendsFrom(parent, u))
        }
        if (marriedInLine) throw refusal(null, "married_in_line")
        g.childOf += child to parent
    }

    private fun addMarriage(g: FamilyGraph, a: String, b: String) {
        if (a == b) throw refusal(null, "bad_value")
        if (g.person(a) == null || g.person(b) == null) throw refusal(null, "unknown_person")
        if (g.descendsFrom(a, b) || g.descendsFrom(b, a)) throw refusal(null, "married_in_line")
        g.married += a to b
    }

    private fun outlived(person: GraphPerson, other: GraphPerson): Boolean {
        val end = other.diedTo ?: return false
        return listOfNotNull(person.diedFrom, person.aliveOn).any { it > end }
    }

    /** own-family.ts enterHolding. */
    private fun enterHolding(g: FamilyGraph, h: StateFamily.Holding) {
        if (h.num.signum() <= 0 || h.num > h.den || h.den >= maxHolding) throw refusal(null, "bad_value")
        if (g.person(h.person) == null) throw refusal(null, "unknown_person")
        val holders = g.held.filter { it.tract == h.tract }
        if (holders.any { it.person == h.person }) throw refusal(null, "duplicate_holding")
        val total = holders.fold(Rational.of(h.num, h.den)) { sum, it -> sum + Rational.of(it.num, it.den) }
        if (total > Rational.one) throw refusal(null, "tract_over_one")
        if (h.tract !in g.tracts) g.tracts[h.tract] = GraphTract(h.tract, h.tractName)
        g.held += Held(h.person, h.tract, h.num.toLong(), h.den.toLong())
    }

    private fun openPartition(family: StateFamily, state: String, holdings: List<StateFamily.Holding>): FamilyGraph {
        val g = FamilyGraph(rulesFor(state))
        for (p in family.people) {
            val person = addPerson(g, p)
            p.descendantsComplete?.let { person.descendantsComplete = it }
            p.specialRightsResolved?.let { person.specialRightsResolved = it }
            if (state == "AL" && (p.alabamaParentsComplete != null || p.alabamaSurvivalConfirmed != null)) {
                person.alabamaParentsComplete = p.alabamaParentsComplete
                person.alabamaSurvivalConfirmed = p.alabamaSurvivalConfirmed
            }
        }
        for (link in family.children) addChild(g, link.first, link.second)
        for (link in family.marriages) addMarriage(g, link.first, link.second)
        // engine.py add_simultaneous_death: two people, both entered, both with a death date, and
        // dates that do not already show who died first.
        for ((a, b) in family.simultaneousDeaths) {
            if (a == b) throw refusal(a, "bad_value", "a death cannot be simultaneous with itself")
            val pa = g.person(a)
            val pb = g.person(b)
            if (pa == null || pb == null) throw refusal(a, "unknown_person", "$a or $b has not been entered")
            if (pa.diedFrom == null || pb.diedFrom == null) throw refusal(a, "bad_value", "$a and $b both need a recorded date of death")
            if (outlived(pa, pb) || outlived(pb, pa)) throw refusal(a, "deaths_ordered", "the dates show which of $a and $b died first")
            g.diedWith += a to b
        }
        val homesteads = LinkedHashMap<String, LinkedHashMap<String, Boolean>>()
        val people = family.people.map { it.id }.toSet()
        for (h in holdings) {
            enterHolding(g, h)
            val answers = homesteads.getOrPut(h.tract) { LinkedHashMap() }
            for ((id, answer) in h.homestead.orEmpty()) {
                if (id !in people) throw refusal(id, "unknown_person", "homestead evidence names an unknown person")
                if (state != "FL" || (answers.containsKey(id) && answers[id] != answer)) {
                    throw refusal(id, "bad_value", "the homestead answers are not valid for this tract")
                }
                answers[id] = answer
            }
        }
        for ((tract, answers) in homesteads) {
            g.tracts[tract] = g.tracts.getValue(tract).copy(
                yes = answers.filterValues { it }.keys.toList(), no = answers.filterValues { !it }.keys.toList(),
            )
        }
        return g
    }

    private fun readPartition(
        family: StateFamily, state: String, holdings: List<StateFamily.Holding>, asOf: String,
    ): Pair<List<StateTract>, List<String>> {
        var db = openPartition(family, state, holdings)
        val listed = family.deaths ?: db.deaths()
        val written = mutableListOf<SettledDeath>()
        val outcomes = settleListed(listed, holdings.map { it.person }.toMutableSet()) { id ->
            val death = if (state == States.georgia) {
                StateSettle.settleGeorgia(db, book.georgia, id)
            } else {
                StateSettle.settle(db, state, book.erasFor(state), id)
            }
            // The trial graph: the shares are written to a copy, and the copy is kept only if every check passes.
            val trial = db.copy()
            StateSettle.writeDeath(trial, death)
            if (state == "FL") StateSettle.checkFloridaTransfers(trial, id)
            db = trial
            written += death
            death
        }
        val people = family.people.associateBy { it.id }
        val stopped = outcomes.firstOrNull { o ->
            val from = people[o.person]?.died?.first
            !o.settled && (from == null || from <= asOf)
        }
        // The first death after the date that could not be worked out, named beside the owners.
        val refused = outcomes.firstOrNull { !it.settled }
        fun name(id: String) = people[id]?.name
        val tracts = tractResults(
            db, state, holdings, asOf, written,
            stopped?.let { StateTractStop(it.codes, name(it.person), it.messages) },
            if (refused != null && stopped == null) StateTractStop(refused.codes, name(refused.person), refused.messages) else null,
        )
        return tracts to outcomes.filter { it.settled }.map { it.person }
    }

    /**
     * replay.ts settleAfterEdit with nothing settled before: the listed deaths in order. A death whose
     * person holds nothing yet waits until a settlement gives them a share (and is left out if none
     * does), and the first refusal stops every death after it (earlier_death_refused).
     */
    private fun settleListed(listed: List<String>, holders: MutableSet<String>, settleOne: (String) -> SettledDeath): List<DeathOutcome> {
        val out = mutableListOf<DeathOutcome>()
        val waiting = mutableListOf<String>()
        var blocked = false
        fun next(id: String) {
            val death = try {
                settleOne(id)
            } catch (stop: StateStop) {
                out += DeathOutcome(id, false, stop.codes, stop.messages)
                blocked = true
                return
            }
            out += DeathOutcome(id, true, emptyList(), emptyList())
            for (share in death.shares) holders += share.heir
        }
        for (id in listed) {
            if (blocked) {
                out += DeathOutcome(id, false, listOf("earlier_death_refused"), emptyList())
                continue
            }
            if (id !in holders) {
                waiting += id
                continue
            }
            next(id)
            while (!blocked) {
                val ready = waiting.firstOrNull { it in holders } ?: break
                waiting.remove(ready)
                next(ready)
            }
        }
        return out
    }

    private fun tractResults(
        db: FamilyGraph, state: String, holdings: List<StateFamily.Holding>, asOf: String,
        written: List<SettledDeath>, stopped: StateTractStop?, later: StateTractStop?,
    ): List<StateTract> {
        val tracts = LinkedHashMap<String, String>()
        for (h in holdings) tracts.putIfAbsent(h.tract, h.tractName)
        fun stoppedAll(stop: StateTractStop) = tracts.map { (id, name) -> StateTract.Stopped(id, name, state, stop) }
        if (stopped != null) return stoppedAll(stopped)
        val date = civilDate(asOf)!!
        // As the Python state report does, read the tracts in id order, each one's owners and then its
        // unclear deaths. The first problem withholds the whole partition.
        val owners = HashMap<String, List<OwnerRow>>()
        for (id in Settle.codePointSorted(tracts.keys)) {
            owners[id] = try {
                db.holdings(id, date)
            } catch (_: IntegerOutOfRange) {
                return stoppedAll(StateTractStop(listOf(Settle.outOfRange)))
            }
            val unclear = db.holdingsUnclear(id, date).firstOrNull()
            if (unclear != null) return stoppedAll(StateTractStop(listOf("as_of_unclear"), unclear.name))
        }
        return tracts.map { (id, name) ->
            val rows = owners.getValue(id)
            val lines = pathsFor(db, id, date)
            val stateOwners = rows.map { row ->
                StateOwner(row.owner, Rational.of(row.num, row.den), row.diedUnsettled, lines[row.owner].orEmpty())
            }
            // A tract only shows quotes for deaths along its owners' paths on the requested date.
            val deaths = lines.values.flatten().flatMap { line -> line.steps.map { it.from } }.toSet()
            val methods = LinkedHashMap<String, Statute>()
            for (death in written) if (death.person in deaths) for (quote in death.methodQuotes) methods[quote.key] = quote
            StateTract.Shares(id, name, state, stateOwners, methods.values.toList(), later)
        }
    }

    /** paths.ts ownerPathsReader: each owner's lines, each step with the statute and era it cites. */
    private fun pathsFor(db: FamilyGraph, tract: String, asOf: CivilDate): Map<String, List<StatePathLine>> {
        val out = LinkedHashMap<String, MutableList<StatePathLine>>()
        for (row in db.ownerPaths(tract, asOf)) {
            val initial = Rational.of(row.heldNum, row.heldDen)
            var product = initial
            val steps = row.steps.mapIndexed { index, step ->
                val (statute, title) = db.rules.citation(step.rule, step.quote)
                    ?: error("Missing rule or quote ${step.rule}/${step.quote}.")
                val share = Rational.of(step.num, step.den)
                product *= share
                StatePathStep(row.ids[index], row.ids[index + 1], share, product, statute, title, step.diedFrom, step.diedTo)
            }
            out.getOrPut(row.owner) { mutableListOf() } += StatePathLine(row.start, initial, steps, product)
        }
        return out
    }
}
