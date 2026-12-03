package com.stephensookra.everyheir.core

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * A line of descent written out step by step, case for case with web/src/ui/path-text.test.ts:
 * the phones and the page show the same arithmetic for the same line.
 */
class PathArithmeticTest {
    private fun share(num: Long, den: Long) = Rational.of(num, den)

    @Test
    fun writesJCReedsSecondLineIn1920AsTheWebDoes() {
        val line = PathArithmetic(share(1, 1), listOf("J. J. Reed" to share(1, 2), "Rachel Norman Reed" to share(1, 4)))
        assertEquals(listOf("× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"), line.transfers())
        assertEquals("1/1 × 1/2 × 1/4 = 1/8", line.equation())
        assertEquals(share(1, 8), line.product)
    }

    @Test
    fun theRunningShareIsReducedBeforeTheNextStep() {
        val line = PathArithmetic(share(1, 3), listOf("A" to share(3, 4), "B" to share(1, 2)))
        assertEquals(listOf("× 3/4 of A's 1/3", "× 1/2 of B's 1/4"), line.transfers())
        assertEquals("1/3 × 3/4 × 1/2 = 1/8", line.equation())
    }

    @Test
    fun anOriginalHoldingIsItsOwnProduct() {
        val line = PathArithmetic(share(1, 2), emptyList())
        assertEquals(emptyList<String>(), line.transfers())
        assertEquals("1/2 = 1/2", line.equation())
    }

    @Test
    fun linesAddUpToTheOwnersShare() {
        assertEquals("1/2 + 1/8 = 5/8", PathArithmetic.sum(listOf(share(1, 2), share(1, 8)), share(5, 8)))
    }

    @Test
    fun spokenWordsReplaceTheSymbols() {
        val say: (Rational) -> String = { "${it.num} over ${it.den}" }
        val line = PathArithmetic(share(1, 1), listOf("J. J. Reed" to share(1, 2)))
        assertEquals(listOf("times 1 over 2 of J. J. Reed's 1 over 1"), line.transfers(say, times = "times"))
        assertEquals("1 over 1 times 1 over 2 equals 1 over 2", line.equation(say, times = "times", equals = "equals"))
        assertEquals(
            "1 over 2 plus 1 over 8 equals 5 over 8",
            PathArithmetic.sum(listOf(share(1, 2), share(1, 8)), share(5, 8), say, plus = "plus", equals = "equals"),
        )
    }
}
