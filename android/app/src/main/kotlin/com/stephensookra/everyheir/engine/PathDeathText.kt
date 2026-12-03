package com.stephensookra.everyheir.engine

import com.stephensookra.everyheir.core.CivilDate
import java.time.format.DateTimeFormatter
import java.util.Locale

private val pathDateFormat = DateTimeFormatter.ofPattern("MMMM d, y", Locale.US)

internal fun pathDeathText(name: String, from: CivilDate, to: CivilDate, eraTitle: String): String {
    val first = from.format(pathDateFormat)
    val date = if (from == to) first else "between $first and ${to.format(pathDateFormat)}"
    return "$name died $date. $eraTitle."
}
