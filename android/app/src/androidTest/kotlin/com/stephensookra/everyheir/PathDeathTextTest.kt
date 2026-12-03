package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.engine.pathDeathText
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class PathDeathTextTest {
    // Test fixture with a made-up name, date and rule era.
    @Test
    fun aSingleDayUsesTheWebDateFormat() {
        val day = LocalDate.parse("1920-12-31")
        assertEquals(
            "First holder died December 31, 1920. Test era.",
            pathDeathText("First holder", day, day, "Test era"),
        )
    }

    @Test
    fun aRangeNamesBothDaysInTheWebDateFormat() {
        assertEquals(
            "First holder died between January 1, 1898 and December 31, 1899. Test era.",
            pathDeathText("First holder", LocalDate.parse("1898-01-01"), LocalDate.parse("1899-12-31"), "Test era"),
        )
    }
}
