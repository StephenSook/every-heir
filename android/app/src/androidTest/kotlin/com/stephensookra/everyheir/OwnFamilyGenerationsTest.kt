package com.stephensookra.everyheir

import ai.relatedb.Database
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Outcome
import com.stephensookra.everyheir.core.civilDate
import com.stephensookra.everyheir.engine.BundledStore
import com.stephensookra.everyheir.engine.CourtExample
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.OwnFamilyStatus
import com.stephensookra.everyheir.engine.StoreQueries
import com.stephensookra.everyheir.engine.StoreRunner
import com.stephensookra.everyheir.engine.text
import java.nio.file.Files
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OwnFamilyGenerationsTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val cache = Files.createTempDirectory(app.cacheDir.toPath(), "own-generations-test-").toFile()
    private val store = FamilyStore(app.assets, cache)
    private val vectors = instrumentation.context.assets.open("vectors/own-family-vectors.json")
        .bufferedReader().use { JSONObject(it.readText()) }

    @After
    fun cleanUp() {
        store.close()
        cache.deleteRecursively()
    }

    @Test
    fun courtExampleKeepsTheHeirsDeathRange() {
        val vector = vectors.getJSONObject("cases").getJSONObject("court_example_reed")
        val people = vector.getJSONArray("entries").objects().filter { it.getString("call") == "add_person" }
            .map { it.getJSONObject("args") }.associateBy { it.getString("id") }
        val heirId = "rachel-norman-reed"
        val span = people.getValue(heirId).getJSONArray("died")
        val dates = List(span.length()) { span.getString(it) }
        val election = people.getValue("jj-reed").getString("spouse_election")
        val form = OwnFamilyEntry().filled(checkNotNull(CourtExample.read(app.assets))).elect(election)
        val eras = store.electionEras()
        fun deathRange(entry: OwnFamilyEntry): Edit.DateRange {
            val checked = entry.check(eras) as? OwnFamilyEntry.Checked.Ready
                ?: throw AssertionError("the court example did not produce entries")
            val person = checked.calls.entries.filterIsInstance<StoreRunner.Entry.Person>().single { it.person.id == heirId }
            return checkNotNull(person.person.died)
        }
        val range = deathRange(form)
        assertEquals(dates, listOf(range.from.toString(), range.to.toString()))

        val attempt = store.startOwn(form, eras)
        val shown = attempt as? FamilyStore.OwnAttempt.Shown ?: throw AssertionError("court_example_reed: $attempt")
        assertEquals(dates.last(), shown.snapshot.days.last().day.toString())
        val owners = vector.getJSONObject("owners")
        val date = "1920-06-01"
        val unclear = vector.getJSONObject("unclear").getJSONArray(date)
        val runner = StoreRunner(app.assets)
        val queries = StoreQueries(app.assets)
        val tract = OwnFamilyEntry.tractId
        val working = cache.listFiles().orEmpty().single().resolve("own-family.rl")
        Database.openReadOnly(working.path).use { db ->
            db.connect().use { conn ->
                for (day in owners.keys()) {
                    val actual = runner.owners(conn, tract, checkNotNull(civilDate(day)))
                    assertEquals(
                        day, owners.getJSONObject(day).fractions(), actual.associate { it.id to "${it.num}/${it.den}" },
                    )
                }
                val actual = queries.run(conn, "holdings_unclear", mapOf("tract" to tract, "as_of" to date))
                    .map { it.text("id") }
                assertEquals(date, List(unclear.length()) { unclear.getString(it) }, actual)
                assertEquals(date, listOf(heirId), actual)
            }
        }
        val status = form.copy(death = date).status(eras)?.spouses?.single { it.id == heirId }?.status
        assertEquals(OwnFamilyStatus.Status.Unclear, status)
        val exact = deathRange(form.heir(heirId) { it.withDay(date) })
        assertEquals(listOf(date, date), listOf(exact.from.toString(), exact.to.toString()))
    }

    @Test
    fun threeGenerationsSettleInOrder() {
        val shown = assertVector("three_generations")
        assertEquals("2005-06-01", shown.snapshot.days[shown.snapshot.latestSettledIndex].day.toString())
    }

    @Test
    fun anHeirWhoDiedFirstTakesNothing() {
        assertVector("heir_died_first")
    }

    @Test
    fun sameDayHeirsStopAtTheChildsDeath() {
        val shown = assertVector("same_day_heirs")
        val snapshot = shown.snapshot
        assertEquals("2001-03-01", snapshot.days[snapshot.latestSettledIndex].day.toString())
        val stopped = snapshot.days.last()
        assertEquals("2005-06-01", stopped.day.toString())
        assertTrue(stopped.holdings.single { it.owner.id == "b" }.owner.diedUnsettled)
        val text = worksheetText(snapshot, stopped, "2005-06-01")
        assertTrue(text.contains(
            "\nFACTS STILL MISSING\nchild b's death is not worked out: " +
                "The record does not show whether someone outlived the person who died.\n" +
                "Confirm the estate record and heirs.\n",
        ))
    }

    @Test
    fun aDeathIn2026SettlesUnderThe2022Era() {
        val shown = assertVector("death_in_2026")
        assertEquals("2026-06-01", shown.snapshot.days[shown.snapshot.latestSettledIndex].day.toString())
    }

    @Test
    fun aDeathOn2027NewYearsDayHasNoEra() {
        val shown = assertVector("death_on_2027_01_01")
        val snapshot = shown.snapshot
        assertEquals("2026-06-01", snapshot.days[snapshot.latestSettledIndex].day.toString())
        val stopped = snapshot.days.last()
        assertEquals("2027-01-01", stopped.day.toString())
        assertEquals(listOf("no_era"), stopped.moment.refusals.map { it.code })
    }

    @Test
    fun aWidowsOneFifthFloorCitesTheOneFifthClause() {
        val shown = assertVector("widows_floor_1983")
        val plan = (shown.deaths.single().outcome as Outcome.Ok).value
        assertEquals("one-fifth", plan.shares.single { it.heir == "w" }.quote)
    }

    @Test
    fun aSpousesOneFourthFloorCitesTheSentenceThatHoldsIt() {
        val shown = assertVector("spouses_floor_1990")
        val plan = (shown.deaths.single().outcome as Outcome.Ok).value
        assertEquals("spouse-and-descendants", plan.shares.single { it.heir == "w" }.quote)
    }

    @Test
    fun aFirstHoldersWidowTakesTheSpousesShare() {
        val shown = assertVector("holders_widow")
        val plan = (shown.deaths.single().outcome as Outcome.Ok).value
        assertEquals("spouse-and-descendants", plan.shares.single { it.heir == "w" }.quote)
    }

    /** The heir's widow is married to the heir, so she takes from the heir's death, not the first holder's. */
    @Test
    fun anHeirsWidowTakesFromThatHeir() {
        val shown = assertVector("heirs_widow")
        val (holder, heir) = shown.deaths.map { (it.outcome as Outcome.Ok).value }
        assertFalse(holder.shares.any { it.heir == "bw" })
        assertEquals("1/2", heir.shares.single { it.heir == "bw" }.share.toString())
    }

    @Test
    fun bothWidowsTakeFromTheirOwnHusbands() {
        val shown = assertVector("both_widows")
        assertEquals("2005-06-01", shown.snapshot.days[shown.snapshot.latestSettledIndex].day.toString())
    }

    /**
     * An heir's death with no marriage entered settles as if no spouse survived, and the worksheet
     * says so on that death, in the page's words, before the engine's assumptions.
     */
    @Test
    fun anHeirWithNoSpouseEnteredSaysSoOnTheWorksheet() {
        val snapshot = assertVector("heir_no_spouse_entered").snapshot
        val transfers = snapshot.days[snapshot.latestSettledIndex].holdings.flatMap { it.paths }.flatMap { it.transfers }
        assertEquals(
            "No surviving spouse was entered for child b. This assumes none survived.",
            snapshot.noSpouse(transfers.first { it.from == "b" }),
        )
        assertNull("never on the first holder's death", snapshot.noSpouse(transfers.first { it.from == OwnFamilyEntry.holderId }))
    }

    @Test
    fun worksheetAssumptionsMatchEverySharedVector() {
        val cases = vectors.getJSONObject("cases")
        assertTrue(cases.has("widows_dower_1950"))
        // The form takes one date per heir and no birth date. A case where one person has both a
        // death range and an alive date, or a birth date (a spouse born after the death), is checked
        // below the form instead, in FromEmptyTest. Name the skipped cases, so a new one cannot drop
        // out of this test unnoticed.
        val belowForm = cases.keys().asSequence().sorted().filter { name ->
            cases.getJSONObject(name).getJSONArray("entries").objects().any {
                it.getString("call") == "add_person" &&
                    it.getJSONObject("args").let { a -> a.has("born") || (a.has("died") && a.has("alive_on")) }
            }
        }.toList()
        assertEquals(listOf("child_range_starts_first", "spouse_born_after"), belowForm)
        for (name in cases.keys().asSequence().sorted().filterNot { it in belowForm }) {
            val shown = assertVector(name)
            val vector = cases.getJSONObject(name)
            val holder = vector.getJSONArray("entries").objects().single { it.getString("call") == "add_holding" }
                .getJSONObject("args").getString("person")
            val assumptions = vector.getJSONObject("assumptions")
            val expected = assumptions.keys().asSequence().associateWith { assumptions.getJSONArray(it).strings() }
            // The page's line for a settled death of anyone but the first holder who is in no
            // marriage row (web/src/ui/marriages.ts, noSpouseLines).
            val entries = vector.getJSONArray("entries").objects()
            val married = entries.filter { it.getString("call") == "add_marriage" }
                .flatMap { it.getJSONObject("args").let { a -> listOf(a.getString("a"), a.getString("b")) } }.toSet()
            val names = entries.filter { it.getString("call") == "add_person" }.map { it.getJSONObject("args") }
                .associate { it.getString("id") to it.getString("name") }
            val noSpouse = vector.getJSONArray("settled").objects()
                .filter { it.has("shares") && it.getString("person") != holder && it.getString("person") !in married }
                .associate {
                    val id = it.getString("person")
                    id to "No surviving spouse was entered for ${names.getValue(id)}. This assumes none survived."
                }
            assertAssumptions(shown.snapshot, expected, noSpouse, name) { id -> if (id == OwnFamilyEntry.holderId) holder else id }
        }
    }

    @Test
    fun courtWorksheetAssumptionsMatchTheBundledExport() {
        val export = app.assets.open("data/export/reed-v-norman.json").bufferedReader().use { JSONObject(it.readText()) }
        val expected = export.getJSONArray("deaths").objects().mapNotNull { death ->
            death.optJSONArray("assumptions")?.let { death.getString("person") to it.strings() }
        }.toMap()
        assertTrue(expected.isNotEmpty())
        // The court family is not one the person entered, so no death there gets the no-spouse line.
        assertAssumptions(store.open(), expected, emptyMap(), "court family") { it }
    }

    @Test
    fun worksheetFollowUpsMatchTheOwnerRecord() {
        val snapshot = assertVector("court_example_reed").snapshot
        val unknown = "Confirm whether the owner is living. If deceased, find the death and estate records."
        val estate = "Confirm the estate record and heirs."
        val (first, last) = snapshot.days
        val before = worksheetText(snapshot, first)
        val after = worksheetText(snapshot, last)
        assertEquals(listOf(unknown), before.lines().filter { it == unknown || it == estate })
        assertEquals(listOf(estate), after.lines().filter { it == unknown || it == estate })
        assertTrue(after.contains("Rachel Norman Reed's death is not worked out:"))
    }

    /**
     * Each transfer's engine assumptions are the expected ones, and its no-spouse line is the one
     * [noSpouse] names for that death (none when it names none), shown first in the text.
     */
    private fun assertAssumptions(
        snapshot: FamilySnapshot, expected: Map<String, List<String>>, noSpouse: Map<String, String>, label: String,
        fixtureId: (String) -> String,
    ) {
        val seen = mutableSetOf<String>()
        for (land in snapshot.days) {
            val text = worksheetText(snapshot, land)
            for (transfer in land.holdings.flatMap { it.paths }.flatMap { it.transfers }) {
                val id = fixtureId(transfer.from)
                val lines = expected.getValue(id)
                seen += id
                assertEquals("$label: $id", lines, snapshot.assumptions(transfer))
                assertEquals("$label: $id no-spouse line", noSpouse[id], snapshot.noSpouse(transfer))
                val shown = listOfNotNull(noSpouse[id]) + lines
                if (shown.isNotEmpty()) {
                    val block = shown.joinToString("\n", prefix = "\n", postfix = "\n") { "      $it" }
                    assertTrue("$label: $id in the text", text.contains(block))
                }
            }
        }
        assertEquals(label, expected.keys, seen)
    }

    /** Checks the file is the one made with the bundled rules, then enters one case's family. */
    private fun start(name: String): Triple<JSONObject, JSONObject, FamilyStore.OwnAttempt?> {
        assertEquals("test fixture, not evidence", vectors.getString("label"))
        assertEquals("release", vectors.getString("mode"))
        val manifest = app.assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        assertEquals(BundledStore.pinnedDigest(manifest, "rules/georgia.json"), vectors.getString("rules_sha256"))
        val vector = vectors.getJSONObject("cases").getJSONObject(name)
        val entries = vector.getJSONArray("entries").objects()
        val holding = entries.single { it.getString("call") == "add_holding" }.getJSONObject("args")
        return Triple(vector, holding, store.startOwn(formEntry(entries, holding), store.electionEras()))
    }

    private fun assertVector(name: String): FamilyStore.OwnAttempt.Shown {
        val (vector, holding, attempt) = start(name)
        val holder = holding.getString("person")
        fun fixtureId(id: String) = if (id == OwnFamilyEntry.holderId) holder else id
        val shown = attempt as? FamilyStore.OwnAttempt.Shown ?: throw AssertionError("$name: $attempt")
        val expectedDeaths = vector.getJSONArray("settled").objects()
        val quotes = vector.getJSONObject("quotes")

        assertEquals(name, expectedDeaths.map { it.getString("person") }, shown.deaths.map { fixtureId(it.person) })
        for ((expected, death) in expectedDeaths.zip(shown.deaths)) {
            when (val outcome = death.outcome) {
                is Outcome.Ok -> {
                    assertEquals(death.person, outcome.value.decedent)
                    assertEquals(expected.getString("era"), outcome.value.eraId)
                    assertEquals(
                        expected.getJSONObject("shares").fractions(),
                        outcome.value.shares.associate { fixtureId(it.heir) to it.share.toString() },
                    )
                    assertEquals(
                        "$name: quotes",
                        quotes.getJSONObject(expected.getString("person")).fractions(),
                        outcome.value.shares.associate { fixtureId(it.heir) to it.quote },
                    )
                }
                is Outcome.Refused -> assertEquals(expected.refusalCodes(), outcome.reasons.map { it.code })
            }
        }

        val days = shown.snapshot.days
        assertEquals(name, expectedDeaths.map { it.getString("person") }, days.map { fixtureId(it.moment.id) })
        assertEquals(expectedDeaths.map { it.refusalCodes() }, days.map { it.moment.refusals.map { stop -> stop.code } })
        val owners = vector.getJSONObject("owners")
        for (land in days) {
            // The court form uses the first day of an heir's death range. Read the vector's
            // dates from the store below even when they do not coincide with a day on screen.
            val expected = owners.optJSONObject(land.day.toString()) ?: continue
            assertEquals(
                expected.fractions(),
                land.holdings.associate { fixtureId(it.owner.id) to "${it.owner.num}/${it.owner.den}" },
            )
        }
        val dates = owners.keys().asSequence().toList().sorted()
        val later = "2005-06-01"
        val runner = StoreRunner(app.assets)
        val working = cache.listFiles().orEmpty().single().resolve("own-family.rl")
        Database.openReadOnly(working.path).use { db ->
            db.connect().use { conn ->
                // The predeceased case gives only 2001. Its owners should still hold in 2005. A case
                // whose first death comes after 2005 checks only its own dates.
                for (date in (dates + later).distinct().filter { it >= dates.first() }) {
                    val expected = owners.getJSONObject(if (owners.has(date)) date else dates.last()).fractions()
                    val actual = runner.owners(conn, holding.getString("tract"), checkNotNull(civilDate(date)))
                    assertEquals("$name on $date", expected, actual.associate { fixtureId(it.id) to "${it.num}/${it.den}" })
                }
            }
        }
        return shown
    }

    private fun formEntry(entries: List<JSONObject>, holding: JSONObject): OwnFamilyEntry {
        val holder = holding.getString("person")
        fun formId(id: String) = if (id == holder) OwnFamilyEntry.holderId else id
        val people = entries.filter { it.getString("call") == "add_person" }.map { it.getJSONObject("args") }
            .associateBy { it.getString("id") }
        val first = people.getValue(holder)
        val span = first.getJSONArray("died")
        val heirs = (people - holder).map { (id, person) ->
            val died = person.optJSONArray("died")
            val evidence = if (died == null) OwnFamilyEntry.Evidence.Alive else OwnFamilyEntry.Evidence.Died
            OwnFamilyEntry.Heir(id, person.getString("name"), evidence, died?.getString(0) ?: person.getString("alive_on"))
        }
        val links = entries.filter { it.getString("call") == "add_child" }.mapIndexed { index, step ->
            val link = step.getJSONObject("args")
            OwnFamilyEntry.ChildLink("link-$index", formId(link.getString("child")), formId(link.getString("parent")), true)
        }
        // "Married to" is the first holder or an heir; "Surviving spouse" is always an heir.
        val marriages = entries.filter { it.getString("call") == "add_marriage" }.mapIndexed { index, step ->
            val args = step.getJSONObject("args")
            val spouse = args.getString("b")
            assertTrue("the form's spouse picker offers heirs only", spouse != holder)
            OwnFamilyEntry.Marriage(
                "marriage-$index", spouse, people.getValue(spouse).optString("sex"), partner = formId(args.getString("a")),
            )
        }
        assertEquals(entries.size, people.size + links.size + marriages.size + 1)
        return OwnFamilyEntry(
            holder = first.getString("name"), tract = holding.getString("tract_name"),
            share = "${holding.getString("num")}/${holding.getString("den")}",
            death = listOf(span.getString(0), span.getString(1)).distinct().joinToString(" to "),
            heirs = heirs, marriages = marriages, children = links,
        ).elect(first.optString("spouse_election")) // answered last, once the widow is entered
    }

    private fun JSONArray.objects() = List(length()) { getJSONObject(it) }
    private fun JSONArray.strings() = List(length()) { getString(it) }
    private fun JSONObject.fractions() = keys().asSequence().associateWith { getString(it) }
    private fun JSONObject.refusalCodes() = optJSONArray("refused_codes")?.let { codes ->
        List(codes.length()) { codes.getString(it) }
    }.orEmpty()
}
