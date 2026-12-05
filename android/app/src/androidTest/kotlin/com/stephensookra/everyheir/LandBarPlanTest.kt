package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.core.LandLayout
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.engine.Holding
import com.stephensookra.everyheir.engine.StoreRunner
import java.math.BigInteger
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The land bar's plan in the app: the owners the `holdings` statement returns, at a phone's
 * width, with the web test's measure (7.2 dp a character).
 */
@RunWith(AndroidJUnit4::class)
class LandBarPlanTest {
    private val measure: (String) -> Double = { it.length * 7.2 }

    private fun holding(id: String, name: String, num: Long, den: Long) =
        Holding(StoreRunner.Owner(id, name, "$num", "$den", 1, false), Rational.of(num, den), emptyList())

    /** Reed v. Norman on 1920-12-31, in the statement's order (by owner id). */
    private val reed = listOf(
        holding("dj-norman", "a son of Rachel Norman Reed by her first marriage", 1, 8),
        holding("grandchild-1", "Pranthia Robinson", 1, 40),
        holding("grandchild-2", "Fannie Middleton", 1, 40),
        holding("grandchild-3", "Ruth Davis", 1, 40),
        holding("grandchild-4", "Roland Reed", 1, 40),
        holding("grandchild-5", "Norman Reed", 1, 40),
        holding("jb-norman", "J. B. Norman", 1, 8),
        holding("jc-reed", "J. C. Reed", 5, 8),
    )

    @Test
    fun thePhoneRailNamesTheLargestShareAndFoldsTheEqualSmallOnes() {
        val width = 371.0
        val plan = LandBarPlan.of(reed, width, measure)
        assertEquals(listOf("J. C. Reed 5/8", "1/8", "1/8", "5 × 1/40"), plan.labels.map { it.text })
        assertEquals("jc-reed", plan.labels.flatMap { it.owners }.first())
        plan.labels.zipWithNext { left, right -> assertTrue(left.right <= right.left) }
        assertTrue(plan.labels.last().right <= width)
        assertEquals(reed.map { it.owner.id }.toSet(), plan.patterns.keys)
        assertEquals(LandLayout.Pattern.Diagonal, plan.patterns["jc-reed"])
        assertEquals(LandLayout.Pattern.Dots, plan.patterns["dj-norman"])
        assertEquals(LandLayout.Pattern.Stripes, plan.patterns["jb-norman"])
    }

    /**
     * A tap at the middle of each segment opens that segment's owner; the folded block of small
     * shares and a tap off the bar open none (web #82's clickable bar).
     */
    @Test
    fun aTapOpensTheOwnerUnderItAndTheFoldedBlockOpensNone() {
        val width = 371.0
        val plan = LandBarPlan.of(reed, width, measure)
        val bar = requireNotNull(plan.bar)
        val opened = mutableListOf<String>()
        for ((segment, span) in bar.segments.zip(LandLayout.spans(bar, width))) {
            val found = plan.owner((span.start + span.endInclusive) / 2, width)
            if (segment is LandLayout.Segment.Owner) {
                assertEquals(segment.slice.row.owner, found)
                opened += requireNotNull(found)
            } else {
                assertNull(found)
            }
        }
        // Each 1/40 is about 9 dp wide at this width, so every owner draws alone.
        assertEquals(reed.map { it.owner.id }.toSet(), opened.toSet())
        assertEquals("jc-reed", opened.first())
        assertNull(plan.owner(-1.0, width))
        assertNull(plan.owner(width + 1, width))

        // Owners under 3 dp fold into one block, which opens none.
        val tiny = listOf(holding("a", "A", 998, 1000), holding("b", "B", 1, 1000), holding("c", "C", 1, 1000))
        val small = LandBarPlan.of(tiny, width, measure)
        val smallBar = requireNotNull(small.bar)
        val spans = LandLayout.spans(smallBar, width)
        val tail = smallBar.segments.zip(spans).single { it.first is LandLayout.Segment.Tail }.second
        assertNull(small.owner((tail.start + tail.endInclusive) / 2, width))
        assertEquals("a", small.owner(spans[0].start + 1, width))
    }

    @Test
    fun holdingsOverTheWholeTractDrawNoBar() {
        val over = reed + Holding(
            StoreRunner.Owner("extra", "Extra", "1", "2", 1, false), Rational.of(BigInteger.ONE, BigInteger.TWO),
            emptyList(),
        )
        val plan = LandBarPlan.of(over, 371.0, measure)
        assertNull(plan.bar)
        assertTrue(plan.labels.isEmpty())
        assertTrue(plan.patterns.isEmpty())
    }
}
