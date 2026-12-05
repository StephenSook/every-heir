package com.stephensookra.everyheir.core

import java.time.LocalDate
import java.time.format.DateTimeParseException

typealias CivilDate = LocalDate

private val isoDate = Regex("[0-9]{4}-[0-9]{2}-[0-9]{2}")

fun civilDate(text: String): CivilDate? {
    if (!isoDate.matches(text) || text.startsWith("0000")) return null
    return try {
        LocalDate.parse(text)
    } catch (_: DateTimeParseException) {
        null
    }
}

data class Kin(
    val id: String,
    val name: String,
    val status: String,
    val parent: String? = null,
    val depth: Int = 0,
    val sex: String? = null,
    val birthUnrecorded: Boolean = false,
    // A spouse's recorded birth range, as the spouses read returns it (born_from, born_to): the
    // refusal for a spouse born after the death names it. Null for descendants.
    val bornFrom: CivilDate? = null,
    val bornTo: CivilDate? = null,
)

data class SpouseRule(
    val mode: String,
    val floorNum: Long,
    val floorDen: Long,
    val requiresElection: Boolean,
    val appliesTo: String,
    val unsettledLineCounts: List<Int>,
    // The era's quote that names its floor fraction ("one-fifth"), when the era quotes that clause
    // apart from its child's-part sentence. death_context.cypher reads it from the store.
    val floorQuote: String? = null,
)

data class Era(
    val id: String,
    val title: String,
    val start: CivilDate,
    val endBefore: CivilDate?,
    val verified: Boolean,
    val problems: List<String>,
    val personChecked: Boolean,
    val personProblems: List<String>,
    val gapCode: String?,
    val gapReason: String,
    val descendants: String?,
    val spouse: SpouseRule?,
    // The ids of the quotes the era holds, as death_context returns them. Which rules the era
    // covers follows from them: nearest-degree and after-born-children among them.
    val quoteIds: List<String>,
)

/** A quote's cite, text and url, as quotes_cited returns them. */
data class QuoteText(val cite: String, val text: String, val url: String)

/** One person's recorded dates, as person_dates returns them. */
data class PersonDates(val bornTo: CivilDate?, val diedFrom: CivilDate?, val aliveOn: CivilDate?)

data class SurvivorshipRule(
    val id: String,
    val start: CivilDate,
    val endBefore: CivilDate?,
    val cite: String,
    val verified: Boolean,
    val problems: List<String>,
    val personChecked: Boolean,
    val personProblems: List<String>,
    val quoteText: String,
    val quoteUrl: String,
) {
    fun covers(from: CivilDate, to: CivilDate): Boolean =
        start <= from && (endBefore == null || to < endBefore)
}

data class DeathContext(
    val id: String,
    val name: String,
    val diedFrom: CivilDate?,
    val diedTo: CivilDate?,
    val election: String?,
    val settled: Boolean,
    val eras: List<Era>,
)

data class Reason(val code: String, val message: String)
data class PlannedShare(val heir: String, val share: Rational, val quote: String)

data class Plan(
    val decedent: String,
    val eraId: String,
    val shares: List<PlannedShare>,
    val assumptions: List<String>,
    val personChecked: Boolean,
)

sealed interface Outcome<out T> {
    data class Ok<T>(val value: T) : Outcome<T>
    data class Refused(val reasons: List<Reason>) : Outcome<Nothing>
}

internal fun refuse(code: String, message: String) = Outcome.Refused(listOf(Reason(code, message)))
