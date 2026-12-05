package com.stephensookra.everyheir

import android.graphics.Bitmap
import android.os.SystemClock
import android.view.inputmethod.EditorInfo
import androidx.activity.compose.setContent
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.platform.InterceptPlatformTextInput
import androidx.compose.ui.platform.PlatformTextInputInterceptor
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.engine.RefusalCopy
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.awaitCancellation
import org.json.JSONObject
import org.junit.Assert.assertEquals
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
    fun ownFamilyPrivacyNoticeStartsCollapsedAndExplainsRisk() {
        click("start-own-family")
        waitForTag("own-form")
        val title = tag("own-privacy-title").assertTextEquals("Your family stays on this device")
            .assert(SemanticsMatcher.keyIsDefined(SemanticsProperties.Heading))
        tag("own-privacy").assertTextEquals(
            "Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. " +
                "What you add stays only on this phone. It's cleared the next time the app starts after being closed.",
        )
        assertTrue(title.fetchSemanticsNode().boundsInRoot.top < tag("court-example").fetchSemanticsNode().boundsInRoot.top)

        val why = tag("own-privacy-why").assertTextEquals("Why this matters").assertHasClickAction()
        why.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Collapsed"))
        tag("own-privacy-details").assertDoesNotExist()
        click("own-privacy-why")
        why.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Expanded"))
        tag("own-privacy-details").assertTextEquals(
            "Some buyers look for heirs who don't know they own a share, buy it cheaply, and then ask a court to divide or sell the whole property. " +
                "A list of your family's owners can help them. Keep your worksheet private, and share it only with your lawyer.",
        )
        click("own-privacy-why")
        why.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Collapsed"))
        tag("own-privacy-details").assertDoesNotExist()
    }

    @OptIn(ExperimentalComposeUiApi::class)
    @Test
    fun nameAndPlaceFieldsAskTheKeyboardNotToLearn() {
        val flags = AtomicReference<Int?>()
        val capture = PlatformTextInputInterceptor { request, _ ->
            val info = EditorInfo()
            val connection = request.createInputConnection(info)
            flags.set(info.imeOptions)
            try {
                awaitCancellation()
            } finally {
                connection.closeConnection()
            }
        }
        ui.runOnUiThread {
            val model = ViewModelProvider(ui.activity)[FamilyViewModel::class.java]
            ui.activity.setContent { EveryHeirTheme { InterceptPlatformTextInput(capture) { EveryHeir(model) } } }
        }
        fun check(field: String, privateInput: Boolean) {
            flags.set(null)
            aim(tag(field)).performTouchInput { click() }
            tag(field).assertIsFocused()
            ui.waitUntil(timeoutMillis = 5_000) { flags.get() != null }
            val noLearning = (flags.get()!! and EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING) != 0
            assertEquals(field, privateInput, noLearning)
        }

        click("add-relative")
        check("field-name", true)
        click("close-sheet")
        click("start-own-family")
        waitForTag("own-form")
        check("own-holder", true)
        check("own-tract", true)
        check("own-share", false)
        click("add-heir")
        check("heir-1-name", true)
    }

    @Test
    fun anEnteredFamilyGetsSharesAndTheWorksheetSaysWhatItAssumes() {
        val court = instrumentation.context.assets.open("export/reed-v-norman.json").bufferedReader()
            .use { JSONObject(it.readText()) }.getJSONObject("expected")
        val courtOwners = court.getJSONArray(court.keys().asSequence().max()).length()

        click("start-own-family")
        waitForTag("own-form")
        ui.onNode(hasText("Start your own family") and hasAnyAncestor(hasTestTag("own-form"))).assertExists()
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

        click("work-out-shares")
        assertEligibilityStop("inheritance_unconfirmed")

        // No: shares stop before anything is entered. Choosing from a menu closed the keyboard,
        // so the form fills the sheet and the card lands under the fold unless the form brings it
        // into view.
        choose("link-1-eligible", "no")
        click("work-out-shares")
        assertEligibilityStop("child_not_eligible")
        // The card shows under the fields: the form scrolls all of it into view.
        ui.waitUntil(timeoutMillis = 5_000) { wholeInForm("stop-card") }
        capture("own-form-stopped")
        val inCard = hasAnyAncestor(hasTestTag("stop-card"))
        ui.onNode(inCard and hasText("Shares stopped"), useUnmergedTree = true).assertExists()
        ui.onNode(inCard and hasText("Nothing was saved. The last good result stays."), useUnmergedTree = true)
            .assertDoesNotExist()

        choose("link-1-eligible", "")
        click("work-out-shares")
        assertEligibilityStop("inheritance_unconfirmed")

        // Yes: the shares are worked out and the entered family is shown.
        choose("link-1-eligible", "yes")
        click("work-out-shares")
        waitForTag("owner-heir-1")
        ui.waitUntil(timeoutMillis = 5_000) { ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty() }
        tag("headline").assertTextEquals("1 owner")
        tag("engine-cell").assertTextEquals("RELATE $version / RULES VERIFIED ON THIS PHONE")
        reveal(tag("deeds-line")).assertTextEquals("No sale or gift by an heir is recorded, and deeds are not read.")
        tag("add-relative").assertDoesNotExist()
        // The views these open are elsewhere: each carries the arrow, which TalkBack does not read.
        assertTrue(hasArrow("start-own-family") && hasArrow("court-families"))
        tag("start-own-family").assertTextEquals("Start another family")
        tag("court-families").assertTextEquals("Court families")
        capture("own-land")

        click("open-worksheet")
        waitForTag("share-pdf")
        val privacy = tag("worksheet-privacy").assertTextEquals(
            "Private. This lists your family's owners. Share it only with your lawyer.",
        )
        assertTrue(privacy.fetchSemanticsNode().boundsInRoot.top < ui.onNodeWithText("the home place").fetchSemanticsNode().boundsInRoot.top)
        val assumption = "a child is treated as a birth child able to inherit from a first holder: not adopted out, not born" +
            " outside the marriage without proof, not the parent's killer, as entered."
        reveal(ui.onNode(hasTestTag("link-assumption") and hasText(assumption))).assertTextEquals(assumption)
        reveal(tag("deeds-line")).assertExists()
        reveal(tag("legal-line")).assertExists()
        capture("own-worksheet")
        ui.onNodeWithText("Back").performClick()

        click("court-families")
        ui.onNodeWithText("Reed v. Norman (Ga. 1924)").performScrollTo().performClick()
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

        // Any change to the form takes the card away, since it described the facts as they were
        // (the page clears it on a marriage change).
        choose("marriage-1-partner", "heir-2")
        tag("stop-card").assertDoesNotExist()
        tag("own-election").assertDoesNotExist()
        choose("marriage-1-partner", "first-holder")
        waitForTag("own-election")

        choose("own-election", "child_part")
        click("work-out-shares")
        waitForTag("owner-heir-1")
        tag("headline").assertTextEquals("2 owners")
        tag("owner-heir-2").assertExists()
    }

    /**
     * A marriage entered twice is an entry error, as on the page (cbe14c6, then 7ca398b's words): the
     * line shows beside the marriage rows, the widow's election is not asked, "Work out shares"
     * shows the same line and the form stays open, and fixing the rows clears both lines.
     */
    @Test
    fun aMarriageEnteredTwiceIsAnEntryError() {
        click("start-own-family")
        waitForTag("own-form")
        type("own-holder", "Parent")
        type("own-tract", "Home tract")
        type("own-share", "1/1")
        type("own-death", "1950-05-01")
        for ((n, name) in listOf(1 to "Child", 2 to "Wife")) {
            click("add-heir")
            type("heir-$n-name", name)
            choose("heir-$n-evidence", "alive")
            type("heir-$n-day", "2015-01-01")
        }
        click("add-marriage")
        choose("marriage-1-spouse", "heir-2")
        choose("marriage-1-sex", "M")
        click("add-link")
        choose("link-1-child", "heir-1")
        choose("link-1-parent", "first-holder")
        choose("link-1-eligible", "yes")
        click("add-marriage")
        choose("marriage-2-spouse", "heir-2")
        choose("marriage-2-sex", "F")

        val message = "Parent and Wife are in more than one marriage row. Enter each marriage once."
        reveal(tag("marriage-duplicate")).assertTextEquals(message)
        tag("own-election").assertDoesNotExist()
        click("work-out-shares")
        waitForTag("own-message")
        tag("own-message").assertTextEquals(message)
        tag("own-form").assertExists()
        capture("own-duplicate-marriage")

        choose("marriage-1-sex", "F")
        click("marriage-2-remove")
        tag("marriage-duplicate").assertDoesNotExist()
        tag("own-message").assertDoesNotExist()
        waitForTag("own-election")
    }

    /**
     * "Married to", as on the page since 9af67cf: a widow married to a child takes from that child's
     * death, not the first holder's, and the worksheet says when a child's death had no marriage
     * entered.
     */
    @Test
    fun aWidowMarriedToAChildTakesFromThatChildsDeath() {
        click("start-own-family")
        waitForTag("own-form")
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "2001-03-01")
        for ((n, row) in listOf(
            Triple("child b", "died", "2005-06-01"), Triple("widow of child b", "alive", "2012-01-01"),
            Triple("grandchild b1", "alive", "2012-01-01"), Triple("child c", "died", "2003-01-01"),
            Triple("grandchild c1", "alive", "2012-01-01"),
        ).withIndex()) {
            click("add-heir")
            type("heir-${n + 1}-name", row.first)
            choose("heir-${n + 1}-evidence", row.second)
            type("heir-${n + 1}-day", row.third)
        }
        click("add-marriage")
        choose("marriage-1-partner", "heir-1")
        choose("marriage-1-spouse", "heir-2")
        choose("marriage-1-sex", "F")
        for ((n, link) in listOf("heir-1" to "first-holder", "heir-3" to "heir-1", "heir-4" to "first-holder", "heir-5" to "heir-4")
            .withIndex()) {
            click("add-link")
            choose("link-${n + 1}-child", link.first)
            choose("link-${n + 1}-parent", link.second)
            choose("link-${n + 1}-eligible", "yes")
        }
        capture("own-married-to-child")

        click("work-out-shares")
        waitForTag("owner-heir-2")
        tag("headline").assertTextEquals("3 owners")

        click("open-worksheet")
        waitForTag("share-pdf")
        val line = "No surviving spouse was entered for child c. This assumes none survived."
        reveal(ui.onNode(hasTestTag("link-no-spouse") and hasText(line))).assertTextEquals(line)
        ui.onNode(hasTestTag("link-no-spouse") and hasText("No surviving spouse was entered for child b.", substring = true))
            .assertDoesNotExist()
        ui.onNodeWithText("Back").performClick()
    }

    /**
     * Whether all of the node is inside the form's scrolling viewport. The node's own position and
     * size, not its bounds: bounds are clipped to the parent, so a card half below the fold would
     * still measure as whole.
     */
    /**
     * "Try the 1899 court death" fills the form from the court family's export, as the page's
     * button does (web e2c3f68): it replaces what was entered, leaves the widow's election for the
     * person and focuses it, asks it again on a second load, and the shares match the export.
     */
    @Test
    fun theCourtExampleFillsTheFormFromTheExport() {
        val reed = instrumentation.context.assets.open("export/reed-v-norman.json").bufferedReader()
            .use { JSONObject(it.readText()) }
        val facts = reed.getJSONObject("facts")
        val people = facts.getJSONArray("people").let { a -> (0 until a.length()).map { a.getJSONObject(it) } }
            .associateBy { it.getString("id") }
        fun name(id: String) = people.getValue(id).getString("name")

        click("start-own-family")
        waitForTag("own-form")
        type("own-share", "1/3")
        click("court-example")
        tag("own-court-example-line").assertTextEquals("Filled from the 1899 court record. Answer the widow's election, then work out shares.")
        tag("own-holder").assert(hasText("J. J. Reed"))
        tag("own-tract").assert(hasText("the premises in dispute, Catoosa County"))
        tag("own-share").assert(hasText("1/1"))
        tag("own-death").assert(hasText("1898-01-01 to 1899-12-31"))
        reveal(tag("heir-1-name")).assert(hasText(name("rachel-norman-reed")))
        tag("heir-1-evidence").assertContentDescriptionEquals("Survival evidence, Died on")
        val widow = people.getValue("rachel-norman-reed")
        tag("heir-1-day").assert(hasText("between ${widow.getString("died_from")} and ${widow.getString("died_to")}"))
        reveal(tag("heir-2-name")).assert(hasText(name("jc-reed")))
        tag("heir-2-evidence").assertContentDescriptionEquals("Survival evidence, Known alive on")
        tag("heir-2-day").assert(hasText("1923-01-27"))
        tag("heir-3-name").assertDoesNotExist()
        reveal(tag("marriage-1-spouse")).assertContentDescriptionEquals("Surviving spouse, ${name("rachel-norman-reed")}")
        tag("marriage-1-sex").assertContentDescriptionEquals("Spouse's sex, Female")
        reveal(tag("link-1-child")).assertContentDescriptionEquals("Child, ${name("jc-reed")}")
        tag("link-1-parent").assertContentDescriptionEquals("Parent, ${name("jj-reed")}")
        reveal(tag("link-1-eligible")).assertContentDescriptionContains("killer?, Yes", substring = true)

        ui.waitUntil(timeoutMillis = 5_000) { focused("own-election") }
        tag("own-election").assertContentDescriptionEquals("Widow's election, Unknown")
        // The form's one primary action is green; going back is plain, with the arrow.
        assertEquals(Palette.green.toArgb(), fill("work-out-shares"))
        assertEquals(Palette.paper.toArgb(), fill("own-back-to-court"))
        assertTrue(hasArrow("own-back-to-court"))
        choose("own-election", "dower")
        click("court-example")
        ui.waitUntil(timeoutMillis = 5_000) { focused("own-election") }
        tag("own-election").assertContentDescriptionEquals("Widow's election, Unknown")
        choose("own-election", "child_part")
        click("work-out-shares")

        // The owners on the last day of J. J. Reed's death, as the export expects them.
        val asOf = people.getValue("jj-reed").getString("died_to")
        val expected = reed.getJSONObject("expected").getJSONArray(asOf).let { a -> (0 until a.length()).map { a.getJSONObject(it) } }
        // The court family behind the sheet has the same owner ids: wait for the own family's own
        // engine line and owner count before reading any row.
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("RELATE $version / RULES VERIFIED ON THIS PHONE").fetchSemanticsNodes().isNotEmpty() &&
                ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty()
        }
        tag("headline").assertTextEquals("${expected.size} owners")
        for (row in expected) {
            val share = Rational.fromWire(row.getString("num"), row.getString("den"))
            reveal(tag("owner-${row.getString("owner")}"))
                .assertContentDescriptionContains("${name(row.getString("owner"))}, ${share.spoken()}", substring = true)
        }
        tag("as-of").assertTextEquals("As of $asOf, after J. J. Reed died (1898 to 1899)")
        reveal(tag("owner-jc-reed")).assertContentDescriptionEquals("J. C. Reed, one half, Living on record")
        val stopped = "Rachel Norman Reed's death is not worked out: " +
            "No spouse or descendant of this person is entered here. Add them to work out this death."
        reveal(ui.onNodeWithText(stopped)).assertIsDisplayed()
        ui.onNodeWithText("No spouse or descendant survived", substring = true).assertDoesNotExist()
        capture("own-court-example")
        reveal(tag("next-death-year")).assertTextEquals("1920")
    }

    @Test
    fun aLaterRefusalKeepsTheShareOnTheLandAndWorksheet() {
        // Test fixture. The child and grandchild died on the same day.
        click("start-own-family")
        waitForTag("own-form")
        type("own-holder", "first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "2001-03-01")
        for ((index, label) in listOf("child", "grandchild").withIndex()) {
            val n = index + 1
            click("add-heir")
            type("heir-$n-name", label)
            choose("heir-$n-evidence", "died")
            type("heir-$n-day", "2005-06-01")
        }
        for ((index, parent) in listOf("first-holder", "heir-1").withIndex()) {
            val n = index + 1
            click("add-link")
            choose("link-$n-child", "heir-$n")
            choose("link-$n-parent", parent)
            choose("link-$n-eligible", "yes")
        }
        click("work-out-shares")
        waitForTag("owner-heir-1")
        ui.waitUntil(timeoutMillis = 5_000) { ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty() }

        val note = "child's death is not worked out: The record does not show whether someone outlived the person who died."
        tag("as-of").assertTextEquals("As of 2001-03-01, after first holder died (2001)")
        reveal(ui.onNodeWithText(note)).assertIsDisplayed()
        reveal(tag("next-death-year")).assertTextEquals("2005")
        tag("owner-heir-1").assertContentDescriptionEquals(
            "child, one, Living status unknown, Confirm whether the owner is living. If deceased, find the death and estate records.",
        )
        click("next-death")
        tag("as-of").assertTextEquals("As of 2005-06-01, after child died (2005)")
        val estate = "Confirm the estate record and heirs."
        reveal(tag("owner-heir-1")).assertContentDescriptionEquals("child, one, Estate unsettled, $estate")
        val ownerRow = hasAnyAncestor(hasTestTag("owner-heir-1"))
        reveal(ui.onNode(ownerRow and hasText("Estate unsettled"), useUnmergedTree = true)).assertIsDisplayed()
        tag("owner-heir-2").assertDoesNotExist()
        tag("next-death").assertIsNotEnabled()

        click("open-worksheet")
        waitForTag("share-pdf")
        reveal(ui.onNodeWithText("FACTS STILL MISSING")).assertIsDisplayed()
        reveal(ui.onNodeWithText(note)).assertIsDisplayed()
        reveal(ui.onNodeWithText(estate)).assertIsDisplayed()
        ui.onNodeWithText("Estate unsettled").assertDoesNotExist()
    }

    private fun wholeInForm(tag: String): Boolean {
        val form = this.tag("own-form").fetchSemanticsNode().boundsInWindow
        val node = ui.onAllNodesWithTag(tag).fetchSemanticsNodes().singleOrNull() ?: return false
        val top = node.positionInWindow.y
        return top >= form.top && top + node.size.height <= form.bottom
    }

    private fun tag(tag: String) = ui.onNodeWithTag(tag)

    /** A button's fill: a pixel inside its border and padding, away from its label. */
    private fun fill(tag: String): Int {
        val node = reveal(this.tag(tag))
        ui.waitForIdle()
        return node.captureToImage().toPixelMap()[8, 8].toArgb()
    }

    /** Whether the button tagged [tag] draws the arrow that marks a move to another view. */
    private fun hasArrow(tag: String) = ui.onAllNodesWithTag("action-arrow", useUnmergedTree = true).fetchSemanticsNodes()
        .any { arrow -> generateSequence(arrow.parent) { it.parent }.any { it.config.getOrElse(SemanticsProperties.TestTag) { "" } == tag } }
    private fun focused(tag: String) = tag(tag).fetchSemanticsNode().config.getOrElse(SemanticsProperties.Focused) { false }
    private fun reveal(node: SemanticsNodeInteraction) = if (node.isDisplayed()) node else node.performScrollTo()
    private fun click(tag: String) = aim(this.tag(tag)).assertIsEnabled().performClick()

    /**
     * Types into a field, then puts the keyboard down as a person taps Done. While the keyboard
     * moves, the form changes size under the next tap: a tap aimed at the old place can land
     * outside the sheet and close it (seen on the emulator, a button clipped to nothing by the
     * rising keyboard as it was tapped).
     */
    private fun type(tag: String, text: String) {
        reveal(this.tag(tag)).performTextInput(text)
        Espresso.closeSoftKeyboard()
        still(this.tag("own-form"))
    }

    /** Brings the node wholly into view and waits until it stops moving, so a tap lands on it. */
    private fun aim(node: SemanticsNodeInteraction): SemanticsNodeInteraction {
        val deadline = SystemClock.uptimeMillis() + 10_000
        while (true) {
            ui.waitForIdle()
            val n = node.fetchSemanticsNode()
            val seen = n.boundsInWindow
            if (n.size.height > 0 && seen.width >= n.size.width - 1 && seen.height >= n.size.height - 1) {
                still(node)
                if (node.fetchSemanticsNode().boundsInWindow == seen) return node
            } else {
                node.performScrollTo()
            }
            check(SystemClock.uptimeMillis() < deadline) { "never wholly in view and still: $seen of ${n.size}" }
        }
    }

    /** Waits until the node is drawn in the same place twice, 150 ms apart. */
    private fun still(node: SemanticsNodeInteraction) {
        val deadline = SystemClock.uptimeMillis() + 10_000
        var last: Rect? = null
        while (true) {
            ui.waitForIdle()
            val seen = node.fetchSemanticsNode().boundsInWindow
            if (seen == last) return
            check(SystemClock.uptimeMillis() < deadline) { "never still: $seen" }
            last = seen
            Thread.sleep(150)
        }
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

    private fun assertEligibilityStop(code: String) {
        val copy = RefusalCopy.load(instrumentation.targetContext.assets).getValue(code)
        val inCard = hasAnyAncestor(hasTestTag("stop-card"))
        val codeInCard = inCard and hasText(code)
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodes(codeInCard, useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
        }
        for (text in listOf(copy.reason, copy.fix)) {
            ui.onNode(inCard and hasText(text), useUnmergedTree = true).assertExists()
        }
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
