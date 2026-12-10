package com.stephensookra.everyheir

import androidx.activity.compose.setContent
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.saveable.LocalSaveableStateRegistry
import androidx.compose.runtime.saveable.SaveableStateRegistry
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextReplacement
import androidx.lifecycle.ViewModelProvider
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.StateFamily
import com.stephensookra.everyheir.core.StateTract
import com.stephensookra.everyheir.core.States
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.StateLand
import java.util.concurrent.atomic.AtomicReference
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The state land page on the phone: the bundled rule files run every shared state vector on the
 * device's runtime, and the worked example's screen shows the shares and statute lines the web shows.
 */
@RunWith(AndroidJUnit4::class)
class StateLandTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val target = instrumentation.targetContext
    private val version by lazy { InstrumentationRegistry.getArguments().getString("relateLockVersion") }

    @Before
    fun waitForVerifiedLand() {
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("RELATE $version / VERIFIED ON THIS PHONE").fetchSemanticsNodes().isNotEmpty()
        }
    }

    @Test
    fun theBundledRulesMatchEveryStateVectorOnThePhone() {
        // A missing file throws here: the test fails, it does not skip.
        val text = instrumentation.context.assets.open("vectors/states.json").bufferedReader().use { it.readText() }
        val examples = JSONObject(text).getJSONArray("examples")
        assertTrue(examples.length() >= 90)
        val core = com.stephensookra.everyheir.core.Json.parse(text) as Map<*, *>
        val families = (core["examples"] as List<*>).associate { e ->
            val map = e as Map<*, *>
            map["id"] as String to StateFamily.fromVector(map["family"])
        }
        val failures = mutableListOf<String>()
        for (index in 0 until examples.length()) {
            val example = examples.getJSONObject(index)
            val id = example.getString("id")
            val expected = example.getJSONObject("expected")
            val read = StateLand.read(target.assets, families.getValue(id), example.getString("as_of"))
            val tracts = (read as? StateLand.Read.Shares)?.worksheet?.tracts
            if (tracts == null) {
                failures += "$id: refused as a whole"
                continue
            }
            for (tract in tracts) {
                val want = expected.getJSONObject(tract.id)
                val got = when (tract) {
                    is StateTract.Stopped -> "refusal=${tract.stop.codes.joinToString()}"
                    is StateTract.Shares -> tract.owners.sortedBy { it.owner }.joinToString { "${it.owner}=${it.share}" }
                }
                val wanted = if (want.has("refusal")) {
                    "refusal=${want.getString("refusal")}"
                } else {
                    val owners = want.getJSONObject("owners")
                    owners.keys().asSequence().sorted().joinToString { "$it=${owners.getString(it)}" }
                }
                if (got != wanted) failures += "$id ${tract.id}: want $wanted, got $got"
            }
            if (tracts.size != expected.length()) failures += "$id: ${tracts.size} tracts, want ${expected.length()}"
        }
        assertTrue(failures.joinToString("\n"), failures.isEmpty())
    }

    @Test
    fun theWorkedExampleShowsEachShareWithItsStatuteLine() {
        open("land-in-states")
        waitForTag("state-list")
        for (name in States.names.values) {
            assertTrue(name, ui.onAllNodesWithText(name).fetchSemanticsNodes().isNotEmpty())
        }
        open("state-worked")
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithTag("state-as-of").fetchSemanticsNodes().isNotEmpty() }
        tag("state-as-of").assertTextEquals("Shares on 2024-12-31")
        reveal(tag("state-share-ga-tract-spouse")).assertTextEquals("1/2")
        reveal(tag("state-share-ga-tract-child")).assertTextEquals("1/2")
        reveal(tag("state-share-fl-tract-spouse")).assertTextEquals("1/1")
        assertTrue(ui.onAllNodesWithText("Fla. Stat. § 732.102(2)").fetchSemanticsNodes().isNotEmpty())
        assertTrue(ui.onAllNodesWithText("O.C.G.A.", substring = true).fetchSemanticsNodes().isNotEmpty())

        // Before the death, each tract is still the owner's original holding.
        reveal(tag("state-date")).performTextReplacement("2024-01-01")
        open("state-check-date")
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithText("Shares on 2024-01-01").fetchSemanticsNodes().isNotEmpty()
        }
        reveal(tag("state-share-ga-tract-owner")).assertTextEquals("1/1")
        reveal(tag("state-share-fl-tract-owner")).assertTextEquals("1/1")
        assertEquals(2, ui.onAllNodesWithText("Original holding.").fetchSemanticsNodes().size)
    }

    // A refused date shows no shares, and a rotation keeps the checked date and its shares together.
    @Test
    fun aRefusedDateShowsNoSharesAndARotationKeepsTheDateWithItsShares() {
        open("land-in-states")
        open("state-worked")
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithTag("state-as-of").fetchSemanticsNodes().isNotEmpty() }
        reveal(tag("state-date")).performTextReplacement("1900-01-01")
        open("state-check-date")
        waitForTag("state-error")
        assertTrue(ui.onAllNodesWithTag("state-as-of").fetchSemanticsNodes().isEmpty())
        assertTrue(ui.onAllNodesWithTag("state-share-fl-tract-spouse").fetchSemanticsNodes().isEmpty())

        reveal(tag("state-date")).performTextReplacement("2024-01-01")
        open("state-check-date")
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithText("Shares on 2024-01-01").fetchSemanticsNodes().isNotEmpty() }
        ui.activityRule.scenario.recreate()
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithTag("state-as-of").fetchSemanticsNodes().isNotEmpty() }
        tag("state-as-of").assertTextEquals("Shares on 2024-01-01")
        reveal(tag("state-share-fl-tract-owner")).assertTextEquals("1/1")
    }

    // After the process is killed, the saved date of one family must never be used for another.
    @Test
    fun aSavedDateForOneFamilyIsNotUsedForAnother() {
        val worked = StateLand.worked(target.assets)
        val first = worked.family
        val second = first.copy(holdings = first.holdings.map { it.copy(tractName = it.tractName + " (second family)") })
        val saved = SaveableStateRegistry(null) { true }
        show(saved, first, worked.asOf)
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithText("Shares on ${worked.asOf}").fetchSemanticsNodes().isNotEmpty() }
        reveal(tag("state-date")).performTextReplacement("2024-01-01")
        open("state-check-date")
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithText("Shares on 2024-01-01").fetchSemanticsNodes().isNotEmpty() }
        val state = AtomicReference<Map<String, List<Any?>>>()
        ui.runOnUiThread { state.set(saved.performSave()) }

        // The same family restores its checked date.
        show(SaveableStateRegistry(state.get()) { true }, first, worked.asOf)
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithText("Shares on 2024-01-01").fetchSemanticsNodes().isNotEmpty() }

        // Another family opens on its own date.
        show(SaveableStateRegistry(state.get()) { true }, second, worked.asOf)
        ui.waitUntil(timeoutMillis = 30_000) { ui.onAllNodesWithTag("state-as-of").fetchSemanticsNodes().isNotEmpty() }
        tag("state-as-of").assertTextEquals("Shares on ${worked.asOf}")
    }

    /**
     * One worksheet view on its own, reading saved state from [registry]. The screen is emptied first,
     * so each call is a new composition, as after the process was killed, in the same place.
     */
    private fun show(registry: SaveableStateRegistry, family: StateFamily, date: String) {
        ui.runOnUiThread { ui.activity.setContent {} }
        ui.waitForIdle()
        ui.runOnUiThread {
            ui.activity.setContent {
                EveryHeirTheme {
                    CompositionLocalProvider(LocalSaveableStateRegistry provides registry) {
                        StateWorksheetView("Restored", family, date, emptyMap())
                    }
                }
            }
        }
        ui.waitForIdle()
    }

    // New York land asks the usual-shares question with the EPTL 5-1.2 note, as the web's form does.
    @Test
    fun newYorkLandAsksTheUsualSharesQuestionWithItsNote() {
        val model = ViewModelProvider(ui.activity)[FamilyViewModel::class.java]
        ui.runOnUiThread {
            // The worked example's family (made for the calculation), entered as your own.
            model.ownDraft = OwnFamilyEntry(
                holder = "Owner", tract = "parcel", share = "1/1", death = "2024-06-01",
                heirs = listOf(
                    OwnFamilyEntry.Heir("heir-1", "Spouse", OwnFamilyEntry.Evidence.Alive, "2025-01-01"),
                    OwnFamilyEntry.Heir("heir-2", "Child", OwnFamilyEntry.Evidence.Alive, "2025-01-01"),
                ),
                marriages = listOf(OwnFamilyEntry.Marriage("marriage-1", spouse = "heir-1", sex = "F")),
                children = listOf(
                    OwnFamilyEntry.ChildLink("link-1", "heir-2", OwnFamilyEntry.holderId, eligible = true),
                    OwnFamilyEntry.ChildLink("link-2", "heir-2", "heir-1", eligible = true),
                ),
            )
        }
        open("land-in-states")
        open("state-own")
        open("state-pick")
        open("state-pick=NY")
        waitForTag("state-rights-${OwnFamilyEntry.holderId}")
        reveal(tag("state-ny-note")).assertTextEquals(
            "For New York land, this includes N.Y. EPTL § 5-1.2, which can bar a spouse, for example after a divorce," +
                " a final separation judgment against the spouse, abandonment or a failure to support.",
        )
    }

    @Test
    fun yourFamilysLandAsksForTheFamilyFirst() {
        open("land-in-states")
        open("state-own")
        waitForTag("state-start-own")
    }

    // From the state screen the family form opens on what was already typed, never a blank form.
    @Test
    fun enteringYourFamilyFromTheStateScreenKeepsWhatWasTyped() {
        open("start-own-family")
        waitForTag("own-form")
        reveal(tag("own-holder")).performTextReplacement("a first holder")
        Espresso.closeSoftKeyboard()
        Espresso.pressBack()
        ui.waitUntil(timeoutMillis = 10_000) { ui.onAllNodesWithTag("own-form").fetchSemanticsNodes().isEmpty() }
        open("land-in-states")
        open("state-own")
        open("state-start-own")
        waitForTag("own-form")
        assertTrue(ui.onAllNodesWithText("a first holder").fetchSemanticsNodes().isNotEmpty())
    }

    // As the web's form offers it (OwnFamilyForm.tsx options(true)): the first holder can be linked as
    // a child, so an Alabama or North Carolina family can enter the holder's parents.
    @Test
    fun theChildMenuOffersTheFirstHolder() {
        open("start-own-family")
        waitForTag("own-form")
        reveal(tag("own-holder")).performTextReplacement("a first holder")
        Espresso.closeSoftKeyboard()
        open("add-heir")
        reveal(tag("heir-1-name")).performTextReplacement("a parent")
        Espresso.closeSoftKeyboard()
        open("add-link")
        open("link-1-child")
        waitForTag("link-1-child=first-holder")
    }

    private fun tag(tag: String) = ui.onNodeWithTag(tag)
    private fun reveal(node: SemanticsNodeInteraction) = if (node.isDisplayed()) node else node.performScrollTo()
    // The menu's buttons turn on once the rule files are read off the main thread, so wait for that.
    private fun open(tag: String) {
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodes(hasTestTag(tag) and isEnabled()).fetchSemanticsNodes().isNotEmpty()
        }
        reveal(this.tag(tag)).performClick()
    }

    private fun waitForTag(tag: String) = ui.waitUntil(timeoutMillis = 30_000) {
        ui.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()
    }
}
