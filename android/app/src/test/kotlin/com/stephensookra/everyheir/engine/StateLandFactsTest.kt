package com.stephensookra.everyheir.engine

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/** The answers the state land form keeps, and the births it reads, as the web's family form does. */
class StateLandFactsTest {
    private val answered = StateLand.Facts(
        state = "NC",
        born = mapOf("first-holder" to "1940"),
        complete = mapOf("first-holder" to true),
        rights = mapOf("first-holder" to true),
        parents = mapOf("first-holder" to true),
        survival = mapOf("first-holder" to true),
        homestead = mapOf("first-holder" to false),
    )

    // state-family-fields.tsx: a change of state clears the estate answers given for the old one.
    @Test
    fun aNewStateClearsTheEstateAnswers() {
        val moved = answered.withState("SC")
        assertEquals("SC", moved.state)
        assertTrue(moved.rights.isEmpty())
        assertTrue(moved.parents.isEmpty())
        assertTrue(moved.survival.isEmpty())
        assertTrue(moved.homestead.isEmpty())
        assertEquals(answered.complete, moved.complete)
        assertEquals(answered.born, moved.born)
        assertSame(answered, answered.withState("NC"))
    }

    @Test
    fun aBirthYearOrMonthReadsAsItsFirstAndLastDays() {
        assertEquals("1950-01-01" to "1950-12-31", StateLand.Facts(born = mapOf("a" to "1950")).bornRange("a"))
        assertEquals("1952-02-01" to "1952-02-29", StateLand.Facts(born = mapOf("a" to "1952-02")).bornRange("a"))
        // The last month a date can name does not run past the year 9999.
        assertEquals("9999-12-01" to "9999-12-31", StateLand.Facts(born = mapOf("a" to "9999-12")).bornRange("a"))
        assertEquals("1950-06-01" to "1950-06-01", StateLand.Facts(born = mapOf("a" to "1950-06-01")).bornRange("a"))
        // A month that does not exist is passed on as typed, for the engine to refuse; nothing throws.
        assertEquals("2024-13" to "2024-13", StateLand.Facts(born = mapOf("a" to "2024-13")).bornRange("a"))
        assertFalse(StateLand.Facts(born = mapOf("a" to "1950")).bornProblem)
        assertTrue(StateLand.Facts(born = mapOf("a" to "June 1950")).bornProblem)
    }
}
