package com.stephensookra.everyheir

import android.graphics.Bitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * "Start your own family" on the emulator, driven as a person would: a first holder and one
 * child, the child link answered no and then yes, the shares, the worksheet's link sentence and
 * the deeds line, then back to the court family.
 */
@RunWith(AndroidJUnit4::class)
class OwnFamilyScreenTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val version by lazy { InstrumentationRegistry.getArguments().getString("relateLockVersion") }

    @Before
    fun waitForVerifiedLand() {
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("RELATE $version / VERIFIED ON THIS PHONE").fetchSemanticsNodes().isNotEmpty()
        }
    }

    @Test
    fun anEnteredFamilyGetsSharesAndTheWorksheetSaysWhatItAssumes() {
        val court = instrumentation.context.assets.open("export/reed-v-norman.json").bufferedReader()
            .use { JSONObject(it.readText()) }.getJSONObject("expected")
        val courtOwners = court.getJSONArray(court.keys().asSequence().max()).length()

        click("start-own-family")
        waitForTag("own-form")
        ui.onNode(hasText("Start your own family") and hasAnyAncestor(hasTestTag("own-form"))).assertExists()
        tag("own-privacy").assertTextEquals("Your facts stay on this phone unless you print, save or share the worksheet.")
        reveal(tag("work-out-shares")).assertIsNotEnabled()
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "2010-05-01")
        click("add-heir")
        type("heir-1-name", "a child")
        choose("heir-1-evidence", "alive")
        type("heir-1-day", "2015-01-01")
        click("add-link")
        choose("link-1-child", "heir-1")
        choose("link-1-parent", "first-holder")
        ui.onNodeWithText(
            "Is a child a birth child able to inherit from a first holder: not adopted out, not born outside" +
                " the marriage without proof, not the parent's killer?",
        ).assertExists()
        capture("own-form-filled")

        // No: shares stop before anything is entered. Choosing from a menu closed the keyboard,
        // so the form fills the sheet and the card lands under the fold unless the form brings it
        // into view.
        choose("link-1-eligible", "no")
        click("work-out-shares")
        waitForTag("stop-card")
        // The card shows under the fields: the form scrolls all of it into view.
        ui.waitUntil(timeoutMillis = 5_000) { wholeInForm("stop-card") }
        capture("own-form-stopped")
        val inCard = hasAnyAncestor(hasTestTag("stop-card"))
        ui.onNode(inCard and hasText("inheritance_unconfirmed"), useUnmergedTree = true).assertExists()
        ui.onNode(inCard and hasText("Shares stopped"), useUnmergedTree = true).assertExists()
        ui.onNode(inCard and hasText("Nothing was saved. The last good result stays."), useUnmergedTree = true)
            .assertDoesNotExist()

        // Yes: the shares are worked out and the entered family is shown.
        choose("link-1-eligible", "yes")
        click("work-out-shares")
        waitForTag("owner-heir-1")
        ui.waitUntil(timeoutMillis = 5_000) { ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty() }
        tag("headline").assertTextEquals("1 owner")
        tag("engine-cell").assertTextEquals("RELATE $version / RULES VERIFIED ON THIS PHONE")
        reveal(tag("deeds-line")).assertTextEquals("No sale or gift by an heir is recorded, and deeds are not read.")
        tag("add-relative").assertDoesNotExist()
        capture("own-land")

        click("open-worksheet")
        waitForTag("share-pdf")
        reveal(tag("link-assumption")).assertTextEquals(
            "a child is treated as a birth child able to inherit from a first holder: not adopted out, not born" +
                " outside the marriage without proof, not the parent's killer, as entered.",
        )
        reveal(tag("deeds-line")).assertExists()
        reveal(tag("legal-line")).assertExists()
        capture("own-worksheet")
        ui.onNodeWithText("Back").performClick()

        click("back-to-court")
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("RELATE $version / VERIFIED ON THIS PHONE").fetchSemanticsNodes().isNotEmpty()
        }
        tag("headline").assertTextEquals("$courtOwners owners")
        tag("deeds-line").assertDoesNotExist()
        tag("add-relative").assertExists()
    }

    /**
     * A death inside an era that needs a widow's election asks for it, in the web's words, and the
     * answer reaches the engine: Unknown stops with election_unknown, a child's part shares the land.
     */
    @Test
    fun theElectionQuestionShowsForADeathInItsEra() {
        click("start-own-family")
        waitForTag("own-form")
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "1950-05-01")
        for ((n, name) in listOf(1 to "a widow", 2 to "a child")) {
            click("add-heir")
            type("heir-$n-name", name)
            choose("heir-$n-evidence", "alive")
            type("heir-$n-day", "1955-01-01")
        }
        tag("own-election").assertDoesNotExist()
        click("add-marriage")
        choose("marriage-1-spouse", "heir-1")
        choose("marriage-1-sex", "F")
        tag("own-election").assertDoesNotExist()
        click("add-link")
        choose("link-1-child", "heir-2")
        choose("link-1-parent", "first-holder")
        choose("link-1-eligible", "yes")
        waitForTag("own-election")
        ui.onNode(hasText("WIDOW'S ELECTION") and hasAnyAncestor(hasTestTag("own-form"))).assertExists()
        capture("own-election")

        click("work-out-shares")
        waitForTag("stop-card")
        ui.onNode(hasAnyAncestor(hasTestTag("stop-card")) and hasText("election_unknown"), useUnmergedTree = true).assertExists()

        choose("own-election", "child_part")
        click("work-out-shares")
        waitForTag("owner-heir-1")
        tag("headline").assertTextEquals("2 owners")
        tag("owner-heir-2").assertExists()
    }

    /**
     * Whether all of the node is inside the form's scrolling viewport. The node's own position and
     * size, not its bounds: bounds are clipped to the parent, so a card half below the fold would
     * still measure as whole.
     */
    private fun wholeInForm(tag: String): Boolean {
        val form = this.tag("own-form").fetchSemanticsNode().boundsInWindow
        val node = ui.onAllNodesWithTag(tag).fetchSemanticsNodes().singleOrNull() ?: return false
        val top = node.positionInWindow.y
        return top >= form.top && top + node.size.height <= form.bottom
    }

    private fun tag(tag: String) = ui.onNodeWithTag(tag)
    private fun reveal(node: SemanticsNodeInteraction) = if (node.isDisplayed()) node else node.performScrollTo()
    private fun click(tag: String) = reveal(this.tag(tag)).assertIsEnabled().performClick()

    private fun type(tag: String, text: String) {
        reveal(this.tag(tag)).performTextInput(text)
    }

    /** Opens a menu and taps the choice with this value. */
    private fun choose(tag: String, value: String) {
        click(tag)
        waitForTag("$tag=$value")
        this.tag("$tag=$value").performClick()
        ui.waitUntil(timeoutMillis = 5_000) { ui.onAllNodesWithTag("$tag=$value").fetchSemanticsNodes().isEmpty() }
    }

    private fun waitForTag(tag: String) = ui.waitUntil(timeoutMillis = 30_000) {
        ui.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()
    }

    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("everyheirScreens") != "true") return
        ui.waitForIdle()
        // A closing sheet's window fades after its nodes are gone: let the fade finish.
        Thread.sleep(500)
        val bitmap = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
        try {
            val folder = instrumentation.targetContext.filesDir.resolve("screens").apply { mkdirs() }
            folder.resolve("$name.png").outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally {
            bitmap.recycle()
        }
    }
}
