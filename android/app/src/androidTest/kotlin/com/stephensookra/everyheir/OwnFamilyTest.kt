package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Settle
import com.stephensookra.everyheir.core.civilDate
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Checked
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Evidence
import com.stephensookra.everyheir.engine.RefusalCopy
import com.stephensookra.everyheir.engine.StoreRunner
import java.io.File
import java.nio.file.Files
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith

/**
 * "Start your own family", as the web's OwnFamilyForm runs it: the same checks in the same order
 * with the same words, the same calls in the same order, and the engine's shares for the family
 * vectors/from-empty.json enters, read back by name.
 */
@RunWith(AndroidJUnit4::class)
class OwnFamilyTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val root: File = Files.createTempDirectory(app.cacheDir.toPath(), "own-test-").toFile()
    private val store = FamilyStore(app.assets, root)

    @After
    fun cleanUp() {
        store.close()
        root.deleteRecursively()
    }

    private fun vector(): JSONObject = instrumentation.context.assets.open("vectors/from-empty.json")
        .bufferedReader().use { JSONObject(it.readText()) }

    /**
     * The from-empty family as a person enters it on the form: the same names, dates, marriage and
     * child links, each link answered yes.
     */
    private fun fromEmpty(): OwnFamilyEntry {
        var e = OwnFamilyEntry(holder = "decedent", tract = "the home place", share = "1/1", death = "2010-05-01")
        for ((name, evidence, day) in listOf(
            Triple("spouse", Evidence.Alive, "2015-01-01"),
            Triple("child 1", Evidence.Alive, "2015-01-01"),
            Triple("child 2", Evidence.Died, "2004-02-01"),
            Triple("grandchild 1", Evidence.Alive, "2015-01-01"),
        )) {
            e = e.addHeir()
            val id = e.heirs.last().id
            e = e.rename(id, name).heir(id) { it.copy(evidence = evidence, day = day) }
        }
        val id = e.heirs.associate { it.name to it.id }
        e = e.addMarriage()
        e = e.marry(e.marriages[0].id, id.getValue("spouse")).sex(e.marriages[0].id, "F")
        for ((child, parent) in listOf(
            id.getValue("child 1") to OwnFamilyEntry.holderId, id.getValue("child 2") to OwnFamilyEntry.holderId,
            id.getValue("grandchild 1") to id.getValue("child 2"),
        )) {
            e = e.addChildLink()
            val link = e.children.last().id
            e = e.relink(link, child = child, parent = parent).answer(link, true)
        }
        return e
    }

    /** A first holder who died in 1950, a widow and a child who outlived them, the child linked yes. */
    private fun widowAndChild(election: String): OwnFamilyEntry {
        var e = OwnFamilyEntry(
            holder = "a first holder", tract = "the home place", share = "1/1", death = "1950-05-01",
        )
        for (name in listOf("a widow", "a child")) {
            e = e.addHeir()
            val id = e.heirs.last().id
            e = e.rename(id, name).heir(id) { it.copy(evidence = Evidence.Alive, day = "1955-01-01") }
        }
        e = e.addMarriage()
        e = e.marry(e.marriages[0].id, e.heirs[0].id).sex(e.marriages[0].id, "F").copy(election = election)
        e = e.addChildLink()
        return e.relink(e.children[0].id, child = e.heirs[1].id, parent = OwnFamilyEntry.holderId).answer(e.children[0].id, true)
    }

    /**
     * A holder who died 2010-05-01 holding 1/9223372036854775807, and two children who outlived
     * them. The Python engine settles it into halves, then raises ShareRangeError reading the
     * tract's owners: each child's 1/18446744073709551614 does not fit 64 bits.
     */
    private fun pastSixtyFourBits(): OwnFamilyEntry {
        var e = OwnFamilyEntry(holder = "a first holder", tract = "the home place", share = "1/9223372036854775807", death = "2010-05-01")
        for (name in listOf("child 1", "child 2")) {
            e = e.addHeir()
            val id = e.heirs.last().id
            e = e.rename(id, name).heir(id) { it.copy(evidence = Evidence.Alive, day = "2015-01-01") }
            e = e.addChildLink()
            e = e.relink(e.children.last().id, child = id, parent = OwnFamilyEntry.holderId).answer(e.children.last().id, true)
        }
        return e
    }

    /** Every file under the store's folder, with a hash of its bytes. */
    private fun files(): Map<String, String> = root.walkTopDown().filter { it.isFile }.associate { file ->
        file.relativeTo(root).path to java.security.MessageDigest.getInstance("SHA-256").digest(file.readBytes())
            .joinToString("") { "%02x".format(it) }
    }

    private fun shares(attempt: FamilyStore.OwnAttempt?): Map<String, String> {
        val snapshot = (attempt as? FamilyStore.OwnAttempt.Shown)?.snapshot ?: throw AssertionError("not shown: $attempt")
        return snapshot.days.single().holdings.associate { it.owner.name to "${it.owner.num}/${it.owner.den}" }
    }

    private fun ready(e: OwnFamilyEntry, eras: List<OwnFamilyEntry.ElectionEra> = emptyList()): OwnFamilyEntry.Calls =
        (e.check(eras) as? Checked.Ready)?.calls ?: throw AssertionError("did not check: ${e.check(eras)}")

    private fun heir(e: OwnFamilyEntry, index: Int, change: (OwnFamilyEntry.Heir) -> OwnFamilyEntry.Heir) =
        e.heir(e.heirs[index].id, change)

    @Test
    fun theFormChecksInTheWebsOrderWithItsWords() {
        assertEquals(Checked.Incomplete, OwnFamilyEntry().check(emptyList()))
        val good = fromEmpty()
        ready(good)

        assertEquals(Checked.Message(OwnFamilyEntry.namesMessage), heir(good, 0) { it.copy(name = "  ") }.check(emptyList()))
        assertEquals(Checked.Message(OwnFamilyEntry.namesMessage), good.copy(tract = " ").check(emptyList()))
        assertEquals(Checked.Message(OwnFamilyEntry.deathMessage), good.copy(death = "May 1, 2010").check(emptyList()))
        assertEquals(
            "death is checked first",
            Checked.Message(OwnFamilyEntry.deathMessage), good.copy(death = "May 1, 2010", share = "one").check(emptyList()),
        )
        assertEquals(Checked.Message(OwnFamilyEntry.shareMessage), good.copy(share = "one").check(emptyList()))
        assertEquals(Checked.Message(OwnFamilyEntry.dayMessage), heir(good, 1) { it.copy(day = "2015/01/01") }.check(emptyList()))

        // A link not answered yes stops it before any call, ahead of a date that is not a day.
        val no = good.answer(good.children[1].id, false)
        assertEquals(Checked.Refused("inheritance_unconfirmed"), no.check(emptyList()))
        assertEquals(Checked.Refused("inheritance_unconfirmed"), no.copy(death = "2010-02-30").check(emptyList()))
        assertEquals(Checked.Refused("inheritance_unconfirmed"), good.answer(good.children[2].id, null).check(emptyList()))
        assertEquals(Checked.Refused("bad_value"), good.copy(death = "2010-02-30").check(emptyList()))
        // An heir's date that is not a day stops at that heir's call, after the calls before it.
        val late = ready(heir(good, 0) { it.copy(day = "0000-01-01") })
        assertEquals("bad_value", late.stop)
        assertEquals("the first holder and the holding", 2, late.entries.size)
        assertEquals("2010-06-30", ready(good.copy(death = "2010-05-01 to 2010-06-30")).asOf)
    }

    @Test
    fun theCallsAreTheWebsInItsOrder() {
        val e = fromEmpty()
        val calls = ready(e)
        val id = e.heirs.associate { it.name to it.id }
        fun day(s: String): CivilDate = requireNotNull(civilDate(s))
        val x = OwnFamilyEntry.holderId
        assertEquals(
            listOf(
                StoreRunner.Entry.Person(Edit.Person(x, "decedent", died = Edit.DateRange(day("2010-05-01"), day("2010-05-01")))),
                StoreRunner.Entry.Holding(Edit.Holding(x, "tract", "the home place", "1", "1")),
                StoreRunner.Entry.Person(Edit.Person(id.getValue("spouse"), "spouse", aliveOn = day("2015-01-01"), sex = "F")),
                StoreRunner.Entry.Person(Edit.Person(id.getValue("child 1"), "child 1", aliveOn = day("2015-01-01"))),
                StoreRunner.Entry.Person(
                    Edit.Person(id.getValue("child 2"), "child 2", died = Edit.DateRange(day("2004-02-01"), day("2004-02-01"))),
                ),
                StoreRunner.Entry.Person(Edit.Person(id.getValue("grandchild 1"), "grandchild 1", aliveOn = day("2015-01-01"))),
                StoreRunner.Entry.Marriage(x, id.getValue("spouse")),
                StoreRunner.Entry.Child(id.getValue("child 1"), x),
                StoreRunner.Entry.Child(id.getValue("child 2"), x),
                StoreRunner.Entry.Child(id.getValue("grandchild 1"), id.getValue("child 2")),
            ),
            calls.entries,
        )
        assertEquals(x, calls.decedent)
        assertEquals("2010-05-01", calls.asOf)
    }

    @Test
    fun theRowsClearAnswersAndLinksAsTheWebDoes() {
        var e = fromEmpty()
        val child2 = e.heirs[2].id
        e = e.rename(child2, "child two")
        assertEquals("a renamed person's links need a new answer", listOf(true, null, null), e.children.map { it.eligible })
        e = e.marry(e.marriages[0].id, e.heirs[1].id)
        assertEquals("a changed spouse needs their sex again", "", e.marriages[0].sex)
        e = e.relink(e.children[0].id, parent = e.heirs[0].id)
        assertNull("a changed parent needs a new answer", e.children[0].eligible)
        e = e.answer(e.children[0].id, true).relink(e.children[0].id, parent = OwnFamilyEntry.holderId)
        e = e.removeHeir(child2)
        assertEquals("removing an heir removes their links", 1, e.children.size)
        assertEquals(
            "Is child 1 a birth child able to inherit from decedent: not adopted out, not born outside the marriage" +
                " without proof, not the parent's killer?",
            e.question(e.children[0]),
        )
        e = e.addHeir()
        e = e.rename(e.heirs.last().id, "child 1")
        assertEquals(listOf("spouse", "child 1 (2)", "grandchild 1", "child 1 (4)"), e.options(false).map { it.label })
        assertEquals("decedent", e.options(true).first().label)
    }

    @Test
    fun theElectionIsAskedOnlyWhenTheWebAsksIt() {
        val era = listOf(OwnFamilyEntry.ElectionEra("1900-01-01", "2010-06-01"))
        val e = fromEmpty()
        assertTrue(e.electionNeeded(era))
        assertFalse(e.electionNeeded(emptyList()))
        assertFalse("the era starts after the death", e.electionNeeded(listOf(OwnFamilyEntry.ElectionEra("2010-05-02", null))))
        assertFalse("the era ended", e.electionNeeded(listOf(OwnFamilyEntry.ElectionEra("1900-01-01", "2010-05-01"))))
        assertFalse("no wife survives", e.sex(e.marriages[0].id, "M").electionNeeded(era))
        val dower = e.copy(election = "dower")
        val holder = (ready(dower, era).entries[0] as StoreRunner.Entry.Person).person
        assertEquals("dower", holder.spouseElection)
        val unasked = (ready(dower).entries[0] as StoreRunner.Entry.Person).person
        assertNull("an election the form does not ask is not sent", unasked.spouseElection)
    }

    /**
     * A changed spouse clears the widow's election, as it clears the spouse's sex: the election
     * was the earlier wife's, so the new one has to be asked.
     */
    @Test
    fun aChangedSpouseNeedsTheWidowsElectionAgain() {
        val era = listOf(OwnFamilyEntry.ElectionEra("1900-01-01", "2010-06-01"))
        var e = fromEmpty().copy(election = "dower")
        e = e.marry(e.marriages[0].id, e.heirs[1].id).sex(e.marriages[0].id, "F")
        assertEquals("a changed spouse needs the widow's election again", "", e.election)
        assertTrue("the new wife survives with a child line", e.electionNeeded(era))
        val holder = (ready(e, era).entries[0] as StoreRunner.Entry.Person).person
        assertNull("the earlier wife's election does not reach the engine", holder.spouseElection)
    }

    /**
     * The web keys its election on each chosen spouse's id, sex and survival (da52dee on
     * lane/web): with two marriages, swapping which spouse is the surviving wife keeps the same
     * ids but asks the election again. Names and the tract do not. Every edit goes through
     * [OwnFamilyEntry.edited], as the form's edits do.
     */
    @Test
    fun aDifferentSpouseQualifyingNeedsTheWidowsElectionAgain() {
        val era = listOf(OwnFamilyEntry.ElectionEra("1900-01-01", "2010-06-01"))
        var e = fromEmpty().edited { it.addHeir() }
        val second = e.heirs.last().id
        e = e.edited { it.rename(second, "second spouse").heir(second) { h -> h.copy(evidence = Evidence.Alive, day = "2015-01-01") } }
        e = e.edited { it.addMarriage() }
        val (first, other) = e.marriages[0].id to e.marriages[1].id
        e = e.edited { it.marry(other, second) }.edited { it.sex(other, "M") }

        e = e.edited { it.copy(election = "dower") }
        e = e.edited { it.copy(tract = "updated tract") }.edited { it.rename(it.heirs[0].id, "first wife renamed") }
        assertEquals("names and the tract keep the answer", "dower", e.election)

        e = e.edited { it.sex(other, "F") }.edited { it.sex(first, "M") }
        assertEquals("a different wife qualifying needs the election again", "", e.election)
        e = e.edited { it.sex(first, "F") }.edited { it.sex(other, "M") }
        assertEquals("changing back does not bring the old answer back, as on the web", "", e.election)
        val holder = (ready(e, era).entries[0] as StoreRunner.Entry.Person).person
        assertNull("the earlier answer does not reach the engine", holder.spouseElection)

        e = e.edited { it.copy(election = "dower") }.edited { it.heir(it.heirs[0].id) { h -> h.copy(day = "2009-01-01") } }
        assertEquals("a wife whose evidence no longer shows her surviving needs it again", "", e.election)
        e = e.edited { it.copy(election = "dower") }.edited { it.copy(death = "2010-05-02") }
        assertEquals("a new death date that keeps every spouse's survival keeps it", "dower", e.election)
        e = e.edited { it.copy(death = "2016-01-01") }
        assertEquals("a death date after the evidence changes survival and asks again", "", e.election)
    }

    /** The eras the app reads with election_eras are the shipped rules-only store's Rule nodes that need one. */
    @Test
    fun theElectionErasAreTheStoresRules() {
        val export = instrumentation.context.assets.open("rules-export/rules-only.json").bufferedReader()
            .use { JSONObject(it.readText()) }
        val nodes = export.getJSONObject("store").getJSONArray("nodes").let { a -> List(a.length()) { a.getJSONObject(it) } }
        val want = nodes.filter { node ->
            val labels = node.getJSONArray("labels").let { a -> List(a.length()) { a.getString(it) } }
            "Rule" in labels && node.getJSONObject("properties").optBoolean("requires_election")
        }.map {
            val dates = it.getJSONObject("dates")
            OwnFamilyEntry.ElectionEra(dates.getString("start"), if (dates.isNull("end_before")) null else dates.getString("end_before"))
        }.sortedBy { it.start }
        assertTrue("the store has no era that needs an election", want.isNotEmpty())
        assertEquals(want, store.electionEras())
    }

    /**
     * A widow's election reaches the engine. What each answer gives is the engine's, from running
     * this family through the Python engine: Unknown is election_unknown, a child's part halves the
     * land with the child, and dower leaves the child the land.
     */
    @Test
    fun aWidowsElectionGoesToTheEngine() {
        val eras = store.electionEras()
        assertTrue(widowAndChild("").electionNeeded(eras))
        assertFalse("no era needs it", widowAndChild("").electionNeeded(emptyList()))
        store.open()
        val unknown = store.startOwn(widowAndChild(""), eras) as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused")
        assertEquals("election_unknown", unknown.stop.code)
        assertEquals(mapOf("a widow" to "1/2", "a child" to "1/2"), shares(store.startOwn(widowAndChild("child_part"), eras)))
        assertEquals(mapOf("a child" to "1/1"), shares(store.startOwn(widowAndChild("dower"), eras)))
    }

    /**
     * The from-empty family, worked out on the phone, gets the engine's era and owners, read by
     * name, and its worksheet words each child link on the line it passes through.
     */
    @Test
    fun anEnteredFamilyGetsTheEnginesShares() {
        val steps = vector().getJSONArray("steps").let { a -> List(a.length()) { a.getJSONObject(it) } }
        val names = steps.filter { it.getString("call") == "add_person" }
            .associate { it.getJSONObject("args").let { a -> a.getString("id") to a.getString("name") } }
        val last = steps.last { it.getString("call") == "holdings" }.getJSONObject("expect").getJSONObject("owners")
        val owners = last.keys().asSequence().associate { names.getValue(it) to last.getString(it) }

        store.open()
        val shown = store.startOwn(fromEmpty(), emptyList())
        val snapshot = (shown as? FamilyStore.OwnAttempt.Shown)?.snapshot ?: return fail("not shown: $shown")
        assertTrue(snapshot.own)
        assertNull(snapshot.verificationFailure)
        assertFalse(snapshot.canUndo)
        assertEquals("the home place", snapshot.tract)
        val land = snapshot.days.single()
        assertEquals("2010-05-01", land.day.toString())
        assertEquals(owners, land.holdings.associate { it.owner.name to "${it.owner.num}/${it.owner.den}" })

        val text = worksheetText(snapshot, land, "2026-12-02")
        assertTrue(text.contains(deedsLine))
        val grandchild = land.holdings.single { it.owner.name == "grandchild 1" }
        assertEquals(
            listOf(Settle.linkAssumption("child 2", "decedent"), Settle.linkAssumption("grandchild 1", "child 2")),
            grandchild.paths.flatMap { p -> p.transfers.flatMap(snapshot::assumptions) },
        )
        val spouse = land.holdings.single { it.owner.name == "spouse" }
        assertEquals(emptyList<String>(), spouse.paths.flatMap { p -> p.transfers.flatMap(snapshot::assumptions) })
        assertTrue(text.contains("      ${Settle.linkAssumption("child 1", "decedent")}"))

        val court = store.backToCourt()
        assertFalse(court.own)
        assertNull(court.verificationFailure)
        val courtText = worksheetText(court, court.days.last(), "2026-12-02")
        assertFalse(courtText.contains(deedsLine))
        assertFalse(courtText.contains(" is treated as a birth child able to inherit from "))
    }

    /**
     * The engine's own refusal stops it: the card carries the catalog's words, the family shown
     * stays, and the refused copy is gone from the phone.
     */
    @Test
    fun anEngineRefusalLeavesTheFamilyShown() {
        store.open()
        var e = fromEmpty()
        // The spouse is also entered as a child of the first holder: one line of descent.
        e = e.addChildLink()
        val link = e.children.last().id
        e = e.relink(link, child = e.marriages[0].spouse, parent = OwnFamilyEntry.holderId).answer(link, true)
        val refused = store.startOwn(e, emptyList()) as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused")
        assertEquals("married_in_line", refused.stop.code)
        assertEquals(RefusalCopy.load(app.assets).getValue("married_in_line").reason, refused.stop.reason)
        assertTrue(refused.stop.fix.isNotEmpty())
        assertEquals("the refused copy stayed", 1, root.listFiles().orEmpty().size)
    }

    /**
     * Shares that settle but whose owners do not fit 64 bits stop with
     * share_arithmetic_out_of_range, and the family shown before stays exactly as it was: its
     * working copy is untouched and the refused copy is gone.
     */
    @Test
    fun ownersPastSixtyFourBitsStopAndKeepTheFamilyShown() {
        store.open()
        assertTrue(store.startOwn(fromEmpty(), emptyList()) is FamilyStore.OwnAttempt.Shown)
        val kept = files()
        assertTrue("no working copy", kept.isNotEmpty())
        val refused = store.startOwn(pastSixtyFourBits(), emptyList()) as? FamilyStore.OwnAttempt.Refused
            ?: return fail("not refused")
        assertEquals("share_arithmetic_out_of_range", refused.stop.code)
        assertEquals(RefusalCopy.load(app.assets).getValue("share_arithmetic_out_of_range").reason, refused.stop.reason)
        assertEquals("the family shown changed", kept, files())
    }

    /**
     * The first refusal is the one the engine gives first: a death range that runs backwards stops
     * at the first holder's call, ahead of an heir's date that is not a day.
     */
    @Test
    fun aRefusalComesAtItsOwnCallInTheEnginesOrder() {
        val e = heir(fromEmpty().copy(death = "2010-05-01 to 2010-04-30"), 0) { it.copy(day = "2010-02-30") }
        val first = store.startOwn(e, emptyList()) as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused")
        assertEquals("bad_date_range", first.stop.code)
        val late = store.startOwn(e.copy(death = "2010-05-01"), emptyList()) as? FamilyStore.OwnAttempt.Refused
            ?: return fail("not refused")
        assertEquals("bad_value", late.stop.code)
        assertEquals("a refused copy stayed", 0, root.listFiles().orEmpty().size)
    }

    @Test
    fun aLinkNotAnsweredYesStopsWithTheWebsWords() {
        val e = fromEmpty().let { it.answer(it.children[0].id, false) }
        val refused = store.startOwn(e, emptyList()) as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused")
        assertEquals("inheritance_unconfirmed", refused.stop.code)
        assertEquals("This person isn't confirmed as able to inherit from this parent.", refused.stop.reason)
        assertEquals(
            "Link them only if they're a birth child of this parent, not adopted out, not born outside the marriage" +
                " without proof, and not the parent's killer. The engine can't check these facts, so it doesn't work" +
                " out shares through this link.",
            refused.stop.fix,
        )
        assertEquals("nothing was copied", 0, root.listFiles().orEmpty().size)
        assertEquals(
            FamilyStore.OwnAttempt.Message(OwnFamilyEntry.shareMessage),
            store.startOwn(e.copy(share = "x"), emptyList()),
        )
        assertNull("an incomplete form is not sent", store.startOwn(OwnFamilyEntry(), emptyList()))
    }
}
