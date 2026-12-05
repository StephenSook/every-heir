package com.stephensookra.everyheir

import ai.relatedb.Database
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.core.*
import com.stephensookra.everyheir.engine.*
import java.io.File
import java.security.MessageDigest
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class StoreParityTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val fixtures = instrumentation.context.assets
    private val runner = StoreRunner(app.assets)
    private val queries = StoreQueries(app.assets)
    private val refusalCopy by lazy { RefusalCopy.load(app.assets) }

    private fun fixture(path: String): JSONObject =
        fixtures.open(path).bufferedReader().use { JSONObject(it.readText()) }

    private fun withStore(body: (Database) -> Unit) {
        val directory = java.nio.file.Files.createTempDirectory(app.cacheDir.toPath(), "parity-").toFile()
        try {
            val file = directory.resolve("every-heir.rl")
            BundledStore.openVerified(app.assets, file).use(body)
        } finally {
            directory.deleteRecursively()
        }
    }

    @Test
    fun reedOwnershipStopsInsideTheDeathRange() = withStore { db ->
        val dates = listOf("1919-12-31", "1920-01-01", "1920-06-01", "1920-12-31")
        val moments = dates.map { date ->
            DeathMoment("rachel-norman-reed", "Rachel Norman Reed", civilDate("1920-01-01"), requireNotNull(civilDate(date)))
        }
        val snapshot = FamilyStore(app.assets, app.cacheDir).use { store ->
            db.connect().use { store.read(it, "1.5.0", "test read", canUndo = false, deaths = moments) }
        }
        assertEquals(dates, snapshot.days.map { it.day.toString() })
        // The card's words are the bundled catalogue row, so a missing row fails here.
        val copy = requireNotNull(RefusalCopy.load(app.assets)["as_of_unclear"]) { "the catalogue has no as_of_unclear row" }
        assertTrue(copy.reason.isNotEmpty() && copy.fix.isNotEmpty())
        for (land in snapshot.days.subList(1, 3)) {
            assertTrue(land.holdings.isEmpty())
            val refusal = requireNotNull(land.asOfRefusal)
            assertEquals(listOf("Rachel Norman Reed died between January 1, 1920 and December 31, 1920."), refusal.ranges)
            assertEquals("as_of_unclear", refusal.stop.code)
            assertEquals(copy.reason, refusal.stop.reason)
            assertEquals(copy.fix, refusal.stop.fix)
        }
        for (land in listOf(snapshot.days.first(), snapshot.days.last())) {
            assertNull(land.asOfRefusal)
            assertTrue(land.holdings.isNotEmpty())
        }
    }

    @Test
    fun everyExportMatchesTheVerifiedStore() {
        val names = requireNotNull(fixtures.list("export")).sorted()
        assertEquals(9, names.size)
        compareExports(names.map { fixture("export/$it") }, "committed")
    }

    @Test
    fun everySeededVectorMatchesTheVerifiedStore() {
        val corpus = fixture("vectors/random.json")
        val vectors = corpus.objects("vectors")
        assertEquals(corpus.getInt("count"), vectors.size)
        assertEquals(500, vectors.size)
        assertTrue(vectors.all { it.text("set") == "test-vector" })
        compareExports(vectors, "seeded")
    }

    @Test
    fun everyRemoteHeirsVectorMatchesTheVerifiedStore() {
        val corpus = fixture("vectors/remote-heirs.json")
        val vectors = corpus.objects("vectors")
        assertEquals(corpus.getInt("count"), vectors.size)
        // The file's own count, checked above, and never fewer than the 35 families of #108, so an
        // added family cannot leave this test stale and an empty read cannot pass.
        assertTrue("remote-heirs.json holds ${vectors.size} families", vectors.size >= 35)
        assertTrue(vectors.all { it.text("set") == "test-vector" })
        compareExports(vectors, "remote heirs")
        // Every class of the nearest-degree rule settles at least one family.
        val quotes = vectors.flatMap { it.objects("deaths") }.flatMap { it.objects("shares") }.map { it.text("quote_id") }.toSet()
        for (quote in listOf(
            Degree.parentsQuote, Degree.siblingsQuote, Degree.niecesAndNephewsQuote, Degree.grandparentsQuote,
            Degree.unclesAndAuntsQuote, Degree.firstCousinsQuote, Degree.remoteDegreesQuote,
        )) {
            assertTrue("no family settled under $quote", quote in quotes)
        }
    }

    private fun compareExports(exports: List<JSONObject>, label: String) {
        var settled = 0
        var dated = 0
        var owners = 0
        for (export in exports) {
            val id = export.text("family_id")
            withStore { db ->
                val facts = export.getJSONObject("facts")
                val people = facts.objects("people")
                val ids = people.map { it.text("id") }
                db.connect().use { conn ->
                    transact(conn, { true }) {
                        val present = queries.run(conn, "count_people", mapOf("ids" to ids)).single().integer("n")
                        if (present == ids.size.toLong()) queries.run(conn, "clear_derived")
                        else {
                            assertEquals("$id: only part of the family is in the store", 0L, present)
                            enterExport(conn, facts)
                        }
                    }
                }
                val want = export.objects("deaths").map { it.expectedDeath() }
                val got = runner.replay(db, want.map { it.id }).map { it.recorded() }
                assertEquals("$id: deaths", want, got)
                got.flatMap { it.codes }.forEach { assertDocumented(it) }
                settled += got.count { it.settled }

                val days = people.associate { it.text("id") to it.day("died_to") }
                val tracts = facts.objects("tracts").map { it.text("id") }
                val expected = export.getJSONObject("expected")
                val actual = linkedMapOf<String, List<Holding>>()
                db.connect().use { conn ->
                    val cited = got.flatMap { death ->
                        death.shares.map { mapOf("era" to checkNotNull(death.era), "quote" to it.quote) }
                    }.distinct()
                    val fields = listOf("era", "id", "cite", "text", "reading_text", "url")
                    val expectedQuotes = export.objects("quotes").map { quote -> fields.map(quote::text) }
                    assertEquals("$id: unique quote keys", cited.size, expectedQuotes.size)
                    val actualQuotes = queries.run(conn, "quotes_cited", mapOf("cited" to cited))
                        .map { quote -> fields.map(quote::text) }
                    assertEquals("$id: quotes", expectedQuotes, actualQuotes)
                    for (death in got.takeWhile { it.settled }) {
                        val day = requireNotNull(days.getValue(death.id))
                        actual[day.toString()] = tracts.flatMap { tract ->
                            runner.owners(conn, tract, day).map { it.holding(tract) }
                        }
                    }
                }
                assertEquals("$id: holding dates", expected.keys().asSequence().toSet(), actual.keys)
                for ((date, holdings) in actual) {
                    val wantHoldings = expected.objects(date).map { it.expectedHolding() }
                    assertEquals("$id: holdings on $date", wantHoldings, holdings)
                    owners += holdings.size
                }
                dated += actual.size
            }
        }
        assertTrue(settled > 0 && dated > 0 && owners > 0)
        println("$label parity: ${exports.size} families, $settled settled deaths, $dated holding dates, $owners owner rows")
    }

    private fun enterExport(conn: Database.Connection, facts: JSONObject) {
        for (p in facts.objects("people")) {
            val params = listOf(
                "id", "name", "born_from", "born_to", "died_from", "died_to", "alive_on", "sex", "spouse_election",
            ).associateWith { p.optionalText(it) }
            queries.run(conn, "add_person", params)
        }
        for (link in facts.objects("child_of")) {
            queries.run(conn, "add_child", mapOf("child" to link.text("child"), "parent" to link.text("parent")))
        }
        for ((key, statement) in listOf("married" to "add_marriage", "died_with" to "add_simultaneous_death")) {
            for (pair in facts.objects(key)) queries.run(conn, statement, pairParams(pair.text("a"), pair.text("b")))
        }

        val names = facts.objects("tracts").associate { it.text("id") to it.text("name") }
        for (held in facts.objects("held")) {
            val tract = held.text("tract")
            val num = Rational.wireInteger(held.text("num")).longValueExact()
            val den = Rational.wireInteger(held.text("den")).longValueExact()
            queries.run(conn, "add_holding", mapOf(
                "person" to held.text("person"), "tract" to tract, "tract_name" to names.getValue(tract),
                "num" to num, "den" to den,
            ))
        }
    }

    @Test
    fun everyEditMatchesAndRefusedWritesRollBack() {
        val court = fixture("export/reed-v-norman.json")
        val courtIds = court.getJSONObject("facts").objects("people").map { it.text("id") }.toSet()
        val courtShares = court.objects("deaths").map { it.expectedDeath() }.filter { it.settled }
            .associate { it.id to it.shares.associate { share -> share.heir to "${share.num}/${share.den}" } }
        val vectors = fixture("vectors/edits.json")
        val families = vectors.objects("vectors")
        assertTrue(courtShares.isNotEmpty() && families.isNotEmpty())
        var commits = 0
        var refusals = 0
        val kinds = mutableSetOf<String>()
        for (family in families) {
            val label = family.text("id")
            val people = family.objects("people").map { it.person() }
            val ids = people.map { it.id }.toMutableSet()
            assertTrue(label, ids.intersect(courtIds).isEmpty())
            withStore { db ->
                db.connect().use { conn ->
                    enterEditFamily(conn, family)
                }
                for (step in family.objects("settle")) {
                    val person = step.text("death")
                    assertEquals("$label/$person", step.getBoolean("settles"), runner.settle(db, person) is Outcome.Ok)
                }
                for ((index, step) in family.objects("edits").withIndex()) {
                    val changeJson = step.getJSONObject("change")
                    val change = changeJson.change()
                    kinds += changeJson.text("kind")
                    val want = step.getJSONObject("expect")
                    val before = snapshot(db)
                    val got = runner.edit(db, change)
                    val context = "$label edit ${index + 1}: ${got.result}"
                    assertEquals(context, want.getBoolean("committed"), got.result.committed)
                    if (got.result.committed) {
                        commits++
                        if (change is Edit.Change.AddPerson) ids += change.person.id
                        val shares = got.settled.associate { plan ->
                            plan.decedent to plan.shares.associate { it.heir to it.share.toString() }
                        }
                        assertEquals(context, want.getJSONObject("settled").sharesByPerson(), shares.filterKeys { it in ids })
                        assertEquals(context, courtShares, shares.filterKeys { it in courtIds })
                        assertEquals(context, got.settled.map { it.decedent }, got.result.replayed)
                        assertEquals(context, want.strings("unsettled"), got.result.unsettled.filter { it in ids })
                        assertTrue(context, got.result.unsettled.all { it in ids || (it in courtIds && it !in courtShares) })
                        assertNotEquals(context, before, snapshot(db))
                    } else {
                        refusals++
                        assertEquals(context, want.strings("codes"), got.result.codes)
                        assertEquals(context, want.optionalText("death"), got.result.death)
                        assertTrue(context, got.settled.isEmpty())
                        got.result.codes.forEach { assertDocumented(it) }
                        assertEquals("$context: store after rollback", before, snapshot(db))
                    }
                }
            }
        }
        assertEquals(families.sumOf { it.objects("edits").size }, commits + refusals)
        assertTrue(commits > 0 && refusals > 0)
        assertTrue(vectors.strings("change_kinds").containsAll(kinds))
        assertTrue(kinds.containsAll(listOf("add_person", "add_child", "move_dates")))
        println("Store edit parity: ${families.size} families, $commits committed, $refusals refused")
    }

    @Test
    fun marriageToAnAncestorRefusesInBothDirections() = withStore { db ->
        enterLineFamily(db, """"children": [["line-child", "line-parent"], ["line-parent", "line-ancestor"]]""")
        val line = "'line-child' is a child of 'line-parent', and 'line-parent' is a child of 'line-ancestor'"
        assertLineRefusal(db, Edit.Change.AddMarriage("line-child", "line-ancestor"),
            "'line-child' and 'line-ancestor' are in one line of descent: $line")
        assertLineRefusal(db, Edit.Change.AddMarriage("line-ancestor", "line-child"),
            "'line-ancestor' and 'line-child' are in one line of descent: $line")
    }

    @Test
    fun childLinkThatMakesSpousesAncestorAndDescendantRefuses() = withStore { db ->
        enterLineFamily(db, """
            "children": [["line-child", "line-parent"]],
            "marriages": [["line-ancestor", "line-child"]]
        """)
        assertLineRefusal(db, Edit.Change.AddChild("line-parent", "line-ancestor"),
            "linking 'line-parent' to 'line-ancestor' would put a married couple in one line: " +
                "'line-child' is a child of 'line-parent', and 'line-parent' would be a child of 'line-ancestor'")
    }

    @Test
    fun firstCousinMarriageCommitsAndSettles() = withStore { db ->
        val family = JSONObject("""
            {"people": [
                {"id": "cousin-grandparent", "name": "grandparent"},
                {"id": "cousin-parent-a", "name": "first parent"},
                {"id": "cousin-parent-b", "name": "second parent"},
                {"id": "cousin-a", "name": "decedent", "died": ["2010-05-01", "2010-05-01"], "sex": "M"},
                {"id": "cousin-b", "name": "spouse", "alive_on": "2016-01-01", "sex": "F"},
                {"id": "cousin-child", "name": "child", "alive_on": "2016-01-01"}
            ], "children": [
                ["cousin-parent-a", "cousin-grandparent"], ["cousin-parent-b", "cousin-grandparent"],
                ["cousin-a", "cousin-parent-a"], ["cousin-b", "cousin-parent-b"],
                ["cousin-child", "cousin-a"], ["cousin-child", "cousin-b"]
            ]}
        """.trimIndent())
        db.connect().use { enterEditFamily(it, family) }
        val edit = runner.edit(db, Edit.Change.AddMarriage("cousin-a", "cousin-b"))
        assertTrue(edit.result.toString(), edit.result.committed)
        val settled = runner.settle(db, "cousin-a")
        assertTrue(settled.toString(), settled is Outcome.Ok)
        val shares = (settled as Outcome.Ok).value.shares.associate { it.heir to it.share.toString() }
        assertEquals(mapOf("cousin-b" to "1/2", "cousin-child" to "1/2"), shares)
    }

    private fun enterLineFamily(db: Database, links: String) {
        val family = JSONObject("""
            {"people": [
                {"id": "line-ancestor", "name": "ancestor"},
                {"id": "line-parent", "name": "parent"},
                {"id": "line-child", "name": "child"}
            ], $links}
        """.trimIndent())
        db.connect().use { enterEditFamily(it, family) }
    }

    private fun assertLineRefusal(db: Database, change: Edit.Change, message: String) {
        fun graph() = db.connect().use { conn ->
            listOf("store_nodes", "store_relationships").map { statement ->
                queries.run(conn, statement).groupingBy { it }.eachCount()
            }
        }
        val before = graph()
        val actual = runner.edit(db, change)
        assertEquals(Edit.Result(false, listOf("married_in_line"), message, null, emptyList(), emptyList()), actual.result)
        assertTrue(actual.settled.isEmpty())
        assertEquals("The graph after the refusal", before, graph())
    }

    @Test
    fun bundledRefusalCatalogHasThePinnedStopCopy() {
        // A definite No adds child_not_eligible to the entry refusals. A spouse born after the death
        // adds spouse_born_after to the settle refusals.
        assertEquals(53, refusalCopy.size)
        assertEquals(RefusalCopy(
            "A spouse's recorded birth comes after this person died, so they can't have been married at the death." +
                " The engine does not settle it.",
            "Check the spouse's birth date and the marriage.",
        ), refusalCopy.getValue("spouse_born_after"))
        assertEquals(RefusalCopy(
            "This person isn't confirmed as able to inherit from this parent.",
            "Link them only if they're a birth child of this parent, not adopted out, not born outside the" +
                " marriage without proof, and not the parent's killer. The engine can't check these facts, so" +
                " it doesn't work out shares through this link.",
        ), refusalCopy.getValue("inheritance_unconfirmed"))
        assertEquals(RefusalCopy(
            "You answered No, so this child isn't counted in the shares.",
            "Remove this child's row to work out the shares without them, or answer Yes if they can inherit from this parent.",
        ), refusalCopy.getValue("child_not_eligible"))
        assertEquals(RefusalCopy(
            "This would marry a person to their own ancestor or descendant.",
            "Check the marriage and the parent links in the record.",
        ), refusalCopy.getValue("married_in_line"))
        assertEquals(RefusalCopy(
            "This rule isn't verified yet. Its quotes don't check against their source, or its statute wording hasn't been read.",
            "Nothing you can add changes this. The rule has to check first.",
        ), refusalCopy.getValue("unverified_era"))
    }

    private fun enterEditFamily(conn: Database.Connection, family: JSONObject) {
        transact(conn, { true }) {
            for (p in family.objects("people")) queries.run(conn, "add_person", p.person().params())
            for (link in family.pairs("children")) {
                queries.run(conn, "add_child", mapOf("child" to link.text(0), "parent" to link.text(1)))
            }
            for ((field, statement) in listOf("marriages" to "add_marriage", "simultaneous" to "add_simultaneous_death")) {
                for (pair in family.pairs(field)) queries.run(conn, statement, pairParams(pair.text(0), pair.text(1)))
            }
        }
    }

    @Test
    fun recordedEditDecisionsAlsoMatchInRealTransactions() {
        val original = fixture("vectors/edits.json").objects("vectors")
        val extra = fixtures.open("vectors/edit-facts.json").bufferedReader().use {
            JSONArray(it.readText()).items().map { family -> family as JSONObject }
        }
        val cases = fixture("vectors/edit-vectors.json").objects("edits").groupBy { it.text("family") }
        val families = (original + extra).associateBy { it.text("id") }
        assertEquals(cases.keys, families.keys)
        val courtIds = fixture("export/reed-v-norman.json").getJSONObject("facts")
            .objects("people").map { it.text("id") }.toSet()
        var compared = 0
        for ((name, family) in families) {
            val edits = cases.getValue(name)
            withStore { db ->
                val ids = family.objects("people").map { it.text("id") }.toMutableSet()
                assertTrue(name, ids.intersect(courtIds).isEmpty())
                db.connect().use { enterEditFamily(it, family) }
                val start = edits.first().objects("reads").first()
                assertEquals("deaths", start.text("read"))
                val wasSettled = start.objects("rows").associate { it.text("id") to it.getBoolean("settled") }
                for (step in family.objects("settle")) {
                    val id = step.text("death")
                    assertEquals("$name/$id", wasSettled.getValue(id), runner.settle(db, id) is Outcome.Ok)
                }
                for ((index, case) in edits.withIndex()) {
                    val label = "$name #$index"
                    val change = case.getJSONObject("change").change()
                    val want = case.getJSONObject("result")
                    val before = snapshot(db)
                    val got = runner.edit(db, change)
                    if (got.result.committed && change is Edit.Change.AddPerson) ids += change.person.id
                    val ownResult = got.result.copy(
                        replayed = got.result.replayed.filter { it in ids },
                        unsettled = got.result.unsettled.filter { it in ids },
                    )
                    assertEquals(label, Edit.Result(
                        want.getBoolean("committed"), want.strings("codes"), want.text("message"),
                        want.optionalText("death"), want.strings("replayed"), want.strings("unsettled"),
                    ), ownResult)
                    if (!got.result.committed) assertEquals("$label: store after rollback", before, snapshot(db))
                    compared++
                }
            }
        }
        assertEquals(cases.values.sumOf { it.size }, compared)
        assertTrue(compared > 0)
        println("Recorded store edit parity: $compared decisions across ${families.size} families")
    }

    @Test
    fun sharedStatementsAreBundledByteForByte() {
        val digests = fixtures.open("cypher.sha256").bufferedReader().use { it.readLines() }
        val expected = digests.associate { line ->
            val (digest, name) = line.split("  ", limit = 2)
            name to digest
        }
        assertTrue(expected.isNotEmpty())
        assertEquals(digests.size, expected.size)
        assertEquals(expected.keys, requireNotNull(app.assets.list("cypher")).toSet())
        val sha256 = MessageDigest.getInstance("SHA-256")
        for ((name, digest) in expected) {
            val actual = app.assets.open("cypher/$name").use { sha256.digest(it.readBytes()).hex() }
            assertEquals(name, digest, actual)
        }
        println("Bundled statements: ${expected.size} digests")
    }

    @Test
    fun verifiedReadOnlyStoreKeepsItsDigestAndMatchesTheCourtExport() {
        val export = fixture("export/reed-v-norman.json")
        val expected = export.getJSONObject("expected")
        val manifest = app.assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        val pinned = BundledStore.pinnedDigest(manifest)
        assertEquals("30b44884df2b4b47b2ed5e858e7ebb68f8c80d62a5ba4f0526c4ea3e5bc22e70", pinned)
        val directory = java.nio.file.Files.createTempDirectory(app.cacheDir.toPath(), "readonly-").toFile()
        try {
            val file = directory.resolve("every-heir.rl")
            val digester = MessageDigest.getInstance("SHA-256")
            val tracts = export.getJSONObject("facts").objects("tracts").map { it.text("id") }
            BundledStore.openVerified(app.assets, file, readOnly = true).use { db ->
                db.connect().use { conn ->
                    assertEquals(100, queries.run(conn, "store_constraints").size)
                    assertTrue(expected.keys().hasNext())
                    for (date in expected.keys()) {
                        val holdings = tracts.flatMap { tract ->
                            runner.owners(conn, tract, requireNotNull(civilDate(date))).map { it.holding(tract) }
                        }
                        assertEquals(date, expected.objects(date).map { it.expectedHolding() }, holdings)
                    }
                }
            }
            assertEquals(pinned, digester.digest(file.readBytes()).hex())
        } finally {
            directory.deleteRecursively()
        }
    }

    @Test
    fun aChangedStoreIsRefusedAndItsCopyIsRemoved() {
        val manifest = app.assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        val pinned = BundledStore.pinnedDigest(manifest)
        val changed = app.assets.open("data/every-heir.rl").use { it.readBytes() }
        changed[0] = (changed[0].toInt() xor 1).toByte()
        val directory = java.nio.file.Files.createTempDirectory(app.cacheDir.toPath(), "tampered-").toFile()
        try {
            val file = directory.resolve("every-heir.rl")
            val error = assertThrows(BundledStore.Unverified::class.java) {
                BundledStore.copyVerified(file, pinned) { changed.inputStream() }
            }
            assertEquals("store_not_verified", error.reason.code)
            assertFalse(file.exists())
        } finally {
            directory.deleteRecursively()
        }
    }

    private fun snapshot(db: Database): List<Any> = db.connect().use { conn ->
        val deaths = queries.run(conn, "deaths")
        val totals = deaths.map { queries.run(conn, "sum_shares", mapOf("x" to it.text("id"))) }
        val shares = queries.run(conn, "store_relationships").filter { it["type"] in setOf("PASSED_TO", "SETTLED_UNDER") }
            .sortedWith(compareBy({ it.text("type") }, { it.text("start") }, { it.text("end") }))
        listOf(queries.run(conn, "family"), deaths, totals, shares)
    }

    private fun assertDocumented(code: String) {
        val copy = refusalCopy[code]
        assertNotNull("refusal catalog: $code", copy)
        assertTrue(requireNotNull(copy).reason.isNotBlank() && copy.fix.isNotBlank())
    }

    private fun pairParams(a: String, b: String) = mapOf("a" to a, "b" to b)

    private data class Share(val heir: String, val num: String, val den: String, val quote: String)
    // A settled death's assumption lines; null for a refusal, which the export writes without them.
    private data class Death(
        val id: String, val settled: Boolean, val era: String?, val checked: Boolean,
        val codes: List<String>, val shares: List<Share>, val assumptions: List<String>?,
    )
    private data class Holding(
        val tract: String, val owner: String, val num: String, val den: String,
        val paths: Long, val diedUnsettled: Boolean,
    )

    private fun StoreRunner.Death.recorded(): Death = when (val result = outcome) {
        is Outcome.Ok -> Death(
            person, true, result.value.eraId, result.value.personChecked, emptyList(),
            result.value.shares.map { Share(it.heir, it.share.numText, it.share.denText, it.quote) },
            result.value.assumptions,
        )
        is Outcome.Refused -> Death(person, false, null, false, result.reasons.map { it.code }, emptyList(), null)
    }

    private fun StoreRunner.Owner.holding(tract: String) = Holding(tract, id, num, den, paths, diedUnsettled)

    private fun JSONObject.expectedDeath() = Death(
        text("person"), getBoolean("settled"), optionalText("era"), getBoolean("person_checked"), strings("codes"),
        objects("shares").map { Share(it.text("heir"), it.text("num"), it.text("den"), it.text("quote_id")) },
        if (has("assumptions")) strings("assumptions") else null,
    )

    private fun JSONObject.expectedHolding() = Holding(
        text("tract"), text("owner"), text("num"), text("den"), getLong("paths"), getBoolean("died_unsettled"),
    )

    private fun JSONObject.sharesByPerson(): Map<String, Map<String, String>> = keys().asSequence().associateWith { id ->
        val shares = getJSONObject(id)
        shares.keys().asSequence().associateWith { shares.text(it) }
    }

    private fun JSONObject.change(): Edit.Change = when (val kind = text("kind")) {
        "add_person" -> Edit.Change.AddPerson(person())
        "add_child" -> Edit.Change.AddChild(text("child"), text("parent"))
        "add_marriage" -> Edit.Change.AddMarriage(text("a"), text("b"))
        "move_dates" -> Edit.Change.Move(Edit.MoveDates(
            text("id"), if (has("born")) Edit.Field.Set(range("born")) else Edit.Field.Keep,
            if (has("died")) Edit.Field.Set(range("died")) else Edit.Field.Keep,
            if (has("alive_on")) Edit.Field.Set(day("alive_on")) else Edit.Field.Keep,
        ))
        else -> Edit.Change.Unknown(kind)
    }

    private fun JSONObject.person() = Edit.Person(
        text("id"), text("name"), range("born"), range("died"), day("alive_on"),
        optionalText("sex"), optionalText("spouse_election"),
    )
}

private fun JSONArray.items(): List<Any> = List(length()) { get(it) }
private fun JSONArray.text(index: Int): String = get(index) as String
private fun JSONObject.pairs(key: String): List<JSONArray> =
    optJSONArray(key)?.items()?.map { it as JSONArray }.orEmpty()
private fun JSONObject.objects(key: String): List<JSONObject> = getJSONArray(key).items().map { it as JSONObject }
private fun JSONObject.strings(key: String): List<String> = getJSONArray(key).items().map { it as String }
private fun JSONObject.text(key: String): String = get(key) as String
private fun JSONObject.optionalText(key: String): String? = if (isNull(key)) null else text(key)
private fun JSONObject.day(key: String): CivilDate? = optionalText(key)?.let { requireNotNull(civilDate(it)) }
private fun JSONObject.range(key: String): Edit.DateRange? {
    if (isNull(key)) return null
    val range = getJSONArray(key)
    check(range.length() == 2)
    return Edit.DateRange(requireNotNull(civilDate(range.text(0))), requireNotNull(civilDate(range.text(1))))
}
