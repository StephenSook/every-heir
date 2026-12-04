package com.stephensookra.everyheir

import ai.relatedb.Database
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.*
import com.stephensookra.everyheir.engine.*
import java.io.ByteArrayOutputStream
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/**
 * vectors/from-empty.json, run by the phone as a person starts their own family: a copy of the
 * shipped rules-only store opened for writing, then the engine's calls one at a time in the
 * vector's order ([StoreRunner.enter] for the entry calls, then settle and owners). Every step's
 * result equals the Python engine's. The refused step leaves every node and relationship as it
 * was, and every accepted entry call changes them, so the unchanged check can fail.
 */
@RunWith(AndroidJUnit4::class)
class FromEmptyTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val fixtures = instrumentation.context.assets
    private val runner = StoreRunner(app.assets)
    private val queries = StoreQueries(app.assets)

    /**
     * The vector, with every holding's parts quoted first: org.json reads a number past Long as a
     * double and rounds it, so the parts are read as the text the engine wrote.
     */
    private fun vector(path: String = "vectors/from-empty.json"): JSONObject {
        val raw = fixtures.open(path).bufferedReader().use { it.readText() }
        val quoted = Regex(""""(num|den)": (-?[0-9]+)""").replace(raw) { """"${it.groupValues[1]}": "${it.groupValues[2]}"""" }
        assertNotEquals("the vector has no holding parts to read as text", raw, quoted)
        return JSONObject(quoted)
    }

    /** The entry steps the vector accepts before its first read: the family as entered. */
    private fun acceptedEntries(steps: List<JSONObject>): List<JSONObject> =
        steps.takeWhile { it.text("call").startsWith("add_") }.filter { !it.getJSONObject("expect").has("refused") }

    private fun withRulesOnlyCopy(body: (Database) -> Unit) {
        val directory = java.nio.file.Files.createTempDirectory(app.cacheDir.toPath(), "from-empty-").toFile()
        try {
            BundledStore.openVerified(app.assets, directory.resolve("own-family.rl"), store = BundledStore.Store.RulesOnly)
                .use(body)
        } finally {
            directory.deleteRecursively()
        }
    }

    /** Every node and relationship the store holds, read with the store-comparison statements. */
    private fun state(db: Database): List<Row> = db.connect().use { conn ->
        queries.run(conn, "store_nodes") + queries.run(conn, "store_relationships")
    }

    private fun JSONObject.text(key: String): String = getString(key)
    private fun JSONObject.optional(key: String): String? = if (isNull(key)) null else getString(key)
    private fun JSONObject.day(key: String): CivilDate? = optional(key)?.let { requireNotNull(civilDate(it)) }
    private fun JSONObject.range(key: String): Edit.DateRange? = if (isNull(key)) null else {
        val pair = getJSONArray(key)
        check(pair.length() == 2)
        Edit.DateRange(requireNotNull(civilDate(pair.getString(0))), requireNotNull(civilDate(pair.getString(1))))
    }
    private fun JSONObject.fractions(): Map<String, String> = keys().asSequence().associateWith { getString(it) }
    private fun JSONArray.objects(): List<JSONObject> = List(length()) { getJSONObject(it) }

    private fun JSONObject.entry(): StoreRunner.Entry? {
        val a = getJSONObject("args")
        return when (text("call")) {
            "add_person" -> StoreRunner.Entry.Person(
                Edit.Person(
                    a.text("id"), a.text("name"), a.range("born"), a.range("died"), a.day("alive_on"),
                    a.optional("sex"), a.optional("spouse_election"),
                ),
            )
            "add_holding" -> StoreRunner.Entry.Holding(
                Edit.Holding(a.text("person"), a.text("tract"), a.text("tract_name"), a.text("num"), a.text("den")),
            )
            "add_marriage" -> StoreRunner.Entry.Marriage(a.text("a"), a.text("b"))
            "add_child" -> StoreRunner.Entry.Child(a.text("child"), a.text("parent"))
            else -> null
        }
    }

    @Test
    fun theRulesOnlyStoreIsShippedAndVerified() {
        val manifest = app.assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        val rulesOnly = BundledStore.pinnedDigest(manifest, BundledStore.Store.RulesOnly)
        assertNotEquals(BundledStore.pinnedDigest(manifest), rulesOnly)
        val bytes = app.assets.open("data/rules-only.rl").use { it.readBytes() }
        assertEquals(rulesOnly, java.security.MessageDigest.getInstance("SHA-256").digest(bytes).hex())
    }

    @Test
    fun anOverlappingDeathDateStopsTheLandAndWorksheet() = withRulesOnlyCopy { db ->
        // Test fixture. Three siblings inherited before their death ranges began.
        val tract = "tract"
        fun day(value: String) = requireNotNull(civilDate(value))
        val firstDeath = day("2001-03-01")
        val entries = mutableListOf<StoreRunner.Entry>(
            StoreRunner.Entry.Person(Edit.Person("first", "First holder", died = Edit.DateRange(firstDeath, firstDeath))),
            StoreRunner.Entry.Holding(Edit.Holding("first", tract, "Test tract", "1", "1")),
        )
        for ((id, name, range) in listOf(
            Triple("early", "Early child", day("2005-02-01") to day("2005-06-01")),
            Triple("late", "Late child", day("2005-04-01") to day("2005-12-31")),
            Triple("later", "Later child", day("2005-05-01") to day("2006-01-31")),
        )) {
            val heir = "$id-heir"
            entries += listOf(
                StoreRunner.Entry.Person(Edit.Person(id, name, died = Edit.DateRange(range.first, range.second))),
                StoreRunner.Entry.Person(Edit.Person(heir, "Child of $name", aliveOn = day("2010-01-01"))),
                StoreRunner.Entry.Child(id, "first"),
                StoreRunner.Entry.Child(heir, id),
            )
        }
        for (entry in entries) assertNull(runner.enter(db, entry))
        val deaths = runner.settleAll(db, tract)
        assertEquals(4, deaths.size)
        assertTrue(deaths.all { it.outcome is Outcome.Ok })
        val snapshot = FamilyStore(app.assets, app.cacheDir).use { store ->
            db.connect().use { store.read(it, "1.5.0", "test fixture", canUndo = false) }
        }
        val overlap = snapshot.days.single { it.moment.id == "early" }
        assertEquals(day("2005-06-01"), overlap.day)
        val refusal = requireNotNull(overlap.asOfRefusal)
        val ranges = listOf(
            "Late child died between April 1, 2005 and December 31, 2005.",
            "Later child died between May 1, 2005 and January 31, 2006.",
        )
        assertEquals(ranges, refusal.ranges)
        assertEquals("as_of_unclear", refusal.stop.code)
        assertTrue(overlap.holdings.isEmpty())
        val text = worksheetText(snapshot, overlap, "2026-12-03")
        val block = ranges + listOf(refusal.stop.code, refusal.stop.reason, refusal.stop.fix)
        assertTrue(text.contains(block.joinToString("\n")))
        assertFalse(text.contains("\nOWNERS\n"))
        assertFalse(Regex("""\b\d+/\d+\b""").containsMatchIn(text))
        val pdf = ByteArrayOutputStream().apply { WorksheetPdf(app, text).writeTo(this) }
        assertEquals("%PDF-", pdf.toByteArray().take(5).toByteArray().decodeToString())

        val last = snapshot.days.last()
        assertEquals(day("2006-01-31"), last.day)
        assertNull(last.asOfRefusal)
        assertEquals(setOf("early-heir", "late-heir", "later-heir"), last.holdings.map { it.owner.id }.toSet())
    }

    @Test
    fun childWhoseDeathRangeStartsFirstSettlesAfterInheriting() = withRulesOnlyCopy { db ->
        val vector = vector("vectors/own-family-vectors.json")
            .getJSONObject("cases").getJSONObject("child_range_starts_first")
        val entries = vector.getJSONArray("entries").objects().map { requireNotNull(it.entry()) }
        val tract = entries.filterIsInstance<StoreRunner.Entry.Holding>().single().holding.tract
        for (entry in entries) {
            val reason = runner.enter(db, entry)
            assertNull("$entry: ${reason?.message}", reason)
        }

        // The child's death waits until the parent passes on a share. Skipping it leaves only the parent's plan.
        val deaths = runner.settleAll(db, tract)
        val settled = vector.getJSONArray("settled").objects()
        assertEquals(settled.map { it.text("person") }, deaths.map { it.person })
        for ((expected, death) in settled.zip(deaths)) {
            val plan = (death.outcome as? Outcome.Ok)?.value
                ?: throw AssertionError("${death.person}: ${death.outcome}")
            assertEquals(death.person, expected.text("era"), plan.eraId)
            assertEquals(
                death.person, expected.getJSONObject("shares").fractions(),
                plan.shares.associate { it.heir to it.share.toString() },
            )
        }

        val owners = vector.getJSONObject("owners")
        val unclear = vector.getJSONObject("unclear")
        val people = entries.filterIsInstance<StoreRunner.Entry.Person>().associate { it.person.id to it.person }
        FamilyStore(app.assets, app.cacheDir).use { store ->
            db.connect().use { conn ->
                for (date in owners.keys()) {
                    val actual = runner.owners(conn, tract, requireNotNull(civilDate(date)))
                    assertEquals(
                        date, owners.getJSONObject(date).fractions(), actual.associate { it.id to "${it.num}/${it.den}" },
                    )
                }
                for (date in unclear.keys()) {
                    val moment = DeathMoment("as-of", "As of", null, requireNotNull(civilDate(date)))
                    val land = store.read(
                        conn, "1.5.0", "test fixture", canUndo = false, deaths = listOf(moment),
                    ).days.single()
                    val refusal = requireNotNull(land.asOfRefusal) { "$date: no as_of_unclear refusal" }
                    val ids = unclear.getJSONArray(date)
                    val ranges = List(ids.length()) { index ->
                        val person = people.getValue(ids.getString(index))
                        val range = requireNotNull(person.died)
                        deathSentence(person.name, range.from, range.to)
                    }
                    assertEquals(date, "as_of_unclear", refusal.stop.code)
                    assertEquals(date, ranges, refusal.ranges)
                    assertTrue(date, land.holdings.isEmpty())
                }
            }
        }
    }

    @Test
    fun spouseBornAfterTheDeathIsRefusedByNameAndDate() = withRulesOnlyCopy { db ->
        // No phone screen takes a spouse's birth date, so the vector's calls are entered below the form.
        val vector = vector("vectors/own-family-vectors.json").getJSONObject("cases").getJSONObject("spouse_born_after")
        val entries = vector.getJSONArray("entries").objects().map { requireNotNull(it.entry()) }
        val tract = entries.filterIsInstance<StoreRunner.Entry.Holding>().single().holding.tract
        for (entry in entries) {
            val reason = runner.enter(db, entry)
            assertNull("$entry: ${reason?.message}", reason)
        }

        val deaths = runner.settleAll(db, tract)
        val expected = vector.getJSONArray("settled").objects()
        assertEquals(expected.map { it.text("person") }, deaths.map { it.person })
        for ((want, death) in expected.zip(deaths)) {
            if (want.has("refused_codes")) {
                val refused = death.outcome as? Outcome.Refused ?: throw AssertionError("${death.person}: ${death.outcome}")
                val codes = want.getJSONArray("refused_codes")
                assertEquals(death.person, List(codes.length()) { codes.getString(it) }, refused.reasons.map { it.code })
                // The engine's sentence for this vector (Graph.settle on the same calls). The date comes
                // from the spouses read's born_from, so a row that drops it would say "on None".
                assertEquals(
                    listOf("spouse of a was born on 2011-01-01, after child a died"), refused.reasons.map { it.message },
                )
            } else {
                val plan = (death.outcome as? Outcome.Ok)?.value ?: throw AssertionError("${death.person}: ${death.outcome}")
                assertEquals(death.person, want.text("era"), plan.eraId)
                assertEquals(
                    death.person, want.getJSONObject("shares").fractions(),
                    plan.shares.associate { it.heir to it.share.toString() },
                )
            }
        }
        assertTrue("the refused death is compared", expected.any { it.has("refused_codes") })

        val owners = vector.getJSONObject("owners")
        db.connect().use { conn ->
            for (date in owners.keys()) {
                val actual = runner.owners(conn, tract, requireNotNull(civilDate(date)))
                assertEquals(date, owners.getJSONObject(date).fractions(), actual.associate { it.id to "${it.num}/${it.den}" })
            }
        }
    }

    @Test
    fun everyFromEmptyStepMatchesTheEngine() {
        val vector = vector()
        assertEquals("test fixture, not evidence", vector.text("label"))
        assertEquals("data/rules-only.rl", vector.text("store"))
        assertEquals("release", vector.text("mode"))
        assertEquals("1.5.0", vector.text("relate_version"))
        val steps = vector.getJSONArray("steps").objects()
        assertEquals(26, steps.size)
        assertTrue(
            "the part past Long was not read exactly",
            steps.any { it.getJSONObject("args").optString("den") == "9223372036854775808" },
        )
        val counts = mutableMapOf<String, Int>()
        withRulesOnlyCopy { db ->
            val empty = state(db)
            assertTrue("the rules-only store holds the rules", empty.isNotEmpty())
            assertFalse("it holds no person", empty.any { "Person" in (it["labels"] as? List<*>).orEmpty() })
            for ((index, step) in steps.withIndex()) {
                val call = step.text("call")
                val label = "step $index $call"
                counts.merge(call, 1, Int::plus)
                val expect = step.getJSONObject("expect")
                val entry = step.entry()
                if (entry != null) {
                    val before = state(db)
                    val reason = runner.enter(db, entry)
                    val after = state(db)
                    if (expect.has("refused")) {
                        assertEquals(label, expect.text("refused"), reason?.code)
                        assertTrue(label, expect.getBoolean("unchanged"))
                        assertEquals("$label: a refused call changed the store", before, after)
                    } else {
                        assertTrue(label, expect.getBoolean("ok"))
                        assertNull("$label: ${reason?.message}", reason)
                        assertNotEquals("$label: an accepted call wrote nothing", before, after)
                    }
                    continue
                }
                val args = step.getJSONObject("args")
                when (call) {
                    "settle" -> {
                        val outcome = runner.settle(db, args.text("decedent"))
                        val plan = (outcome as? Outcome.Ok)?.value ?: return@withRulesOnlyCopy fail("$label: $outcome")
                        assertEquals(label, expect.text("era"), plan.eraId)
                        assertEquals(
                            label, expect.getJSONObject("shares").fractions(),
                            plan.shares.associate { it.heir to it.share.toString() },
                        )
                    }
                    "settle_all" -> {
                        // The engine settles every death holding a share in cypher/deaths.cypher's
                        // order; the phone's settleAll does it for one tract, so it runs for each
                        // tract entered, until one stops.
                        val tracts = steps.filter {
                            it.text("call") == "add_holding" && !it.getJSONObject("expect").has("refused")
                        }.map { it.getJSONObject("args").text("tract") }
                        val deaths = mutableListOf<StoreRunner.Death>()
                        for (tract in tracts) {
                            deaths += runner.settleAll(db, tract)
                            if (deaths.lastOrNull()?.outcome is Outcome.Refused) break
                        }
                        val settled = deaths.mapNotNull { death ->
                            (death.outcome as? Outcome.Ok)?.value?.let { plan ->
                                listOf(death.person, plan.eraId, plan.shares.associate { it.heir to it.share.toString() })
                            }
                        }
                        val expected = expect.getJSONArray("settled").objects().map {
                            listOf(it.text("person"), it.text("era"), it.getJSONObject("shares").fractions())
                        }
                        assertEquals(label, expected, settled)
                        val stopped = deaths.lastOrNull()?.takeIf { it.outcome is Outcome.Refused }
                        assertEquals(label, expect.optional("death"), stopped?.person)
                        assertEquals(
                            label, expect.optJSONArray("refused_codes")?.let { a -> List(a.length()) { a.getString(it) } },
                            (stopped?.outcome as? Outcome.Refused)?.reasons?.map { it.code },
                        )
                    }
                    "holdings" -> {
                        val owners = db.connect().use { conn ->
                            runner.owners(conn, args.text("tract"), requireNotNull(civilDate(args.text("as_of"))))
                        }
                        assertEquals(label, expect.getJSONObject("owners").fractions(), owners.associate { it.id to "${it.num}/${it.den}" })
                    }
                    else -> fail("$label: a call the test does not know")
                }
            }
        }
        assertEquals(
            mapOf(
                "add_person" to 9, "add_holding" to 4, "add_marriage" to 2, "add_child" to 6, "holdings" to 3,
                "settle" to 1, "settle_all" to 1,
            ),
            counts,
        )
        assertEquals(
            listOf("bad_value", "unknown_person", "married_in_line"),
            steps.mapNotNull { it.getJSONObject("expect").optString("refused").ifEmpty { null } },
        )
    }

    /** After a death settles, the facts are frozen: every entry call is refused and writes nothing. */
    @Test
    fun entryAfterASettledDeathIsRefused() {
        val steps = vector().getJSONArray("steps").objects()
        withRulesOnlyCopy { db ->
            val entries = acceptedEntries(steps)
            assertEquals(18, entries.size)
            for (step in entries) {
                val reason = runner.enter(db, requireNotNull(step.entry()))
                assertNull("${step.text("call")}: ${reason?.message}", reason)
            }
            assertTrue(runner.settle(db, "x") is Outcome.Ok)
            val before = state(db)
            val late = listOf(
                StoreRunner.Entry.Person(Edit.Person("c5", "child 5", aliveOn = civilDate("2015-01-01"))),
                StoreRunner.Entry.Child("g1", "c1"),
                StoreRunner.Entry.Marriage("c1", "g1"),
                StoreRunner.Entry.Holding(Edit.Holding("s", "other", "the other place", "1", "2")),
            )
            for (entry in late) {
                val reason = runner.enter(db, entry)
                assertEquals("$entry", "facts_frozen", reason?.code)
                assertEquals("a death is already settled; enter the change in a new graph and replay", reason?.message)
            }
            assertEquals(before, state(db))
        }
    }
}
