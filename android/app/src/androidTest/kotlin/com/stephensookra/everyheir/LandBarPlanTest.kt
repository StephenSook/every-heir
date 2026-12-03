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
