package com.stephensookra.everyheir.core

import java.math.BigInteger
import org.junit.Assert.*
import org.junit.Test

/**
 * The land bar's layout and labels, case for case with web/src/ui/landbar.test.ts, so the
 * phones and the page draw the same segments and the same labels from the same rows.
 */
class LandLayoutTest {
    /** The web test's measure: 7.2 dp a character. */
    private val measure: (String) -> Double = { it.length * 7.2 }

    private fun holding(owner: String, num: Long, den: Long) =
        LandLayout.Row(owner, BigInteger.valueOf(num), BigInteger.valueOf(den))

    private fun kinds(bar: LandLayout.Bar) = bar.segments.map {
        when (it) {
            is LandLayout.Segment.Owner -> "owner ${it.weight}"
            is LandLayout.Segment.Tail -> "tail ${it.weight}"
            is LandLayout.Segment.Unrecorded -> "unrecorded ${it.weight}"
        }
    }

    @Test
    fun widthsAreExactProportions() {
        val rows = listOf(holding("first", 1, 3), holding("second", 1, 2), holding("third", 1, 6))
        val bar = LandLayout.layout(rows, 600.0)
        assertEquals(listOf(2L, 3L, 1L).map(BigInteger::valueOf), bar.segments.map { it.weight })
        assertEquals(bar.denominator, bar.segments.fold(BigInteger.ZERO) { sum, it -> sum + it.weight })
        bar.segments.forEachIndexed { index, segment ->
            assertEquals(bar.denominator * rows[index].num, segment.weight * rows[index].den)
        }
    }

    @Test
    fun tailFoldsUnder3Dp() {
        val rows = listOf(
            holding("large", 994, 1000), holding("at-cutoff", 3, 1000),
            holding("under-cutoff", 2, 1000), holding("smallest", 1, 1000),
        )
        val bar = LandLayout.layout(rows, 1000.0)
        assertEquals(listOf("owner 994", "owner 3", "tail 3"), kinds(bar))
        val tail = bar.segments.last() as LandLayout.Segment.Tail
        assertEquals(listOf("under-cutoff", "smallest"), tail.members.map { it.row.owner })
        assertTrue(LandLayout.layout(rows, 3000.0).segments.none { it is LandLayout.Segment.Tail })
    }

    @Test
    fun unrecordedLandAndA19DigitFractionKeepTheirWidths() {
        val den = BigInteger("9223372036854775807")
        val bar = LandLayout.layout(listOf(LandLayout.Row("tiny", BigInteger.ONE, den)), 1000.0)
        assertEquals(den, bar.denominator)
        assertEquals(listOf("tail 1", "unrecorded ${den - BigInteger.ONE}"), kinds(bar))
    }

    @Test
    fun landBarLabelsFoldEqualSmallShares() {
        val reed = mapper.readTree(repo.resolve("data/export/reed-v-norman.json"))
        val held = reed.required("expected").required("1920-12-31").elements().asSequence().toList()
        val rows = LandLayout.ordered(held.map {
            LandLayout.Row(it.text("owner"), BigInteger(it.text("num")), BigInteger(it.text("den")))
        })
        val names = reed.required("facts").fieldsOf("people").associate { it.text("id") to it.text("name") }
        for (width in listOf(1392.0, 342.0)) {
            val labels = LandLayout.labels(LandLayout.layout(rows, width), names, width, measure)
            assertEquals("$width", "J. C. Reed 5/8", labels.first { "jc-reed" in it.owners }.text)
            val forty = BigInteger.valueOf(40)
            val small = rows.filter { it.num == BigInteger.ONE && it.den == forty }.map { it.owner }
            val folded = labels.filter { label -> label.owners.any { it in small } }
            assertEquals("$width", listOf("5 × 1/40"), folded.map { it.text })
            assertEquals("$width", listOf(small), folded.map { it.owners })
            assertEquals(rows.map { it.owner }, labels.flatMap { it.owners })
            labels.forEachIndexed { index, label ->
                assertTrue(label.left >= (labels.getOrNull(index - 1)?.right ?: 0.0))
                assertTrue(label.right <= width)
                assertTrue(label.right - label.left >= measure(label.text))
            }
        }
    }

    @Test
    fun aNarrowRunIncludesEveryMemberOfTheTail() {
        val rows = listOf(
            holding("large", 994, 1000), holding("edge", 3, 1000),
            holding("tiny", 2, 1000), holding("smallest", 1, 1000),
        )
        val width = 1000.0
        val labels = LandLayout.labels(LandLayout.layout(rows, width), emptyMap(), width, measure)
        assertEquals(listOf("large 994/1000", "3 small shares"), labels.map { it.text })
        assertEquals(listOf("edge", "tiny", "smallest"), labels[1].owners)
        assertEquals(994.0, labels[1].start, 0.0)
        assertEquals(width, labels[1].end, 0.0)
        assertTrue(labels[1].left >= labels[0].right)
        assertTrue(labels[1].right <= width)
    }

    @Test
    fun patternsCycleOverOwnersAndTheTailSharesOne() {
        val rows = listOf(
            holding("a", 400, 1000), holding("b", 300, 1000), holding("c", 200, 1000),
            holding("d", 98, 1000), holding("e", 1, 1000),
        )
        val bar = LandLayout.layout(rows, 1000.0)
        val patterns = LandLayout.patterns(bar)
        assertEquals(listOf("0", "1", "2", "0", "tail"), listOf("a", "b", "c", "d", "e").map { patterns[it]?.key })
        assertEquals(LandLayout.Pattern.Unrecorded, LandLayout.pattern(bar.segments.last(), bar.segments.lastIndex))
    }

    @Test
    fun spansMeetEndToEndAndTheLastEndsAtTheWidth() {
        val rows = listOf(holding("a", 1, 3), holding("b", 1, 2), holding("c", 1, 1000))
        val bar = LandLayout.layout(rows, 390.0)
        val spans = LandLayout.spans(bar, 390.0)
        assertEquals(bar.segments.size, spans.size)
        assertEquals(0.0, spans.first().start, 0.0)
        assertEquals(390.0, spans.last().endInclusive, 0.0)
        spans.zipWithNext { left, right -> assertEquals(left.endInclusive, right.start, 0.0) }
        assertEquals(130.0, spans[0].endInclusive, 1e-6)
    }

    @Test
    fun orderedPutsTheLargestShareFirstAndKeepsTies() {
        val rows = listOf(holding("x", 1, 8), holding("y", 5, 8), holding("z", 1, 8))
        assertEquals(listOf("y", "x", "z"), LandLayout.ordered(rows).map { it.owner })
    }
}
