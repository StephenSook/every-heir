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
        assertEquals(Checked.Refused("child_not_eligible"), no.check(emptyList()))
        assertEquals(Checked.Refused("child_not_eligible"), no.copy(death = "2010-02-30").check(emptyList()))
        assertEquals(Checked.Refused("inheritance_unconfirmed"), good.answer(good.children[2].id, null).check(emptyList()))
        assertEquals(Checked.Refused("bad_value"), good.copy(death = "2010-02-30").check(emptyList()))
        // An heir's date that is not a day stops at that heir's call, after the calls before it.
        val late = ready(heir(good, 0) { it.copy(day = "0000-01-01") })
        assertEquals("bad_value", late.stop)
        assertEquals("the first holder and the holding", 2, late.entries.size)
        val ranged = ready(good.copy(death = "2010-05-01 to 2010-06-30"))
        val holder = (ranged.entries.first() as StoreRunner.Entry.Person).person
        assertEquals("2010-05-01", holder.died?.from.toString())
        assertEquals("2010-06-30", holder.died?.to.toString())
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
     * The web e2e's fillOwnFamily, each edit through [OwnFamilyEntry.edited] as the form's are:
     * Parent, Home tract, 1/1, died 2010-05-01; Child and Spouse known alive on 2015-01-01; Spouse
     * married to Parent, female; Child linked to Parent, its question not yet answered.
     */
    private fun webFamily(): OwnFamilyEntry {
        var e = OwnFamilyEntry().edited { it.rename(OwnFamilyEntry.holderId, "Parent") }
            .edited { it.copy(tract = "Home tract") }.edited { it.copy(share = "1/1") }.edited { it.copy(death = "2010-05-01") }
        for (name in listOf("Child", "Spouse")) e = withHeir(e, name, Evidence.Alive, "2015-01-01")
        e = e.edited { it.addMarriage() }
        val marriage = e.marriages[0].id
        val spouse = id(e, "Spouse")
        e = e.edited { it.marry(marriage, spouse) }.edited { it.sex(marriage, "F") }.edited { it.addChildLink() }
        val link = e.children[0].id
        val child = id(e, "Child")
        return e.edited { it.relink(link, child = child, parent = OwnFamilyEntry.holderId) }
    }

    /** Adds an heir and fills the row in the page's order: name, survival evidence, date. */
    private fun withHeir(e: OwnFamilyEntry, name: String, evidence: Evidence, day: String): OwnFamilyEntry {
        val added = e.edited { it.addHeir() }
        val id = added.heirs.last().id
        return added.edited { it.rename(id, name) }.edited { it.heir(id) { h -> h.copy(evidence = evidence) } }
            .edited { it.heir(id) { h -> h.copy(day = day) } }
    }

    private fun id(e: OwnFamilyEntry, name: String) = e.heirs.first { it.name == name }.id

    /** The child link's question answered yes. */
    private fun yes(e: OwnFamilyEntry) = e.edited { it.answer(it.children[0].id, true) }

    private fun day(attempt: FamilyStore.OwnAttempt?): String =
        ((attempt as? FamilyStore.OwnAttempt.Shown)?.snapshot ?: throw AssertionError("not shown: $attempt")).days.single().day.toString()

    private fun refused(attempt: FamilyStore.OwnAttempt?): FamilyStore.Stop =
        (attempt as? FamilyStore.OwnAttempt.Refused)?.stop ?: throw AssertionError("not refused: $attempt")

    /** The web's "does not ask the election when the engine will refuse survivorship" (b3da83e). */
    @Test
    fun theElectionIsNotAskedWhenTheEngineWillRefuseSurvivorship() {
        val eras = store.electionEras()
        var e = webFamily().edited { it.copy(death = "1950-01-01 to 1950-12-31") }
        val child = id(e, "Child")
        e = yes(e.edited { it.heir(child) { h -> h.copy(evidence = Evidence.Died) } }.edited { it.heir(child) { h -> h.copy(day = "1950-06-01") } })
        val wife = id(e, "Spouse")
        e = e.edited { it.rename(wife, "Wife") }.edited { it.heir(wife) { h -> h.copy(day = "1960-01-01") } }
        e = withHeir(e, "Grandchild", Evidence.Alive, "1960-01-01").edited { it.addChildLink() }
        val link = e.children[1].id
        val grandchild = id(e, "Grandchild")
        e = e.edited { it.relink(link, child = grandchild, parent = child) }.edited { it.answer(link, true) }

        assertTrue(e.submittable)
        assertFalse(e.electionNeeded(eras))
        store.open()
        val stop = refused(store.startOwn(e, eras))
        assertEquals("survivorship_unclear", stop.code)
        assertEquals("The record does not show whether someone outlived the person who died.", stop.reason)
    }

    /** The web's "refuses the same spouse in two marriages before working out shares" (cbe14c6). */
    @Test
    fun theSameSpouseInTwoMarriagesIsRefusedBeforeWorkingOutShares() {
        val eras = store.electionEras()
        var e = webFamily()
        val wife = id(e, "Spouse")
        e = yes(e.edited { it.rename(wife, "Wife") }.edited { it.copy(death = "1950-05-01") })
        val first = e.marriages[0].id
        e = e.edited { it.sex(first, "M") }.edited { it.addMarriage() }
        val second = e.marriages[1].id
        e = e.edited { it.marry(second, wife) }.edited { it.sex(second, "F") }

        val message = "Wife is in more than one marriage. Enter each marriage once."
        assertEquals(message, e.duplicateMarriage)
        assertFalse("no election is asked", e.electionNeeded(eras))
        assertEquals(Checked.Message(message), e.check(eras))
        val empty = e.edited { it.copy(tract = "") }
        assertFalse(empty.complete)
        assertTrue("the press reports it even with a field empty, as the page does", empty.submittable)
        assertEquals(Checked.Message(message), empty.check(eras))
        store.open()
        val before = files()
        assertEquals(FamilyStore.OwnAttempt.Message(message), store.startOwn(e, eras))
        assertEquals("nothing reaches the engine", before, files())

        e = e.edited { it.sex(first, "F") }.edited { it.removeMarriage(second) }
        assertNull(e.duplicateMarriage)
        assertTrue(e.electionNeeded(eras))
    }

    /** The web's "keeps the widow election while the death date is retyped" (3c02e6c). */
    @Test
    fun theWidowsElectionStaysWhileADateIsRetyped() {
        val eras = store.electionEras()
        var e = yes(webFamily().edited { it.copy(death = "1950-05-01") })
        e = e.edited { it.copy(election = "dower") }
        e = e.edited { it.copy(death = "1950-05-0") }
        assertFalse(e.electionNeeded(eras))
        e = e.edited { it.copy(death = "1950-05-02") }
        assertTrue(e.electionNeeded(eras))
        assertEquals("dower", e.election)
        // The same while the widow's evidence date is cleared and typed again.
        val wife = id(e, "Spouse")
        for (day in listOf("", "2", "2015-01-0", "2015-01-01")) e = e.edited { it.heir(wife) { h -> h.copy(day = day) } }
        assertEquals("dower", e.election)

        store.open()
        assertEquals("1950-05-02", day(store.startOwn(e, eras)))
    }

    /** The web's "keeps the widow election when a non-qualifying spouse changes" (ca7bef9, b3da83e). */
    @Test
    fun theWidowsElectionStaysWhenASpouseWhoNeverQualifiedChanges() {
        val eras = store.electionEras()
        var e = yes(webFamily().edited { it.copy(death = "1950-05-01") })
        val wife = id(e, "Spouse")
        e = e.edited { it.rename(wife, "Wife") }.edited { it.heir(wife) { h -> h.copy(day = "1960-01-01") } }
        e = withHeir(e, "Husband", Evidence.Died, "1940-01-01").edited { it.addMarriage() }
        val husband = id(e, "Husband")
        val second = e.marriages[1].id
        e = e.edited { it.marry(second, husband) }.edited { it.sex(second, "M") }

        e = e.edited { it.copy(election = "dower") }
        e = e.edited { it.heir(husband) { h -> h.copy(day = "1945-01-01") } }
        assertEquals("dower", e.election)
        e = e.edited { it.copy(death = "1950-06-01") }
        assertEquals("dower", e.election)

        store.open()
        assertEquals("1950-06-01", day(store.startOwn(e, eras)))
    }

    /** The web's "clears the widow election when the spouse changes" (b3da83e). */
    @Test
    fun theWidowsElectionClearsWhenTheSpouseChanges() {
        val eras = store.electionEras()
        var e = yes(webFamily().edited { it.copy(death = "1950-05-01") })
        e = withHeir(e, "Second spouse", Evidence.Alive, "1951-01-01")
        val first = e.marriages[0].id
        e = withHeir(e, "Other spouse", Evidence.Died, "1949-01-01").edited { it.addMarriage() }
        val second = e.marriages[1].id
        val other = id(e, "Other spouse")
        e = e.edited { it.marry(second, other) }.edited { it.sex(second, "F") }
        e = e.edited { it.copy(election = "dower") }

        val replacement = id(e, "Second spouse")
        e = e.edited { it.marry(first, replacement) }
        assertFalse(e.electionNeeded(eras))
        e = e.edited { it.sex(first, "F") }
        assertTrue(e.electionNeeded(eras))
        assertEquals("", e.election)
        store.open()
        assertEquals("election_unknown", refused(store.startOwn(e, eras)).code)
    }

    /** The web's "clears the widow election when a different spouse qualifies" (b3da83e). */
    @Test
    fun theWidowsElectionClearsWhenADifferentSpouseQualifies() {
        val eras = store.electionEras()
        var e = yes(webFamily().edited { it.copy(death = "1950-05-01") })
        val firstWife = id(e, "Spouse")
        e = e.edited { it.rename(firstWife, "First wife") }
        e = withHeir(e, "Second spouse", Evidence.Died, "1949-01-01").edited { it.addMarriage() }
        val secondSpouse = id(e, "Second spouse")
        val second = e.marriages[1].id
        e = e.edited { it.marry(second, secondSpouse) }.edited { it.sex(second, "F") }

        e = e.edited { it.copy(election = "dower") }
        e = e.edited { it.copy(tract = "Updated tract") }.edited { it.rename(firstWife, "First wife renamed") }
        assertEquals("dower", e.election)

        e = e.edited { it.heir(firstWife) { h -> h.copy(day = "1949-01-01") } }
            .edited { it.heir(firstWife) { h -> h.copy(evidence = Evidence.Died) } }
        assertFalse(e.electionNeeded(eras))
        e = e.edited { it.heir(secondSpouse) { h -> h.copy(evidence = Evidence.Alive) } }
            .edited { it.heir(secondSpouse) { h -> h.copy(day = "1951-01-01") } }
        assertTrue(e.electionNeeded(eras))
        assertEquals("", e.election)
        store.open()
        assertEquals("election_unknown", refused(store.startOwn(e, eras)).code)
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
        val e = fromEmpty().let { it.answer(it.children[0].id, null) }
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

    @Test
    fun answeringNoStopsTheOwnFamilyWithCatalogueCopy() {
        val code = "child_not_eligible"
        val copy = RefusalCopy.load(app.assets).getValue(code)
        val e = fromEmpty().let { it.answer(it.children[0].id, false) }
        val refused = store.startOwn(e, emptyList()) as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused")
        assertEquals(code, refused.stop.code)
        assertEquals(copy.reason, refused.stop.reason)
        assertEquals(copy.fix, refused.stop.fix)
        assertEquals("nothing was copied", 0, root.listFiles().orEmpty().size)
    }
}
