package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.*

internal typealias Row = Map<String, Any?>

/** Every statement comes from the bundled shared catalog. */
internal class StoreQueries(private val assets: AssetManager) {
    fun run(conn: Database.Connection, name: String, params: Map<String, Any?> = emptyMap()): List<Row> {
        val result = conn.query(BundledCypher.text(assets, name), params)
        val columns = result.columns()
        return result.rows().map { row ->
            check(row.size == columns.size) { "$name returned a row of the wrong width" }
            columns.zip(row).toMap()
        }
    }
}

internal fun Row.text(key: String): String = getValue(key) as String
internal fun Row.optionalText(key: String): String? = getValue(key) as String?
internal fun Row.day(key: String): CivilDate? {
    val value = getValue(key) as CivilDate? ?: return null
    return requireNotNull(civilDate(value.toString())) { "invalid calendar day $value" }
}

internal fun Row.flag(key: String): Boolean = getValue(key) as Boolean
internal fun Row.integer(key: String): Long = getValue(key) as Long
internal fun Row.strings(key: String): List<String> = (getValue(key) as List<*>).map { it as String }

@Suppress("UNCHECKED_CAST")
internal fun Row.nested(key: String): List<Row> = (getValue(key) as List<*>).map { it as Row }

internal fun Row.deathContext() = DeathContext(
    text("id"), text("name"), day("died_from"), day("died_to"), optionalText("election"), flag("settled"),
    nested("eras").map { it.era() },
)

private fun Row.era() = Era(
    text("id"), text("title"), requireNotNull(day("start")), day("end_before"), flag("verified"),
    strings("problems"), flag("person_checked"), strings("person_problems"), optionalText("gap_code"),
    optionalText("gap_reason").orEmpty(), optionalText("descendants"), optionalText("spouse_mode")?.let { mode ->
        SpouseRule(
            mode, integer("floor_num"), integer("floor_den"), flag("requires_election"), text("applies_to"),
            (getValue("unsettled_line_counts") as List<*>?).orEmpty().map { Math.toIntExact(it as Long) },
            floorQuote = optionalText("floor_quote"),
        )
    },
    nested("quotes").map { it.text("id") },
)

// The birth range names a spouse born after the death in its refusal.
internal fun Row.spouse() = Kin(
    text("id"), text("name"), text("status"), sex = optionalText("sex"), bornFrom = day("born_from"),
    bornTo = day("born_to"),
)

internal fun Row.descendant() = Kin(
    text("id"), text("name"), text("status"), optionalText("parent"), Math.toIntExact(integer("depth")),
    birthUnrecorded = flag("birth_unrecorded"),
)

@Suppress("UNCHECKED_CAST")
internal fun Row.survivorship(): SurvivorshipRule {
    val quote = getValue("quote") as Row
    return SurvivorshipRule(
        text("id"), requireNotNull(day("start")), day("end_before"), text("cite"), flag("verified"),
        strings("problems"), flag("person_checked"), strings("person_problems"), quote.text("text"), quote.text("url"),
    )
}

// A remote_kin row: a relative reached by one path up to a common ancestor and one down.
internal fun Row.remoteKin() = RemoteKin(
    text("id"), text("name"), text("status"), strings("up_path"), strings("down_path"), flag("birth_unrecorded"),
)

internal fun Row.deathRow() = Edit.DeathRow(text("id"), text("name"), flag("settled"))

internal fun Row.personDates() = Edit.PersonDates(
    text("name"), day("born_from"), day("born_to"), day("died_from"), day("died_to"), day("alive_on"),
)

// The dates the after-born rule reads.
internal fun Row.settleDates() = PersonDates(day("born_to"), day("died_from"), day("alive_on"))

internal fun Row.datesGuard() = Edit.DatesGuard(
    flag("born_before_parent"),
    nested("together").map {
        Edit.Together(it.text("id"), requireNotNull(it.day("died_from")), requireNotNull(it.day("died_to")), it.day("alive_on"))
    },
)

internal fun Row.childGuard() = Edit.ChildGuard(
    flag("cycle"), flag("born_before_parent"), flag("already_linked"), flag("married_in_line"),
)

internal fun Edit.Person.params(): Map<String, Any?> = mapOf(
    "id" to id, "name" to name, "born_from" to born?.from?.toString(), "born_to" to born?.to?.toString(),
    "died_from" to died?.from?.toString(), "died_to" to died?.to?.toString(), "alive_on" to aliveOn?.toString(),
    "sex" to sex, "spouse_election" to spouseElection,
)
