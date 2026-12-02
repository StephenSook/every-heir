package com.stephensookra.everyheir

import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.engine.BundledStore
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.RefusalCopy
import com.stephensookra.everyheir.engine.StoreQueries
import com.stephensookra.everyheir.engine.nested
import com.stephensookra.everyheir.engine.text
import java.io.File
import java.nio.file.Files
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FamilyScreensTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val target = instrumentation.targetContext
    private val court by lazy {
        instrumentation.context.assets.open("export/reed-v-norman.json").bufferedReader().use { JSONObject(it.readText()) }
    }
    private val owners by lazy {
        val table = court.getJSONObject("expected")
        val last = table.getJSONArray(table.keys().asSequence().max())
        (0 until last.length()).map { last.getJSONObject(it) }
    }
    private val people by lazy {
        val array = court.getJSONObject("facts").getJSONArray("people")
        (0 until array.length()).associate { index ->
            array.getJSONObject(index).let { it.getString("id") to it.getString("name") }
        }
    }

    @Before
    fun waitForVerifiedLand() {
        waitForTag("owner-count")
    }

    @Test
    fun launchShowsTheCourtHeadlineAndShares() {
        val smallest = owners.minOf { it.share() }
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size} owners")
        ui.onNodeWithText("REED V. NORMAN").assertIsDisplayed()
        ui.onNodeWithContentDescription("Smallest share ${smallest.spoken()}").assertIsDisplayed()
        val lock = InstrumentationRegistry.getArguments().getString("relateLockVersion")
        ui.onNodeWithText("RELATE $lock / VERIFIED ON THIS PHONE").assertIsDisplayed()
        capture("land")

        val expected = court.getJSONObject("expected")
        click("Previous death")
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size} owners")
        click("Previous death")
        val earlier = expected.getJSONArray(expected.keys().asSequence().min()).length()
        ui.onNodeWithTag("owner-count").assertTextEquals("$earlier owners")
        click("Next death")
        click("Today")
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size} owners")
        for (owner in owners) {
            val name = people.getValue(owner.getString("owner"))
            ui.onNodeWithContentDescription("$name, ${owner.share().spoken()}").performScrollTo().assertIsDisplayed()
        }
    }

    @Test
    fun presetChildChangesTheOwnerCountAndUndoRestoresIt() {
        addPreset()
        ui.onNodeWithTag("edit-owner-count").assertTextEquals("${owners.size + 1} owners today")
        val report = ui.onNodeWithTag("share-change").performScrollTo().fetchSemanticsNode()
        val headline = report.config[androidx.compose.ui.semantics.SemanticsProperties.Text].single().text
        assertTrue("Expected at least one share to shrink: $headline", headline.substringBefore(' ').toInt() > 0)
        capture("family-edit")
        click("Back to land")
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size + 1} owners")
        ui.onNodeWithText("REED V. NORMAN / WHAT IF").assertIsDisplayed()
        capture("land-after-edit")
        click("Add a relative")
        ui.onNodeWithTag("undo").performScrollTo().performClick()
        waitForText("${owners.size} owners today")
        click("Back to land")
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size} owners")
        ui.onNodeWithText("REED V. NORMAN").assertIsDisplayed()
    }

    @Test
    fun breakItShowsTheCatalogStopCardAndKeepsTheLastGoodResult() {
        addPreset()
        click("Back to land")
        val owner = ui.onNodeWithTag("owner-jc-reed")
        val before = owner.fetchSemanticsNode().config[androidx.compose.ui.semantics.SemanticsProperties.ContentDescription]
        click("Add a relative")
        click("Try a child as their own parent")
        waitForTag("stop-card")
        ui.onNodeWithTag("stop-card").performScrollTo().assertIsDisplayed()
        val copy = RefusalCopy.load(target.assets).getValue("cycle")
        ui.onNodeWithText(copy.reason).assertExists()
        ui.onNodeWithText(copy.fix).assertExists()
        ui.onNodeWithTag("edit-owner-count").assertTextEquals("${owners.size + 1} owners today")
        capture("stop-card")
        click("Back to land")
        ui.onNodeWithTag("owner-count").assertTextEquals("${owners.size + 1} owners")
        assertEquals(before, owner.fetchSemanticsNode().config[androidx.compose.ui.semantics.SemanticsProperties.ContentDescription])
    }

    @Test
    fun ownerPathsShowTheStatuteLineForEveryTransfer() {
        val owner = owners.first { it.getLong("paths") > 1 }
        val id = owner.getString("owner")
        ui.onNodeWithTag("owner-$id").performScrollTo().performClick()
        ui.onNodeWithText(people.getValue(id)).assertIsDisplayed()
        ui.onNodeWithContentDescription("Share ${owner.share().spoken()}").assertIsDisplayed()
        val expected = statuteLinesFor(id)
        assertTrue("Expected the multi-path owner to have several transfers", expected.size > owner.getLong("paths"))
        val shown = ui.onAllNodesWithTag("statute-line").fetchSemanticsNodes().map {
            it.config[androidx.compose.ui.semantics.SemanticsProperties.Text].single().text
        }
        assertEquals(expected.sorted(), shown.sorted())
        ui.onNodeWithText(legalFooter).assertExists()
        capture("share-path")
        click("All owners")
        ui.onNodeWithText("Worksheet").assertIsDisplayed()
        for (row in owners) ui.onNodeWithText(people.getValue(row.getString("owner"))).assertExists()
        capture("worksheet")

        FamilyStore(target.assets, target.cacheDir).use { store ->
            val snapshot = store.open()
            val file = File.createTempFile("worksheet-test-", ".pdf", target.cacheDir)
            try {
                writeWorksheetPdf(file, worksheetText(snapshot, snapshot.today))
                val descriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
                PdfRenderer(descriptor).use { pdf ->
                    assertTrue(pdf.pageCount > 1)
                    pdf.openPage(pdf.pageCount - 1).use { assertTrue(it.height > 0) }
                }
            } finally {
                file.delete()
            }
        }
    }

    @Test
    fun sharesHaveSpokenDescriptionsAndInteractiveTargetsAreAtLeast48Dp() {
        val primary = owners.maxBy { it.share() }
        val id = primary.getString("owner")
        ui.onNodeWithContentDescription("${people.getValue(id)}, ${primary.share().spoken()}").assertHasClickAction()
        ui.onNodeWithContentDescription("Land split into ${owners.size} shares. Fractions are listed below.")
            .assertIsDisplayed()
        assertTargets()
        click("Add a relative")
        assertTargets()
        for (field in listOf("child-name", "child-birth", "child-alive")) {
            ui.onNodeWithTag(field).performScrollTo().assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp)
        }
        click("Back to land")
        ui.onNodeWithTag("owner-$id").performScrollTo().performClick()
        assertTargets()
        click("All owners")
        assertTargets()
    }

    private fun assertTargets() {
        val targets = ui.onAllNodes(hasClickAction()).fetchSemanticsNodes()
        assertTrue(targets.isNotEmpty())
        for (target in ui.onAllNodes(hasClickAction()).let { elements -> targets.indices.map { elements[it] } }) {
            target.performScrollTo().assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp)
        }
    }

    private fun addPreset() {
        click("Add a relative")
        ui.onNodeWithTag("preset-child").performClick()
        ui.onNodeWithTag("add-child").performScrollTo().performClick()
        waitForTag("share-change")
    }

    private fun click(text: String) = ui.onNode(hasText(text) and hasClickAction()).performScrollTo().performClick()

    private fun waitForTag(tag: String) = ui.waitUntil(timeoutMillis = 15_000) {
        ui.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()
    }

    private fun waitForText(text: String) = ui.waitUntil(timeoutMillis = 15_000) {
        ui.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty()
    }

    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("everyheirScreens") != "true") return
        ui.waitForIdle()
        val bitmap = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
        val folder = target.filesDir.resolve("screens").apply { mkdirs() }
        folder.resolve("$name.png").outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        bitmap.recycle()
    }

    private fun statuteLinesFor(owner: String): List<String> {
        // Read the settled export to count the edges independently of the app's path projection.
        val deaths = court.getJSONArray("deaths")
        val from = (0 until deaths.length()).map { deaths.getJSONObject(it) }.filter { it.getBoolean("settled") }
        val dir = Files.createTempDirectory(target.cacheDir.toPath(), "statutes-").toFile()
        try {
            return BundledStore.openVerified(target.assets, dir.resolve("court.rl"), readOnly = true).use { db ->
                db.connect().use { conn ->
                    val queries = StoreQueries(target.assets)
                    fun linesTo(id: String): List<String> = from.flatMap { death ->
                        val person = death.getString("person")
                        val shares = death.getJSONArray("shares")
                        (0 until shares.length()).map { shares.getJSONObject(it) }
                            .filter { it.getString("heir") == id }
                            .flatMap { share ->
                                val eras = queries.run(conn, "death_context", mapOf("x" to person)).single().nested("eras")
                                val quote = eras.single { it.text("id") == death.getString("era") }.nested("quotes")
                                    .single { it.text("id") == share.getString("quote_id") }
                                linesTo(person) + quote.text("text")
                            }
                    }
                    linesTo(owner)
                }
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    private fun JSONObject.share() = Rational.fromWire(getString("num"), getString("den"))
}
