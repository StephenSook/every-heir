package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import ai.relatedb.RelateException
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.*

/** Runs the Kotlin decisions against the verified working store. */
class StoreRunner(assets: AssetManager) {
    private val queries = StoreQueries(assets)

    data class Death(val person: String, val outcome: Outcome<Plan>)
    data class EditOutcome(val result: Edit.Result, val settled: List<Plan>)
    data class Owner(val id: String, val name: String, val num: String, val den: String, val paths: Long, val diedUnsettled: Boolean)
    class HoldingsOutOfRange(val tract: String, val asOf: CivilDate, cause: Throwable) :
        IllegalStateException(Settle.outOfRange, cause)

    /** One call of a family entered from empty, as the engine's `Graph` entry calls take it. */
    sealed interface Entry {
        data class Person(val person: Edit.Person) : Entry
        data class Holding(val holding: Edit.Holding) : Entry
        data class Marriage(val a: String, val b: String) : Entry
        data class Child(val child: String, val parent: String) : Entry
    }

    /**
     * A holding the guard accepts has a part that does not fit the store's 64-bit integer. The
     * guard refuses that as bad_value first, as the engine does, so this is never expected: it
     * stops a write rather than let a changed guard send Relate a number it cannot hold.
     */
    class EntryOutOfRange(val num: String, val den: String, cause: Throwable) :
        IllegalStateException("the holding $num/$den does not fit the store", cause)

    fun settle(db: Database, person: String, development: Boolean = false): Outcome<Plan> =
        db.connect().use { conn -> transact(conn, { it is Outcome.Ok }) { settleIn(conn, person, development) } }

    /** Settles a newly entered family in the order of the deaths query. */
    internal fun settleAll(db: Database, tract: String): List<Death> = db.connect().use { conn ->
        val deaths = deaths(conn)
        val holders = queries.run(conn, "tract_holders", mapOf("tract" to tract))
            .mapTo(mutableSetOf()) { it.text("person") }
        buildList {
            // Someone with no share yet waits, and settles once a settlement gives them one, in
            // date order, as court_check.settle_listed does: a child whose death range starts
            // before the parent's death but who outlived the parent comes first in date order.
            // Someone who died before inheriting never gets one, so their death is left out.
            val waiting = mutableListOf<String>()
            deaths@ for (death in deaths) {
                // A death already settled is skipped, as on the iPhone and in the engine's settle_all.
                if (death.settled) continue
                if (death.id !in holders) {
                    waiting += death.id
                    continue
                }
                var next: String? = death.id
                while (next != null) {
                    val id: String = next
                    val outcome = transact(conn, { it is Outcome.Ok }) { settleIn(conn, id, development = false) }
                    add(Death(id, outcome))
                    when (outcome) {
                        is Outcome.Ok -> outcome.value.shares.mapTo(holders) { it.heir }
                        is Outcome.Refused -> break@deaths
                    }
                    next = waiting.firstOrNull { it in holders }?.also { waiting.remove(it) }
                }
            }
        }
    }

    /** First-launch replay follows the export's order and stops settling at the first refusal. */
    fun replay(db: Database, people: List<String>, development: Boolean = false): List<Death> =
        db.connect().use { conn ->
            var blocked: String? = null
            people.map { person ->
                val outcome = blocked?.let { Outcome.Refused(listOf(Settle.earlierDeathRefused(it))) }
                    ?: transact(conn, { it is Outcome.Ok }) { settleIn(conn, person, development) }
                if (outcome is Outcome.Refused && blocked == null) blocked = person
                Death(person, outcome)
            }
        }

    /** A refusal rolls back every fact and derived share written during this edit. */
    fun edit(db: Database, change: Edit.Change, development: Boolean = false): EditOutcome =
        edit(db, listOf(change), development)

    fun edit(
        db: Database,
        changes: List<Edit.Change>,
        development: Boolean = false,
        validate: (Database.Connection, List<Plan>) -> Unit = { _, _ -> },
    ): EditOutcome =
        db.connect().use { conn ->
            require(changes.isNotEmpty())
            transact(conn, { it.result.committed }) {
                val before = deaths(conn)
                queries.run(conn, "clear_derived")
                for (change in changes) {
                    val failure = apply(conn, change)
                    if (failure != null) return@transact EditOutcome(Edit.Result.refused(failure), emptyList())
                }
                val after = deaths(conn)
                val plans = mutableListOf<Plan>()
                val result = Edit.replay(before, after) { death ->
                    when (val outcome = settleIn(conn, death.id, development)) {
                        is Outcome.Refused -> outcome.reasons
                        is Outcome.Ok -> {
                            plans += outcome.value
                            null
                        }
                    }
                }
                if (result.committed) validate(conn, plans)
                EditOutcome(result, if (result.committed) plans else emptyList())
            }
        }

