package com.stephensookra.everyheir

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.RefusalCopy
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class Android14ScreensTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    @Before
    fun waitForLand() = waitFor("headline")

    @Test
    fun courtListOrdersTheTitlesAndShowsSettledAndStoppedDeaths() {
        openCourts()
        val titles = listOf(
            "Bell v. Carter (Ga. 1912)",
            "Brittain Bros. Co. v. Davis (Ga. 1931)",
            "Frady v. Irvin (Ga. 1980)",
            "Gigger v. White (Ga. 2003)",
            "Hughes v. Heard (Ga. 1959)",
            "Jones v. Alexander (Ga. Ct. App. 1982)",
            "Payton v. Johnson (Ga. 1972)",
            "Reed v. Norman (Ga. 1924)",
            "Roach v. Roach (Ga. 2009)",
        )
        val entries = ui.onAllNodesWithTag("court-family").assertCountEquals(9)
        titles.forEachIndexed { index, title -> entries[index].assertTextEquals(title) }

        pickCourt(titles[0], "Shares are not worked out.")
        ui.onAllNodesWithTag("stop-card").assertCountEquals(1)
        assertStopReason("survivorship_unclear")

        openCourts()
        pickCourt(titles[5], "3 owners")
        ui.onAllNodesWithTag("stop-card").assertCountEquals(1)
        assertStopReason("spouse_not_covered")
        assertStopReason("election_unknown")

        openCourts()
        ui.onNodeWithText(titles[2]).performScrollTo().performClick()
        waitFor("headline")
        ui.onAllNodesWithTag("stop-card").assertCountEquals(0)
        // Edits are for Reed: Undo rebuilds from its shipped store.
        ui.onNodeWithTag("add-relative").assertIsNotEnabled()
        ui.onNodeWithTag("open-worksheet").performClick()
        waitFor("share-pdf")
        ui.onNodeWithText(titles[2]).assertExists()
    }

    @Test
    fun lawSearchShowsMatchesEmptyTermsAndNoMatches() {
        ui.onNodeWithText("Search the law").performScrollTo().performClick()
        val words = ui.onNodeWithTag("law-words")
        for ((text, status) in listOf(
            "widow" to "2 matches for widow.",
            "a" to "Type a word of two or more letters.",
            "telephone" to "No match for telephone.",
        )) {
            words.performTextReplacement(text)
            ui.onNodeWithText("Search", substring = false).performClick()
            ui.waitUntil(10_000) { ui.onAllNodesWithText(status).fetchSemanticsNodes().isNotEmpty() }
        }
    }

    @Test
    fun willNoticeGoesOnTheFormAndItsLandOnly() {
        val notice = "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who died without one. Ask a lawyer."
        ui.onNodeWithText(notice).assertDoesNotExist()
        ui.onNodeWithTag("start-own-family").performScrollTo().performClick()
        ui.onNodeWithText(notice).assertIsDisplayed()
        ui.onNodeWithTag("court-example").performScrollTo().performClick()
        waitFor("own-election")
        val election = ui.onNodeWithTag("own-election")
        election.performScrollTo().performClick()
        ui.onNodeWithTag("own-election=child_part").performClick()
        ui.onNodeWithTag("work-out-shares").performScrollTo().performClick()
        ui.waitUntil(30_000) { ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty() }
        // The land screen keeps its scroll from the tap on Start your own family, so scroll up to it.
        ui.onNodeWithText(notice).performScrollTo().assertIsDisplayed()
    }

    private fun assertStopReason(code: String) {
        val assets = InstrumentationRegistry.getInstrumentation().targetContext.assets
        val reason = checkNotNull(RefusalCopy.load(assets)[code]).reason
        val inCard = hasAnyAncestor(hasTestTag("stop-card"))
        ui.onNode(inCard and hasText(code), useUnmergedTree = true).assertExists()
        ui.onNode(inCard and hasText(reason), useUnmergedTree = true).assertExists()
    }

    private fun openCourts() {
        ui.onNodeWithText("Court families").performScrollTo().performClick()
        waitFor("court-family")
    }

    private fun pickCourt(title: String, headline: String) {
        ui.onNodeWithText(title).performScrollTo().performClick()
        waitFor("headline")
        ui.onNodeWithTag("headline").assertTextEquals(headline)
    }

    private fun waitFor(tag: String) {
        ui.waitUntil(30_000) { ui.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }
    }
}
