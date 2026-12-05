package com.stephensookra.everyheir

import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.click
import androidx.compose.ui.test.percentOffset
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.RefusalCopy
import java.io.ByteArrayOutputStream
import java.io.File
import org.json.JSONObject
import org.junit.Assert.assertArrayEquals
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
        instrumentation.context.assets.open("export/reed-v-norman.json").bufferedReader()
            .use { JSONObject(it.readText()) }
    }
    private val holdings by lazy { court.getJSONObject("expected") }
    private val lastDeath by lazy { holdings.keys().asSequence().max() }
    private val owners by lazy { ownersOn(lastDeath) }
    private val version by lazy { InstrumentationRegistry.getArguments().getString("relateLockVersion") }
    private val legalLine = "Georgia only. A worksheet to bring to a lawyer. Not legal advice."
    private val landLine = "Georgia only. Not legal advice."

    @Before
    fun waitForVerifiedLand() {
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("RELATE $version / VERIFIED ON THIS PHONE").fetchSemanticsNodes().isNotEmpty()
        }
    }

    @Test
    fun launchShowsTheCourtFamilysHeadline() {
        val smallest = owners.minOf { Rational.fromWire(it.getString("num"), it.getString("den")) }
        tag("engine-cell").assertTextEquals("RELATE $version / VERIFIED ON THIS PHONE")
        tag("headline").assertTextEquals("${owners.size} owners")
        tag("smallest-share").assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "$smallest"))
        tag("as-of").assertTextEquals("As of $lastDeath, after Rachel Norman Reed died (1920)")
        tag("next-death").assertIsNotEnabled()
        capture("land")

        val firstDeath = holdings.keys().asSequence().min()
        click("previous-death")
        tag("as-of").assertTextEquals("As of $firstDeath, after J. J. Reed died (1898 to 1899)")
        tag("headline").assertTextEquals("${ownersOn(firstDeath).size} owners")
        tag("previous-death").assertIsNotEnabled()
        click("next-death")
        tag("headline").assertTextEquals("${owners.size} owners")
        tag("limit-line").assertTextEquals("Owners under the facts entered here. A lawyer confirms who must sign.")
        reveal(tag("land-legal-line")).assertIsDisplayed().assertTextEquals(landLine)
    }

    @Test
    fun aboutShowsGeorgiaCourtAndPrivacyDetails() {
        assertTargets("open-about")
        tag("open-about").assertTextEquals("About")
        click("open-about")
        ui.onNodeWithText("About Every Heir").assertIsDisplayed()
        capture("about")

        tag("about-georgia").assertTextEquals(
            "Every Heir shows how Georgia law splits a family's land after each death. It covers Georgia law only.",
        )
        tag("about-court").assertTextEquals(
            "It opens on a real family from a 1924 Georgia court case. You can add a relative the record left out and see every share change.",
        )
        tag("about-cleared").assertTextEquals(
            "What you add stays only on this phone. It's cleared the next time the app starts after being closed.",
        )
        tag("about-no-data").assertTextEquals("The app collects no data. It has no account and sends nothing anywhere.")
        tag("about-legal").assertTextEquals("A worksheet to bring to a lawyer. Not legal advice.")
        tag("privacy-link").assertContentDescriptionEquals("Opens the privacy policy")
            .assert(SemanticsMatcher("privacy policy label and link destination") { node ->
                node.config[SemanticsProperties.Text].any { line ->
                    val destination = line.getLinkAnnotations(0, line.length).singleOrNull()?.item as? LinkAnnotation.Url
                    line.text == "Privacy policy" && destination?.url == "https://every-heir-privacy.vercel.app/privacy"
                }
            })
        tag("close-about").assertTextEquals("Close")
        click("close-about")
        ui.onNodeWithText("About Every Heir").assertDoesNotExist()
        tag("open-about").assertIsDisplayed()
    }

    @Test
    fun unsubmittedRelativeFieldsAreNotRestoredWhenTheActivityIsRecreated() {
        click("add-relative")
        fun valueOf(field: String) = tag(field).fetchSemanticsNode().config[SemanticsProperties.EditableText].text
        val defaultAlive = valueOf("field-alive")
        val draft = mapOf("field-name" to "Test draft name", "field-born" to "1910", "field-alive" to "1920-01-01")
        for ((field, value) in draft) {
            reveal(tag(field)).performTextReplacement(value)
            assertEquals(value, valueOf(field))
        }

        ui.activityRule.scenario.recreate()
        tag("close-sheet").assertExists()
        for ((field, value) in mapOf("field-name" to "", "field-born" to "", "field-alive" to defaultAlive)) {
            tag(field).assert(SemanticsMatcher.expectValue(SemanticsProperties.EditableText, AnnotatedString(value)))
        }
    }

    @Test
    fun presetChildNeedsAnAnswerBeforeItCanBeAdded() {
        val before = ownerRows()
        assertEquals(owners.size, before.size)
        openPreset()
        reveal(tag("eligibility-question")).assertIsDisplayed().assertTextEquals(
            OwnFamilyEntry.eligibilityQuestion("a child nobody listed", "Rachel Norman Reed"),
        )
        tag("eligible-yes").assertTextEquals("Yes").assertIsNotSelected()
        tag("eligible-no").assertTextEquals("No").assertIsNotSelected()
        tag("eligible-unknown").assertTextEquals("Unknown").assertIsNotSelected()

        for ((button, code) in listOf(
            null to "inheritance_unconfirmed", "eligible-no" to "child_not_eligible",
            "eligible-unknown" to "inheritance_unconfirmed",
        )) {
            button?.let { click(it) }
            submitRelative()
            assertStop(code)
            tag("change-list").assertDoesNotExist()
            tag("close-sheet").assertTextEquals("Cancel")
            tag("headline").assertTextEquals("${owners.size} owners")
            assertEquals(before, ownerRows())
        }

        click("eligible-yes")
        submitRelative()
        waitForTag("change-summary")
        tag("stop-card").assertDoesNotExist()
        tag("change-summary").assertTextEquals("8 owners got smaller. 1 new.")
        tag("change-list").assertExists()
    }

    @Test
    fun cancelSavesNothingAndTheButtonSaysCloseAfterAnAdd() {
        val before = ownerRows()
        openPreset()
        tag("close-sheet").assertTextEquals("Cancel")
        click("eligible-yes")
        click("close-sheet")
        tag("headline").assertTextEquals("${owners.size} owners")
        assertEquals(before, ownerRows())

        openPreset()
        click("eligible-yes")
        submitRelative()
        waitForTag("change-summary")
        tag("close-sheet").assertTextEquals("Close")
        click("undo-button")
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithTag("change-summary").fetchSemanticsNodes().isEmpty() }
        tag("close-sheet").assertTextEquals("Close")
    }

    @Test
    fun changingTheParentAndLoadingThePresetClearTheAnswer() {
        click("add-relative")
        click("eligible-yes")
        tag("eligible-yes").assertIsSelected()

        click("picker-parent")
        reveal(ui.onNode(hasText("J. J. Reed") and hasClickAction())).performClick()
        tag("eligibility-question").assertTextEquals(OwnFamilyEntry.eligibilityQuestion("this person", "J. J. Reed"))
        tag("eligible-yes").assertIsNotSelected()

        click("preset-child")
        click("eligible-unknown")
        tag("eligible-unknown").assertIsSelected()
        click("preset-child")
        tag("eligibility-question").assertTextEquals(
            OwnFamilyEntry.eligibilityQuestion("a child nobody listed", "Rachel Norman Reed"),
        )
        tag("eligible-unknown").assertIsNotSelected()
    }

    @Test
    fun presetChildChangesTheOwnerCountAndUndoRestoresIt() {
        openPreset()
        tag("field-name").assertTextContains("a child nobody listed")
        click("eligible-yes")
        capture("add-relative")
        submitRelative()
        waitForTag("change-summary")
        tag("change-summary").assertTextEquals("8 owners got smaller. 1 new.")
        tag("change-list").assertExists()
        val change = hasContentDescription("J. C. Reed, five eighths to three fifths")
        reveal(ui.onNode(change)).assertIsDisplayed()
        ui.onNode(hasAnyAncestor(change) and hasText("5/8"), useUnmergedTree = true).assertExists()
        ui.onNode(hasAnyAncestor(change) and hasText("3/5"), useUnmergedTree = true).assertExists()
        capture("change-list")
        tag("undo-button").assertIsEnabled()

        click("close-sheet")
        tag("headline").assertTextEquals("9 owners")
        tag("smallest-share").assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "1/50"))
        tag("owner-added-1").assertExists()
        capture("land-after-edit")

        openPreset()
        tag("field-name").performTextReplacement("a second unlisted child")
        click("eligible-yes")
        submitRelative()
        waitForTag("undo-button")
        tag("undo-button").performScrollTo().performClick()
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithTag("undo-button").fetchSemanticsNodes().isEmpty()
        }
        click("close-sheet")
        tag("headline").assertTextEquals("9 owners")
        tag("owner-added-1").assertExists()
        tag("owner-added-2").assertDoesNotExist()
    }

    @Test
    fun badValuesAndBirthUnclearKeepEveryOwnerRow() {
        val before = ownerRows()
        assertEquals(owners.size, before.size)
        openPreset()
        click("eligible-yes")
        val born = tag("field-born")
        val alive = tag("field-alive")

        born.performTextReplacement("192")
        born.assertTextContains("192")
        submitRelative()
        assertStop("bad_value", "born must be a year, such as 1905")

        born.performTextReplacement("")
        alive.performTextReplacement("1923-02-30")
        alive.assertTextContains("1923-02-30")
        submitRelative()
        assertStop("bad_value", "alive on must be a date, such as 1923-01-27")

        tag("preset-child").let(::reveal).performClick()
        click("eligible-yes")
        born.performTextInput("1920")
        born.assertTextContains("1920")
        submitRelative()
        assertStop("birth_unclear", "a child nobody listed's birth date range overlaps Rachel Norman Reed's death")
        capture("stop-card")
        click("close-sheet")

        tag("headline").assertTextEquals("${owners.size} owners")
        assertEquals(before, ownerRows())
    }

    @Test
    fun worksheetShowsReadingTextCitationAndVerbatim() {
        openWorksheet()
        assertReedDeathOn("sheet-owner-jc-reed")
        assertQuoteOn("sheet-owner-jc-reed")
        capture("worksheet-quotes")
    }

    @Test
    fun ownerOpensSharePathsWithTheSameQuote() {
        click("owner-jc-reed")
        assertReedDeathOn("share-paths")
        assertQuoteOn("share-paths")
    }

    /** A tap on an owner's segment of the land bar opens that owner's paths, as the web's clickable bar (web #82). */
    @Test
    fun barSegmentOpensThatOwnersSharePaths() {
        // J. C. Reed's 5/8 is the bar's first segment: a tap a fifth of the way in lands on it.
        reveal(ui.onNodeWithTag("land-bar")).performTouchInput { click(percentOffset(0.2f, 0.5f)) }
        val paths = hasAnyAncestor(hasTestTag("share-paths"))
        ui.waitUntil(timeoutMillis = 5_000) { ui.onAllNodes(paths and hasTestTag("path-sum")).fetchSemanticsNodes().isNotEmpty() }
        ui.onNode(paths and hasTestTag("path-sum")).assertContentDescriptionEquals("one half plus one eighth equals five eighths")
    }

    @Test
    fun sharePathsShowTheArithmeticWithTheTotalFirst() {
        click("owner-jc-reed")
        val paths = hasAnyAncestor(hasTestTag("share-paths"))
        val sum = ui.onNode(paths and hasTestTag("path-sum"))
        sum.assertContentDescriptionEquals("one half plus one eighth equals five eighths")
        ui.onAllNodes(paths and hasTestTag("path-step-arithmetic"))
            .assertAny(hasContentDescription("times one fourth of Rachel Norman Reed's one half"))
        val equations = ui.onAllNodes(paths and hasTestTag("path-equation"))
        equations.assertAny(hasContentDescription("one times one half times one fourth equals one eighth"))
        // positionInRoot is the layout position; bounds are clipped to the screen below the fold.
        val top = sum.fetchSemanticsNode().positionInRoot.y
        val below = equations.fetchSemanticsNodes().map { it.positionInRoot.y }
        assertTrue("total at $top, lines at $below", below.isNotEmpty() && below.all { top < it })
    }

    private fun assertReedDeathOn(container: String) {
        val inContainer = hasAnyAncestor(hasTestTag(container))
        val line = ui.onAllNodes(inContainer and hasText(reedDeathLine()), useUnmergedTree = true).onFirst()
        reveal(line).assertIsDisplayed()
    }

    private fun reedDeathLine(): String {
        val era = court.getJSONArray("deaths").getJSONObject(0).getString("era")
        val rules = instrumentation.context.assets.open("rules-export/rules-only.json").bufferedReader()
            .use { JSONObject(it.readText()) }
        val nodes = rules.getJSONObject("store").getJSONArray("nodes")
        val rule = List(nodes.length(), nodes::getJSONObject).single {
            it.getJSONArray("labels").optString(0) == "Rule" && it.getJSONObject("properties").getString("id") == era
        }
        val title = rule.getJSONObject("properties").getString("title")
        return "J. J. Reed died between January 1, 1898 and December 31, 1899. $title."
    }

    private fun assertQuoteOn(container: String) {
        val quote = childrenQuote()
        val reading = quote.getString("reading_text")
        val verbatim = quote.getString("text")
        val cite = quote.getString("cite")
        val url = quote.getString("url")
        check(reading != verbatim)
        val excerptText = hasText("\"$reading\"")
        val inside = hasAnyAncestor(hasTestTag(container)) and
            hasAnyAncestor(hasTestTag("quote-excerpt") and hasAnyDescendant(excerptText))
        val excerpt = ui.onAllNodes(inside and excerptText, useUnmergedTree = true).onFirst()
        reveal(excerpt).assertIsDisplayed()
        val citation = SemanticsMatcher("citation label and link destination") { node ->
            node.config.getOrElse(SemanticsProperties.Text) { emptyList() }.any { line ->
                val destination = line.getLinkAnnotations(0, line.length).singleOrNull()?.item as? LinkAnnotation.Url
                line.text == cite && destination?.url == url
            }
        }
        ui.onAllNodes(inside and citation, useUnmergedTree = true).onFirst().assertExists()
        ui.onAllNodesWithText(url, substring = true, useUnmergedTree = true).assertCountEquals(0)
        ui.onAllNodesWithText(verbatim, substring = true, useUnmergedTree = true).assertCountEquals(0)
        val button = ui.onAllNodes(inside and hasText("Text as scanned") and hasClickAction()).onFirst()
        reveal(button).performClick()
        ui.waitUntil(timeoutMillis = 5_000) { ui.onNodeWithText("Close").isDisplayed() }
        ui.onNodeWithText(verbatim, useUnmergedTree = true).assertIsDisplayed()
        ui.onNodeWithText("Close").performClick()
        ui.onNodeWithText(verbatim).assertDoesNotExist()
    }

    private fun childrenQuote(): JSONObject {
        val death = court.getJSONArray("deaths").getJSONObject(0)
        val shares = death.getJSONArray("shares")
        val share = List(shares.length(), shares::getJSONObject).single { it.getString("heir") == "jc-reed" }
        val quotes = court.getJSONArray("quotes")
        return List(quotes.length(), quotes::getJSONObject).single {
            it.getString("era") == death.getString("era") && it.getString("id") == share.getString("quote_id")
        }
    }

    @Test
    fun worksheetHoldsTheLegalLineAndEveryHoldingsPath() {
        openWorksheet()
        tag("worksheet-privacy").assertDoesNotExist()
        waitForTag("legal-line")
        tag("legal-line").assertTextEquals(legalLine)
        tag("store-hash").assertExists()
        tag("share-pdf").assertHasClickAction().assertTextContains("Share")
        tag("print-pdf").assertHasClickAction().assertTextContains("Print")
        capture("worksheet")

        for (owner in owners) {
            val ownerTag = "sheet-owner-${owner.getString("owner")}"
            tag(ownerTag).assertExists()
            val count = owner.getInt("paths")
            if (count > 1) {
                for (line in 1..count) {
                    ui.onNode(hasAnyAncestor(hasTestTag(ownerTag)) and hasText("Line $line of $count"), true)
                        .assertExists()
                }
            }
        }
        reveal(tag("legal-line")).assertIsDisplayed()
        capture("worksheet-footer")

        FamilyStore(target.assets, target.cacheDir).use { store ->
            val snapshot = store.open()
            val land = snapshot.days.last()
            for (day in snapshot.days) {
                val paths = ownersOn(day.day.toString()).associate { it.getString("owner") to it.getLong("paths") }
                assertEquals(paths, day.holdings.associate { it.owner.id to it.paths.size.toLong() })
            }
            val file = File.createTempFile("worksheet-test-", ".pdf", target.cacheDir)
            try {
                val text = worksheetText(snapshot, land)
                assertEquals(legalLine, text.lineSequence().last())
                val deathLine = reedDeathLine()
                val lines = text.lineSequence().map { it.trim() }.toList()
                assertTrue(lines.zipWithNext().any { (arithmetic, death) ->
                    arithmetic == "× 1/2 of J. J. Reed's 1/1" && death == deathLine
                })
                val quote = childrenQuote()
                assertTrue(text.contains(quote.getString("reading_text")))
                assertTrue("Source: ${quote.getString("cite")}, ${quote.getString("url")}" in lines)
                val worksheet = WorksheetPdf(target, text)
                file.outputStream().use { worksheet.writeTo(it) }
                val allPages = (0 until worksheet.pageCount).toList()
                val printCopy = ByteArrayOutputStream().apply { worksheet.writeTo(this, allPages) }
                assertArrayEquals(file.readBytes(), printCopy.toByteArray())
                PdfRenderer(ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)).use { pdf ->
                    assertTrue(worksheet.pageCount > 1)
                    assertEquals(worksheet.pageCount, pdf.pageCount)
                    pdf.openPage(pdf.pageCount - 1).use {
                        assertEquals(612, it.width)
                        assertEquals(792, it.height)
                    }
                }
                file.outputStream().use { worksheet.writeTo(it, listOf(worksheet.pageCount - 1)) }
                PdfRenderer(ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)).use { pdf ->
                    assertEquals(1, pdf.pageCount)
                    pdf.openPage(0).use { assertEquals(612, it.width) }
                }
            } finally {
                file.delete()
            }
        }
    }

    @Test
    fun fractionsAreSpokenAndInteractiveTargetsAreAtLeast48Dp() {
        // The row reads its share in words and then its living status, as the web's list does.
        tag("owner-jc-reed").assertContentDescriptionEquals("J. C. Reed, five eighths, Living on record")
        tag("land-bar").assertContentDescriptionContains("Land bar, ${owners.size} owners")
        assertTargets("previous-death", "next-death", "add-relative", "open-worksheet")
        click("add-relative")
        assertTargets("close-sheet", "preset-child", "field-name", "picker-parent", "field-born", "field-alive", "add-button")
        click("close-sheet")
        openWorksheet()
        assertTargets("share-pdf", "print-pdf")
    }

    /**
     * One primary action per screen, as web f5339e8 has it: "Next death" is the land screen's one
     * filled green button, the rest are plain paper, lime fills no button and "↗" is gone. "→"
     * marks the buttons that open another view, and TalkBack does not read it. The add-relative
     * sheet's Add button is that sheet's green primary.
     */
    @Test
    fun theLandScreenHasOneGreenPrimaryAndPlainSecondaries() {
        val actions = listOf("previous-death", "next-death", "start-own-family", "add-relative", "open-worksheet")
        // The court family opens on its last death, where Next death is off; then step back one,
        // where Next death is on. A button that is off is soft, never green or lime.
        fun check(on: String, off: String) {
            ui.waitUntil(timeoutMillis = 10_000) { !disabled(on) && disabled(off) }
            val fills = actions.associateWith { fill(it) }
            val green = fills.filterValues { it == Palette.green.toArgb() }.keys.toList()
            assertEquals("fills: $fills", if (on == "next-death") listOf("next-death") else emptyList<String>(), green)
            for (action in actions - "next-death" - off) assertEquals(action, Palette.paper.toArgb(), fills.getValue(action))
            assertTrue("lime fills a button: $fills", Palette.lime.toArgb() !in fills.values)
            assertTrue("$off is off but green: $fills", fills.getValue(off) != Palette.green.toArgb())
        }
        check(on = "previous-death", off = "next-death")
        click("previous-death")
        check(on = "next-death", off = "previous-death")
        ui.onAllNodesWithText("↗", substring = true, useUnmergedTree = true).assertCountEquals(0)

        // The arrow is drawn on exactly the buttons that open another view, and is not read.
        val arrows = ui.onAllNodesWithTag("action-arrow", useUnmergedTree = true).fetchSemanticsNodes()
        val withArrow = actions.filter { action ->
            arrows.any { arrow -> generateSequence(arrow.parent) { it.parent }.any { it.config.getOrElse(SemanticsProperties.TestTag) { "" } == action } }
        }
        assertEquals(listOf("start-own-family", "open-worksheet"), withArrow)
        tag("open-worksheet").assertTextEquals("Worksheet")
        tag("start-own-family").assertTextEquals("Start your own family")
        ui.onAllNodesWithText("→", substring = true).assertCountEquals(0)

        openPreset()
        assertEquals(Palette.green.toArgb(), fill("add-button"))
    }

    private fun disabled(tag: String) = tag(tag).fetchSemanticsNode().config.contains(SemanticsProperties.Disabled)

    /** A button's fill: a pixel inside its border and padding, away from its label. */
    private fun fill(tag: String): Int {
        val node = reveal(this.tag(tag))
        ui.waitForIdle()
        return node.captureToImage().toPixelMap()[8, 8].toArgb()
    }

    private fun openWorksheet() {
        click("open-worksheet")
        waitForTag("share-pdf")
    }

    private fun assertTargets(vararg tags: String) {
        for (tag in tags) reveal(this.tag(tag)).assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp)
    }

    private fun assertStop(code: String, detail: String? = null) {
        val copy = RefusalCopy.load(target.assets).getValue(code)
        val inCard = hasAnyAncestor(hasTestTag("stop-card"))
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodes(inCard and hasText(code), useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
        }
        for (text in listOfNotNull(code, copy.reason, copy.fix, detail, "Nothing was saved. The last good result stays.")) {
            ui.onNode(inCard and hasText(text, substring = text == detail), useUnmergedTree = true).assertExists()
        }
        tag("undo-button").assertDoesNotExist()
        reveal(tag("stop-card"))
    }

    private fun ownerRows(): Map<String, List<String>> {
        val isOwner = SemanticsMatcher("owner row") {
            val tag = it.config.getOrElse(SemanticsProperties.TestTag) { "" }
            tag.startsWith("owner-") && tag != "owner-list"
        }
        return ui.onAllNodes(isOwner).fetchSemanticsNodes().associate {
            it.config[SemanticsProperties.TestTag] to it.config[SemanticsProperties.ContentDescription]
        }
    }

    private fun ownersOn(day: String): List<JSONObject> = holdings.getJSONArray(day).let { array ->
        (0 until array.length()).map(array::getJSONObject)
    }

    private fun openPreset() {
        click("add-relative")
        click("preset-child")
    }

    // Dispatch the button's action while the keyboard can still be resizing the sheet.
    private fun submitRelative() {
        tag("add-button").performScrollTo().assertIsEnabled().performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun tag(tag: String) = ui.onNodeWithTag(tag)
    private fun reveal(node: SemanticsNodeInteraction) = if (node.isDisplayed()) node else node.performScrollTo()
    private fun click(tag: String) = reveal(this.tag(tag)).performClick()

    private fun waitForTag(tag: String) = ui.waitUntil(timeoutMillis = 30_000) {
        ui.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()
    }

    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("everyheirScreens") != "true") return
        ui.waitForIdle()
        val bitmap = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
        try {
            val folder = target.filesDir.resolve("screens").apply { mkdirs() }
            folder.resolve("$name.png").outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally {
            bitmap.recycle()
        }
    }
}
