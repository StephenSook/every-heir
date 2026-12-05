package com.stephensookra.everyheir.core

import org.junit.Assert.assertEquals
import org.junit.Test

class SearchTermsTest {
    @Test
    fun sharedTermsMatchEveryVector() {
        val cases = mapper.readTree(repo.resolve("vectors/search-terms.json")).fieldsOf("vectors")
        assertEquals(18, cases.size)
        for (case in cases) {
            val text = case.text("text")
            assertEquals(text, case.optionalText("sent"), terms(text))
        }
    }

    @Test
    fun countsCodePointsAndAcceptsEveryLetterAndNumberCategory() {
        assertEquals(null, terms("𐐀 a\u0301"))
        // Lowercased as Python's str.lower() does: Deseret 𐐀𐐁 to 𐐨𐐩, the Roman numeral Ⅳ to ⅳ.
        assertEquals("𐐨𐐩 ⅳ²", terms("𐐀𐐁_Ⅳ²"))
    }
}
