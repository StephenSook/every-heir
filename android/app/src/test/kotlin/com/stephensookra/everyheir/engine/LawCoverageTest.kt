package com.stephensookra.everyheir.engine

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test

class LawCoverageTest {
    @Test
    fun describesOpenAndClosedRuleDates() {
        val floor = LocalDate.of(1700, 1, 1)
        val start = LocalDate.of(1968, 4, 8)
        val end = LocalDate.of(1969, 7, 1)
        assertEquals("For deaths before July 1, 1969", lawCoverage(floor, end, null))
        assertEquals("For deaths before July 1, 1969", lawCoverage(floor.minusDays(1), end, null))
        assertEquals("For deaths on or after April 8, 1968 and before July 1, 1969", lawCoverage(start, end, null))
        assertEquals("For deaths on or after April 8, 1968", lawCoverage(start, null, null))
        assertEquals(
            "For deaths on or after April 8, 1968 and before July 1, 1969. Not used to settle: ga_1968_gap",
            lawCoverage(start, end, "ga_1968_gap"),
        )
    }
}
