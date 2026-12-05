package com.stephensookra.everyheir.core

import org.junit.Assert.assertEquals
import org.junit.Test

class SearchTermsTest {
    @Test
    fun sharedTermsMatchAllFourteenVectors() {
        val cases = mapper.readTree(repo.resolve("vectors/search-terms.json")).fieldsOf("vectors")
        assertEquals(14, cases.size)
        for (case in cases) {
            val text = case.text("text")
            assertEquals(text, case.optionalText("sent"), terms(text))
        }
    }

    @Test
    fun countsCodePointsAndAcceptsEveryLetterAndNumberCategory() {
        assertEquals(null, terms("𐐀 a\u0301"))
        assertEquals("𐐀𐐁 Ⅳ²", terms("𐐀𐐁_Ⅳ²"))
    }
}
