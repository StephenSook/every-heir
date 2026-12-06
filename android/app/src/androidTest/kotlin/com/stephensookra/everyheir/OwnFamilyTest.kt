package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Outcome
import com.stephensookra.everyheir.core.Settle
import com.stephensookra.everyheir.core.civilDate
import com.stephensookra.everyheir.engine.CourtExample
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Checked
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Evidence
import com.stephensookra.everyheir.engine.OwnerStatus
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
        e = e.marry(e.marriages[0].id, e.heirs[0].id).sex(e.marriages[0].id, "F").elect(election)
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
        val dower = e.elect("dower")
        val holder = (ready(dower, era).entries[0] as StoreRunner.Entry.Person).person
        assertEquals("dower", holder.spouseElection)
        val unasked = (ready(dower).entries[0] as StoreRunner.Entry.Person).person
        assertNull("an election the form does not ask is not sent", unasked.spouseElection)
    }

    /**
     * The web e2e's fillOwnFamily, each edit made one at a time as the form makes them:
     * Parent, Home tract, 1/1, died 2010-05-01; Child and Spouse known alive on 2015-01-01; Spouse
     * married to Parent, female; Child linked to Parent, its question not yet answered.
     */
    private fun webFamily(): OwnFamilyEntry {
        var e = OwnFamilyEntry().let { it.rename(OwnFamilyEntry.holderId, "Parent") }
            .let { it.copy(tract = "Home tract") }.let { it.copy(share = "1/1") }.let { it.copy(death = "2010-05-01") }
        for (name in listOf("Child", "Spouse")) e = withHeir(e, name, Evidence.Alive, "2015-01-01")
        e = e.let { it.addMarriage() }
        val marriage = e.marriages[0].id
        val spouse = id(e, "Spouse")
        e = e.let { it.marry(marriage, spouse) }.let { it.sex(marriage, "F") }.let { it.addChildLink() }
        val link = e.children[0].id
        val child = id(e, "Child")
        return e.let { it.relink(link, child = child, parent = OwnFamilyEntry.holderId) }
    }

    /** Adds an heir and fills the row in the page's order: name, survival evidence, date. */
    private fun withHeir(e: OwnFamilyEntry, name: String, evidence: Evidence, day: String): OwnFamilyEntry {
        val added = e.let { it.addHeir() }
        val id = added.heirs.last().id
        return added.let { it.rename(id, name) }.let { it.heir(id) { h -> h.copy(evidence = evidence) } }
            .let { it.heir(id) { h -> h.copy(day = day) } }
    }

    private fun id(e: OwnFamilyEntry, name: String) = e.heirs.first { it.name == name }.id

    /** The child link's question answered yes. */
    private fun yes(e: OwnFamilyEntry) = e.let { it.answer(it.children[0].id, true) }

    private fun day(attempt: FamilyStore.OwnAttempt?): String =
        ((attempt as? FamilyStore.OwnAttempt.Shown)?.snapshot ?: throw AssertionError("not shown: $attempt")).days.single().day.toString()

    private fun refused(attempt: FamilyStore.OwnAttempt?): FamilyStore.Stop =
        (attempt as? FamilyStore.OwnAttempt.Refused)?.stop ?: throw AssertionError("not refused: $attempt")

    /** The web's "does not ask the election when the engine will refuse survivorship" (b3da83e). */
    @Test
    fun theElectionIsNotAskedWhenTheEngineWillRefuseSurvivorship() {
        val eras = store.electionEras()
        var e = webFamily().let { it.copy(death = "1950-01-01 to 1950-12-31") }
        val child = id(e, "Child")
        e = yes(e.let { it.heir(child) { h -> h.copy(evidence = Evidence.Died) } }.let { it.heir(child) { h -> h.copy(day = "1950-06-01") } })
        val wife = id(e, "Spouse")
        e = e.let { it.rename(wife, "Wife") }.let { it.heir(wife) { h -> h.copy(day = "1960-01-01") } }
        e = withHeir(e, "Grandchild", Evidence.Alive, "1960-01-01").let { it.addChildLink() }
        val link = e.children[1].id
        val grandchild = id(e, "Grandchild")
        e = e.let { it.relink(link, child = grandchild, parent = child) }.let { it.answer(link, true) }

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
        e = yes(e.let { it.rename(wife, "Wife") }.let { it.copy(death = "1950-05-01") })
        val first = e.marriages[0].id
        e = e.let { it.sex(first, "M") }.let { it.addMarriage() }
        val second = e.marriages[1].id
        e = e.let { it.marry(second, wife) }.let { it.sex(second, "F") }

        // The page's words since 7ca398b: the two people in the marriage, the partner first.
        val message = "Parent and Wife are in more than one marriage row. Enter each marriage once."
        assertEquals(message, e.duplicateMarriage)
        assertFalse("no election is asked", e.electionNeeded(eras))
        assertEquals(Checked.Message(message), e.check(eras))
        val empty = e.let { it.copy(tract = "") }
        assertFalse(empty.complete)
        assertTrue("the press reports it even with a field empty, as the page does", empty.submittable)
        assertEquals(Checked.Message(message), empty.check(eras))
        store.open()
        val before = files()
        assertEquals(FamilyStore.OwnAttempt.Message(message), store.startOwn(e, eras))
        assertEquals("nothing reaches the engine", before, files())

        e = e.let { it.sex(first, "F") }.let { it.removeMarriage(second) }
        assertNull(e.duplicateMarriage)
        assertTrue(e.electionNeeded(eras))
    }

    /** The web's "keeps the widow election while the death date is retyped" (3c02e6c). */
    @Test
    fun theWidowsElectionStaysWhileADateIsRetyped() {
        val eras = store.electionEras()
        var e = yes(webFamily().let { it.copy(death = "1950-05-01") })
        e = e.elect("dower")
        e = e.let { it.copy(death = "1950-05-0") }
        assertFalse(e.electionNeeded(eras))
        e = e.let { it.copy(death = "1950-05-02") }
        assertTrue(e.electionNeeded(eras))
        assertEquals("dower", e.election)
        // The same while the widow's evidence date is cleared and typed again.
        val wife = id(e, "Spouse")
        for (day in listOf("", "2", "2015-01-0", "2015-01-01")) e = e.let { it.heir(wife) { h -> h.copy(day = day) } }
        assertEquals("dower", e.election)

        store.open()
        assertEquals("1950-05-02", day(store.startOwn(e, eras)))
    }

    /** The web's "keeps the widow election when a non-qualifying spouse changes" (ca7bef9, b3da83e). */
    @Test
    fun theWidowsElectionStaysWhenASpouseWhoNeverQualifiedChanges() {
        val eras = store.electionEras()
        var e = yes(webFamily().let { it.copy(death = "1950-05-01") })
        val wife = id(e, "Spouse")
        e = e.let { it.rename(wife, "Wife") }.let { it.heir(wife) { h -> h.copy(day = "1960-01-01") } }
        e = withHeir(e, "Husband", Evidence.Died, "1940-01-01").let { it.addMarriage() }
        val husband = id(e, "Husband")
        val second = e.marriages[1].id
        e = e.let { it.marry(second, husband) }.let { it.sex(second, "M") }

        e = e.elect("dower")
        e = e.let { it.heir(husband) { h -> h.copy(day = "1945-01-01") } }
        assertEquals("dower", e.election)
        e = e.let { it.copy(death = "1950-06-01") }
        assertEquals("dower", e.election)

        store.open()
        assertEquals("1950-06-01", day(store.startOwn(e, eras)))
    }

    /** The web's "clears the widow election when the spouse changes" (b3da83e). */
    @Test
    fun theWidowsElectionClearsWhenTheSpouseChanges() {
        val eras = store.electionEras()
        var e = yes(webFamily().let { it.copy(death = "1950-05-01") })
        e = withHeir(e, "Second spouse", Evidence.Alive, "1951-01-01")
        val first = e.marriages[0].id
        e = withHeir(e, "Other spouse", Evidence.Died, "1949-01-01").let { it.addMarriage() }
        val second = e.marriages[1].id
        val other = id(e, "Other spouse")
        e = e.let { it.marry(second, other) }.let { it.sex(second, "F") }
        e = e.elect("dower")

        val replacement = id(e, "Second spouse")
        e = e.let { it.marry(first, replacement) }
        assertFalse(e.electionNeeded(eras))
        e = e.let { it.sex(first, "F") }
        assertTrue(e.electionNeeded(eras))
        assertEquals("", e.election)
        store.open()
        assertEquals("election_unknown", refused(store.startOwn(e, eras)).code)
    }

    /** The web's "clears the widow election when a different spouse qualifies" (b3da83e). */
    @Test
    fun theWidowsElectionClearsWhenADifferentSpouseQualifies() {
        val eras = store.electionEras()
        var e = yes(webFamily().let { it.copy(death = "1950-05-01") })
        val firstWife = id(e, "Spouse")
        e = e.let { it.rename(firstWife, "First wife") }
        e = withHeir(e, "Second spouse", Evidence.Died, "1949-01-01").let { it.addMarriage() }
        val secondSpouse = id(e, "Second spouse")
        val second = e.marriages[1].id
        e = e.let { it.marry(second, secondSpouse) }.let { it.sex(second, "F") }

        e = e.elect("dower")
        e = e.let { it.copy(tract = "Updated tract") }.let { it.rename(firstWife, "First wife renamed") }
        assertEquals("dower", e.election)

        e = e.let { it.heir(firstWife) { h -> h.copy(day = "1949-01-01") } }
            .let { it.heir(firstWife) { h -> h.copy(evidence = Evidence.Died) } }
        assertFalse(e.electionNeeded(eras))
        e = e.let { it.heir(secondSpouse) { h -> h.copy(evidence = Evidence.Alive) } }
            .let { it.heir(secondSpouse) { h -> h.copy(day = "1951-01-01") } }
        assertTrue(e.electionNeeded(eras))
        assertEquals("", e.election)
        store.open()
        assertEquals("election_unknown", refused(store.startOwn(e, eras)).code)
    }

    /**
     * The web's "Married to" (9af67cf): a new row is married to the first holder, a marriage to an
     * heir is sent with that heir, and the first holder's own death counts only their marriages.
     */
    @Test
    fun aMarriageToAnHeirIsSentWithThatHeirAndLeftOutOfTheFirstHoldersDeath() {
        var e = withHeir(yes(webFamily()), "Child's widow", Evidence.Alive, "2015-01-01").addMarriage()
        val row = e.marriages[1].id
        assertEquals("a new row is married to the first holder", OwnFamilyEntry.holderId, e.marriages[1].partner)
        e = e.partner(row, id(e, "Child")).marry(row, id(e, "Child's widow")).sex(row, "F")
        assertEquals(listOf(id(e, "Spouse")), e.status(emptyList())?.spouses?.map { it.id })
        assertEquals(
            listOf(
                StoreRunner.Entry.Marriage(OwnFamilyEntry.holderId, id(e, "Spouse")),
                StoreRunner.Entry.Marriage(id(e, "Child"), id(e, "Child's widow")),
            ),
            ready(e).entries.filterIsInstance<StoreRunner.Entry.Marriage>(),
        )
    }

    /**
     * The web's duplicate check (7ca398b): the two people in a marriage, in either order. One person
     * can be in two marriages to different people, such as a widow of two husbands.
     */
    @Test
    fun aMarriageIsEnteredTwiceOnlyWhenTheSameTwoPeopleAreInIt() {
        var e = withHeir(webFamily(), "Second husband", Evidence.Died, "2005-01-01").addMarriage()
        e = e.partner(e.marriages[1].id, id(e, "Second husband")).marry(e.marriages[1].id, id(e, "Spouse"))
            .sex(e.marriages[1].id, "F")
        assertNull("a widow of two husbands is in two marriages", e.duplicateMarriage)
        e = e.addMarriage()
        e = e.partner(e.marriages[2].id, id(e, "Spouse")).marry(e.marriages[2].id, id(e, "Second husband"))
        assertEquals(
            "Spouse and Second husband are in more than one marriage row. Enter each marriage once.", e.duplicateMarriage,
        )
        e = e.removeMarriage(e.marriages[2].id).rename(OwnFamilyEntry.holderId, "").addMarriage()
        e = e.marry(e.marriages[2].id, id(e, "Spouse"))
        assertEquals(
            "an unnamed first holder is the page's \"First holder\"",
            "First holder and Spouse are in more than one marriage row. Enter each marriage once.", e.duplicateMarriage,
        )
    }

    /** The page's "Choose the same sex for <name> in each marriage." (7ca398b). */
    @Test
    fun aSpouseInTwoMarriagesHasTheSameSexInBoth() {
        var e = withHeir(yes(webFamily()), "Second husband", Evidence.Died, "2005-01-01").addMarriage()
        val row = e.marriages[1].id
        e = e.partner(row, id(e, "Second husband")).marry(row, id(e, "Spouse")).sex(row, "M")
        assertEquals(Checked.Message("Choose the same sex for Spouse in each marriage."), e.check(emptyList()))
        assertTrue("the same sex did not check", e.sex(row, "F").check(emptyList()) is Checked.Ready)
    }

    /** The page's "A marriage needs two different people." (9af67cf). */
    @Test
    fun aMarriageNeedsTwoDifferentPeople() {
        val e = yes(webFamily()).let { it.partner(it.marriages[0].id, id(it, "Spouse")) }
        assertEquals(Checked.Message("A marriage needs two different people."), e.check(emptyList()))
    }

    /** Removing an heir removes the marriages they are in on either side, as the page does. */
    @Test
    fun removingAnHeirRemovesEveryMarriageTheyAreIn() {
        var e = withHeir(webFamily(), "Child's widow", Evidence.Alive, "2015-01-01").addMarriage()
        e = e.partner(e.marriages[1].id, id(e, "Child")).marry(e.marriages[1].id, id(e, "Child's widow"))
        assertEquals(listOf(id(e, "Spouse")), e.removeHeir(id(e, "Child")).marriages.map { it.spouse })
    }

    /**
     * The web's 2c8c1f7: an heir's marriage entered twice doesn't hide the first holder's widow or
     * the election question, though the form still stops before working out shares.
     */
    @Test
    fun anHeirsMarriageEnteredTwiceLeavesTheFirstHoldersElectionAsked() {
        val eras = store.electionEras()
        var e = withHeir(yes(webFamily().copy(death = "1950-05-01")), "Child's wife", Evidence.Alive, "1960-01-01")
        repeat(2) {
            e = e.addMarriage()
            val row = e.marriages.last().id
            e = e.partner(row, id(e, "Child")).marry(row, id(e, "Child's wife")).sex(row, "F")
        }
        val message = "Child and Child's wife are in more than one marriage row. Enter each marriage once."
        assertEquals(message, e.duplicateMarriage)
        assertTrue(e.electionNeeded(eras))
        assertEquals(Checked.Message(message), e.check(eras))
    }

    /**
     * The web's 40ef0b5: a second row whose spouse is chosen before its "Married to" gives the first
     * holder two widows for a moment. The answer comes back once the row is the heir's.
     */
    @Test
    fun theWidowsElectionStaysWhileASecondRowIsTheFirstHoldersForAMoment() {
        val eras = store.electionEras()
        var e = yes(webFamily().copy(death = "1950-05-01")).elect("dower")
        e = withHeir(e, "Child's wife", Evidence.Alive, "1960-01-01").addMarriage()
        val row = e.marriages[1].id
        e = e.marry(row, id(e, "Child's wife")).sex(row, "F")
        assertFalse("two widows: the engine refuses two_spouses", e.electionNeeded(eras))
        e = e.partner(row, id(e, "Child"))
        assertTrue(e.electionNeeded(eras))
        assertEquals("dower", e.election)
        store.open()
        assertEquals("1950-05-01", day(store.startOwn(e, eras)))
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
     * name, and its worksheet prints the engine's assumptions for each death.
     */
    @Test
    fun anEnteredFamilyGetsTheEnginesShares() {
        val steps = vector().getJSONArray("steps").let { a -> List(a.length()) { a.getJSONObject(it) } }
        val names = steps.filter { it.getString("call") == "add_person" }
            .associate { it.getJSONObject("args").let { a -> a.getString("id") to a.getString("name") } }
        // The holdings step right after the settle: the home tract once x has settled. The vector's
        // later steps enter a second family on another tract.
        val settleAt = steps.indexOfFirst { it.getString("call") == "settle" }
        val last = steps.drop(settleAt + 1).first { it.getString("call") == "holdings" }
            .getJSONObject("expect").getJSONObject("owners")
        val owners = last.keys().asSequence().associate { names.getValue(it) to last.getString(it) }

        store.open()
        val attempt = store.startOwn(fromEmpty(), emptyList())
        val shown = attempt as? FamilyStore.OwnAttempt.Shown ?: return fail("not shown: $attempt")
        val snapshot = shown.snapshot
        assertTrue(snapshot.own)
        assertNull(snapshot.verificationFailure)
        assertFalse(snapshot.canUndo)
        assertEquals("the home place", snapshot.tract)
        val land = snapshot.days.single()
        assertEquals("2010-05-01", land.day.toString())
        assertEquals(owners, land.holdings.associate { it.owner.name to "${it.owner.num}/${it.owner.den}" })

        val text = worksheetText(snapshot, land, "2026-12-02")
        val privacy = "Private. This lists your family's owners. Share it only with your lawyer."
        assertEquals(privacy, text.lineSequence().first())
        assertTrue(text.contains(deedsLine))
        val plan = (shown.deaths.single().outcome as Outcome.Ok).value
        for (transfer in land.holdings.flatMap { it.paths }.flatMap { it.transfers }) {
            assertEquals(plan.assumptions, snapshot.assumptions(transfer))
        }
        assertTrue(text.contains("      ${Settle.linkAssumption("child 1", "decedent")}"))

        val court = store.backToCourt()
        assertFalse(court.own)
        assertNull(court.verificationFailure)
        val courtText = worksheetText(court, court.days.last(), "2026-12-02")
        assertFalse(courtText.contains(privacy))
        assertFalse(courtText.contains(deedsLine))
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

    /**
     * The court example with both 1920 deaths worked out: Rachel Norman Reed's death is a 1920 range
     * and J. C. Reed's falls inside it on 1920-06-01. The family opens on the range's last day, as
     * the page does (vectors/opening-and-status.json), not on J. C. Reed's day, where Rachel Norman
     * Reed's death leaves the owners unclear.
     */
    private fun overlappingRanges(share: String? = null): OwnFamilyEntry {
        var e = OwnFamilyEntry().filled(requireNotNull(CourtExample.read(app.assets)))
        if (share != null) e = e.copy(share = share)
        e = e.heir(id(e, "J. C. Reed")) { it.copy(evidence = Evidence.Died, day = "1920-06-01", diedTo = null) }
        e = withHeir(e, "a daughter of Rachel Norman Reed", Evidence.Alive, "1923-01-27")
        e = withHeir(e, "a son of J. C. Reed", Evidence.Alive, "1923-01-27")
        for ((child, parent) in listOf("a daughter of Rachel Norman Reed" to "Rachel Norman Reed", "a son of J. C. Reed" to "J. C. Reed")) {
            e = e.addChildLink()
            val link = e.children.last().id
            e = e.relink(link, child = id(e, child), parent = id(e, parent)).answer(link, true)
        }
        // The widow's election last, once the widows it is chosen for are final.
        return e.elect("child_part")
    }

    @Test
    fun anOverlappingRangeOpensOnItsLastDay() {
        store.open()
        val attempt = store.startOwn(overlappingRanges(), store.electionEras())
        val snapshot = (attempt as? FamilyStore.OwnAttempt.Shown)?.snapshot ?: return fail("not shown: $attempt")
        assertEquals(listOf(OwnFamilyEntry.holderId, "rachel-norman-reed", "jc-reed"), snapshot.days.map { it.moment.id })
        assertTrue(snapshot.days.all { it.moment.settled })
        // The last death in the list is J. C. Reed's, and on its day Rachel Norman Reed's is unclear.
        assertTrue(snapshot.days.last().asOfRefusal != null)
        val land = snapshot.days[snapshot.openingIndex]
        assertEquals("rachel-norman-reed", land.moment.id)
        assertEquals("1920-12-31", land.day.toString())
        assertNull(land.asOfRefusal)
        assertEquals(
            mapOf("a daughter of Rachel Norman Reed" to "1/2", "a son of J. C. Reed" to "1/2"),
            land.holdings.associate { it.owner.name to "${it.owner.num}/${it.owner.den}" },
        )
    }

    /**
     * The form checks the owners on the date the family opens on before showing it. With a first
     * share of 1/9223372036854775807 every death settles, but each owner's share on 1920-12-31 does
     * not fit 64 bits. J. C. Reed's day, the last in the list, is unclear and reads no owners, so a
     * check there would let the family through.
     */
    @Test
    fun anOverlappingRangeChecksTheOpeningSharesFit() {
        store.open()
        val attempt = store.startOwn(overlappingRanges(share = "1/9223372036854775807"), store.electionEras())
        val refused = attempt as? FamilyStore.OwnAttempt.Refused ?: return fail("not refused: $attempt")
        assertEquals(Settle.outOfRange, refused.stop.code)
        // The opening date. 1899-12-31 overflows too, so only the date tells the two checks apart.
        assertEquals("a share of ${OwnFamilyEntry.tractId} on 1920-12-31 does not fit in 64 bits", refused.stop.detail)
    }

    /**
     * An owner's birth range decides whether they are living on record, as the page says
     * (vectors/opening-and-status.json): alive after the date is not enough when they may have been
     * born after it, unless the record has them alive on the date itself.
     */
    @Test
    fun anOwnerBornAfterTheDateIsNotLivingOnRecord() {
        val owner = StoreRunner.Owner("jc-reed", "J. C. Reed", "1", "2", 1, false)
        val asOf = CivilDate.of(1920, 12, 31)
        val alive = CivilDate.of(1923, 1, 27)
        assertEquals(OwnerStatus.LivingOnRecord, OwnerStatus.read(owner, alive, CivilDate.of(1883, 3, 31), asOf))
        assertEquals(OwnerStatus.LivingStatusUnknown, OwnerStatus.read(owner, alive, CivilDate.of(1921, 1, 1), asOf))
        assertEquals(OwnerStatus.LivingOnRecord, OwnerStatus.read(owner, asOf, CivilDate.of(1921, 1, 1), asOf))
        assertEquals(OwnerStatus.EstateUnsettled, OwnerStatus.read(owner.copy(diedUnsettled = true), alive, null, asOf))
    }
}
