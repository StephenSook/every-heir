package com.stephensookra.everyheir.engine

import com.stephensookra.everyheir.core.CivilDate

private val earliestRule = CivilDate.of(1700, 1, 1)

internal fun lawCoverage(start: CivilDate, end: CivilDate?, unused: String?): String = buildString {
    if (end != null && start <= earliestRule) {
        append("For deaths before ${longDateText(end)}")
    } else {
        append("For deaths on or after ${longDateText(start)}")
        if (end != null) append(" and before ${longDateText(end)}")
    }
    if (unused != null) append(". Not used to settle: $unused")
}
