package com.stephensookra.everyheir.engine

import com.stephensookra.everyheir.core.CivilDate
import java.time.format.DateTimeFormatter
import java.util.Locale

private val pathDateFormat = DateTimeFormatter.ofPattern("MMMM d, y", Locale.US)

internal fun deathSentence(name: String, from: CivilDate, to: CivilDate): String {
    val first = from.format(pathDateFormat)
    val date = if (from == to) first else "between $first and ${to.format(pathDateFormat)}"
    return "$name died $date."
}

internal fun pathDeathText(name: String, from: CivilDate, to: CivilDate, eraTitle: String): String =
    "${deathSentence(name, from, to)} $eraTitle."
