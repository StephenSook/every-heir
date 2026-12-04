package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.PathArithmetic
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.engine.FamilyStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Each line of descent written out step by step from the committed store, as the page writes it
 * (web/src/ui/path-text.test.ts reads J. C. Reed's second line in 1920 the same way).
 */
@RunWith(AndroidJUnit4::class)
class SharePathTextTest {
    private val target = InstrumentationRegistry.getInstrumentation().targetContext

    @Test
    fun worksheetPdfTextPrintsTheStepsSourceUrl() {
        FamilyStore(target.assets, target.cacheDir).use { store ->
            val snapshot = store.open()
            val land = snapshot.days.first()
            val step = land.holdings.first().paths.single().transfers.single()
            assertTrue(step.quote.url.startsWith("https://"))
            val text = worksheetText(snapshot, land)
            assertTrue(text.lines().contains("      Source: ${step.quote.cite}, ${step.quote.url}"))
        }
    }

    @Test
    fun jcReedsLineThroughRachelNormanReedReadsAsTheWebDoes() {
        FamilyStore(target.assets, target.cacheDir).use { store ->
            val snapshot = store.open()
            val land = snapshot.days.single { it.moment.name == "Rachel Norman Reed" }
            val reed = land.holdings.single { it.owner.id == "jc-reed" }
            val line = reed.paths.single { it.transfers.size == 2 }.arithmetic
            assertEquals(listOf("× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"), line.transfers())
            assertEquals("1/1 × 1/2 × 1/4 = 1/8", line.equation())

            val text = worksheetText(snapshot, land)
            assertTrue(text.contains("× 1/4 of Rachel Norman Reed's 1/2"))
            assertTrue(text.contains("1/1 × 1/2 × 1/4 = 1/8"))
            assertTrue(text.contains("1/2 + 1/8 = 5/8"))
        }
    }

    @Test
    fun everyLineEndsOnItsShareAndTheLinesAddUpToTheOwnersShare() {
        FamilyStore(target.assets, target.cacheDir).use { store ->
            val snapshot = store.open()
            var lines = 0
            for (land in snapshot.days) {
                val text = worksheetText(snapshot, land)
                for (holding in land.holdings) {
                    val products = holding.paths.map { path ->
                        assertEquals(path.share, path.arithmetic.product)
                        assertTrue(text.contains(path.arithmetic.equation()))
                        lines += 1
                        path.arithmetic.product
                    }
                    assertEquals(holding.share, products.fold(Rational.zero) { sum, share -> sum + share })
                    if (products.size > 1) assertTrue(text.contains(PathArithmetic.sum(products, holding.share)))
                }
            }
            assertTrue("no line was read", lines > 0)
        }
    }
}