    /**
     * One call of a family entered into a copy of the rules-only store, in one transaction:
     * `settled_count` first (facts freeze once a death is settled), then the call's guard
     * reads, then its write. Null once written; otherwise why it was refused, rolled back so
     * nothing is written.
     */
    fun enter(db: Database, entry: Entry): Reason? =
        db.connect().use { conn -> transact(conn, { it == null }) { enterIn(conn, entry) } }

    private fun enterIn(conn: Database.Connection, entry: Entry): Reason? {
        val settled = Math.toIntExact(queries.run(conn, "settled_count").single().integer("n"))
        Edit.checkOpen(settled)?.let { return it }
        return when (entry) {
            is Entry.Person -> apply(conn, Edit.Change.AddPerson(entry.person))
            is Entry.Marriage -> apply(conn, Edit.Change.AddMarriage(entry.a, entry.b))
            is Entry.Child -> apply(conn, Edit.Change.AddChild(entry.child, entry.parent))
            is Entry.Holding -> {
                val h = entry.holding
                Edit.checkHolding(
                    h,
                    entered = {
                        queries.run(conn, "count_people", mapOf("ids" to listOf(h.person))).single().integer("n") == 1L
                    },
                    holders = {
                        queries.run(conn, "tract_holders", mapOf("tract" to h.tract)).map {
                            Edit.Holder(it.text("person"), Rational.fromWire(it.text("num"), it.text("den")))
                        }
                    },
                )?.let { return it }
                val (num, den) = try {
                    Rational.wireInteger(h.num).longValueExact() to Rational.wireInteger(h.den).longValueExact()
                } catch (error: ArithmeticException) {
                    throw EntryOutOfRange(h.num, h.den, error)
                }
                queries.run(
                    conn, "add_holding",
                    mapOf("person" to h.person, "tract" to h.tract, "tract_name" to h.tractName, "num" to num, "den" to den),
                )
                null
            }
        }
    }

    fun owners(conn: Database.Connection, tract: String, asOf: CivilDate): List<Owner> {
        val rows = try {
            queries.run(conn, "holdings", mapOf("tract" to tract, "as_of" to asOf.toString()))
        } catch (error: RelateException) {
            if (!error.isOutOfRange()) throw error
            throw HoldingsOutOfRange(tract, asOf, error)
        }
        return rows.map { row ->
            Owner(
                row.text("owner"), row.text("name"), Rational.wireText(row.text("num")),
                Rational.wireText(row.text("den")), row.integer("paths"), row.flag("died_unsettled"),
            )
        }
    }

    private fun settleIn(conn: Database.Connection, person: String, development: Boolean): Outcome<Plan> {
        val who = mapOf("x" to person)
        val context = queries.run(conn, "death_context", who).single().deathContext()
        val era = when (val outcome = Settle.era(context, development) {
            queries.run(conn, "descent_over_bound", who).single().flag("over")
        }) {
            is Outcome.Refused -> return outcome
            is Outcome.Ok -> outcome.value
        }
        val spouses = queries.run(conn, "spouses", who).map { it.spouse() }
        val descendants = queries.run(conn, "descendants", who).map { it.descendant() }
        // The later reads, each run only where the core asks for it, on this connection.
        val reads = Settle.Reads(
            survivorship = {
                queries.run(
                    conn, "survivorship_rule",
                    mapOf("died_from" to context.diedFrom.toString(), "died_to" to context.diedTo.toString()),
                ).map { it.survivorship() }
            },
            personDates = { id -> queries.run(conn, "person_dates", mapOf("id" to id)).single().settleDates() },
            kinOverBound = { queries.run(conn, "kin_over_bound", who).single().flag("over") },
            remoteKin = { queries.run(conn, "remote_kin", who).map { it.remoteKin() } },
            quote = { id ->
                val cited = listOf(mapOf("era" to era.id, "quote" to id))
                queries.run(conn, "quotes_cited", mapOf("cited" to cited)).single().let {
                    QuoteText(it.text("cite"), it.text("text"), it.text("url"))
                }
            },
        )
        val plan = when (val outcome = Settle.plan(context, era, spouses, descendants, development, reads)) {
            is Outcome.Refused -> return outcome
            is Outcome.Ok -> outcome.value
        }
        val shares = plan.shares.map { part ->
            val (num, den) = part.share.int64Parts
                ?: return Outcome.Refused(listOf(Settle.outOfRangeReason(context.name)))
            mapOf("heir" to part.heir, "num" to num, "den" to den, "quote" to part.quote)
        }
        val total = try {
            queries.run(conn, "write_shares", mapOf("x" to person, "rule" to era.id, "shares" to shares))
            queries.run(conn, "sum_shares", who).singleOrNull()
        } catch (error: RelateException) {
            if (!error.isOutOfRange()) throw error
            return Outcome.Refused(listOf(Settle.outOfRangeReason(context.name)))
        }
        if (total == null || !Settle.sumIsOne(total.text("num"), total.text("den"))) {
            return Outcome.Refused(listOf(Settle.notOne(context.name)))
        }
        if (queries.run(conn, "chain_over_bound").single().flag("over")) {
            return Outcome.Refused(listOf(Settle.chainTooDeep(context.name)))
        }
        return Outcome.Ok(plan)
    }

