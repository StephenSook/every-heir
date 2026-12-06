package com.stephensookra.everyheir.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * The two page rules in vectors/opening-and-status.json, which the web and the iPhone core read
 * too: the death an entered family opens on, and when an owner is living on record.
 */
class OpeningTest {
    private val shared = mapper.readTree(repo.resolve("vectors/opening-and-status.json"))

    @Test
    fun everyOpeningCaseOpensOnTheSharedDeath() {
        val cases = shared.required("opening").fieldsOf("cases")
        assertEquals(8, cases.size)
        for (case in cases) {
            val rows = case.fieldsOf("deaths")
            val deaths = rows.map { Opening.Death(it.text("person"), requireNotNull(it.day("died_to")), it.flag("settled")) }
            val index = requireNotNull(Opening.index(deaths, setOf(case.text("holder")))) { case.text("id") }
            assertEquals(case.text("id"), case.text("opens_after"), rows[index].text("person"))
            assertEquals(case.text("id"), case.text("opens_on"), rows[index].text("died_to"))
        }
    }

    @Test
    fun noDeathsOpensOnNothing() {
        assertNull(Opening.index(emptyList(), setOf("first-holder")))
    }

    /** With no settled death and no holder among the deaths, the first death is shown, as before. */
    @Test
    fun noSettledDeathAndNoHolderShowsTheFirst() {
        val deaths = listOf(
            Opening.Death("son", CivilDate.of(1940, 2, 1), settled = false),
            Opening.Death("daughter", CivilDate.of(1950, 2, 1), settled = false),
        )
        assertEquals(0, Opening.index(deaths, setOf("first-holder")))
    }

    @Test
    fun everyLivingCaseMatchesTheSharedAnswer() {
        val cases = shared.required("living_on_record").fieldsOf("cases")
        assertEquals(10, cases.size)
        for (case in cases) {
            val living = Opening.livingOnRecord(case.day("alive_on"), case.day("born_to"), case.day("as_of"))
            assertEquals(case.text("id"), case.flag("living_on_record"), living)
        }
    }

    @Test
    fun noDateIsNeverLivingOnRecord() {
        assertFalse(Opening.livingOnRecord(CivilDate.of(1923, 1, 27), null, null))
    }
}