    private fun apply(conn: Database.Connection, change: Edit.Change): Reason? {
        return when (change) {
            is Edit.Change.AddPerson -> {
                Edit.checkPerson(change.person)?.let { return it }
                try {
                    queries.run(conn, "add_person", change.person.params())
                    null
                } catch (error: RelateException) {
                    if (!error.code.endsWith(".ConstraintValidationFailed")) throw error
                    Edit.duplicatePerson(change.person.id)
                }
            }
            is Edit.Change.AddChild -> {
                val link = mapOf("child" to change.child, "parent" to change.parent)
                val row = queries.run(conn, "guard_add_child", link).singleOrNull()?.childGuard()
                Edit.checkChild(change.child, change.parent, row, cyclePath = {
                    val pairs = listOf(listOf(change.parent, change.child))
                    queries.run(conn, "loop_path", mapOf("pairs" to pairs)).single().strings("ids")
                }, marriedLinkPath = {
                    queries.run(conn, "married_link_path", link).single().strings("ids")
                })?.let { return it }
                queries.run(conn, "add_child", link)
                null
            }
            is Edit.Change.AddMarriage -> {
                val pair = mapOf("a" to change.a, "b" to change.b)
                Edit.checkMarriage(change.a, change.b, countPeople = {
                    val row = queries.run(conn, "count_people", mapOf("ids" to listOf(change.a, change.b))).single()
                    Math.toIntExact(row.integer("n"))
                }, marriedInLine = {
                    queries.run(conn, "guard_add_marriage", pair).single().flag("married_in_line")
                }, path = {
                    val pairs = listOf(listOf(change.a, change.b), listOf(change.b, change.a))
                    queries.run(conn, "loop_path", mapOf("pairs" to pairs)).single().strings("ids")
                })?.let { return it }
                queries.run(conn, "add_marriage", pair)
                null
            }
            is Edit.Change.Move -> {
                val id = change.dates.id
                when (val outcome = Edit.moveDates(change.dates, read = {
                    queries.run(conn, "person_dates", mapOf("id" to id)).singleOrNull()?.personDates()
                }, guardDates = { from, to ->
                    queries.run(
                        conn, "guard_dates",
                        mapOf("id" to id, "born_from" to from?.toString(), "born_to" to to?.toString()),
                    ).single().datesGuard()
                })) {
                    is Outcome.Refused -> outcome.reasons.single()
                    is Outcome.Ok -> {
                        val d = outcome.value
                        queries.run(
                            conn, "set_dates",
                            mapOf(
                                "id" to id, "born_from" to d.bornFrom?.toString(), "born_to" to d.bornTo?.toString(),
                                "died_from" to d.diedFrom?.toString(), "died_to" to d.diedTo?.toString(),
                                "alive_on" to d.aliveOn?.toString(),
                            ),
                        )
                        null
                    }
                }
            }
            is Edit.Change.Unknown -> Edit.unknownKind(change.kind)
        }
    }

    private fun deaths(conn: Database.Connection): List<Edit.DeathRow> =
        queries.run(conn, "deaths").map { it.deathRow() }

    private fun RelateException.isOutOfRange(): Boolean = message.orEmpty().contains("integer out of range")
}

internal fun <T> transact(conn: Database.Connection, commit: (T) -> Boolean, work: () -> T): T {
    conn.begin()
    val result = try {
        val value = work()
        if (commit(value)) {
            conn.commit()
            return value
        }
        value
    } catch (error: Throwable) {
        try {
            conn.rollback()
        } catch (rollback: Throwable) {
            error.addSuppressed(rollback)
        }
        throw error
    }
    conn.rollback()
    return result
}
