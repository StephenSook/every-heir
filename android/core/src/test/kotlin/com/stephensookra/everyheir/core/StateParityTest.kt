package com.stephensookra.everyheir.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The state engine against the shared state vectors (vectors/states.json), the cases the web's
 * state-parity.test.ts checks: each tract's owners and shares, the code that stopped it, and where
 * a vector names them, the statute line behind each share of the last listed death. A missing
 * vector file or rule file fails here; nothing skips.
 */
class StateParityTest {
    private val book = StateRuleBook.parse(
        repo.resolve("web/src/engine/state-checks.json").readText(),
        repo.resolve("data/export/rules-only.json").readText(),
    )
    private val sheets = StateWorksheets(book)
    private val examples: List<JsonObject> =
        Json.parse(repo.resolve("vectors/states.json").readText()).asObject().objects("examples")

    private fun example(id: String) = examples.single { it.text("id") == id }

    /** Each tract as the vectors write it: owners (and statute lines where asked) or the one code that stopped it. */
    private fun actual(example: JsonObject): Map<String, Any> {
        val family = example.obj("family")
        val expected = example.obj("expected")
        val lastDeath = (family["deaths"] as List<*>?)?.lastOrNull()
        val worksheet = sheets.read(StateFamily.fromVector(family), example.text("as_of"))
        return worksheet.tracts.associate { tract ->
            tract.id to when (tract) {
                is StateTract.Stopped -> mapOf("refusals" to tract.stop.codes)
                is StateTract.Shares -> buildMap {
                    put("owners", tract.owners.associate { it.owner to "${it.share.num}/${it.share.den}" })
                    if (expected[tract.id].asObject().containsKey("quote_ids")) {
                        val steps = tract.owners.flatMap { o -> o.lines.flatMap { it.steps } }.filter { it.from == lastDeath }
                        put("quote_ids", steps.associate { it.to to it.statute.id })
                    }
                }
            }
        }
    }

    private fun expected(example: JsonObject): Map<String, Any> = example.obj("expected").mapValues { (_, value) ->
        val result = value.asObject()
        if (result.containsKey("refusal")) {
            mapOf("refusals" to listOf(result.text("refusal")))
        } else {
            buildMap {
                put("owners", result.obj("owners").mapValues { it.value as String })
                if (result.containsKey("quote_ids")) put("quote_ids", result.obj("quote_ids").mapValues { it.value as String })
            }
        }
    }

    @Test
    fun theVectorsCoverEveryState() {
        assertTrue("vectors/states.json holds no examples", examples.size >= 90)
        val states = examples.flatMap { e -> e.obj("family").objects("holdings").map { it.optionalText("state") ?: "GA" } }.toSet()
        assertEquals(States.names.keys.sorted(), states.sorted())
    }

    @Test
    fun everyStateVectorMatches() {
        val failures = examples.mapNotNull { example ->
            val id = example.text("id")
            val want = expected(example)
            val got = try {
                actual(example)
            } catch (error: Exception) {
                return@mapNotNull "$id: threw $error"
            }
            if (got == want) null else "$id:\n  want $want\n  got  $got"
        }
        assertTrue("${failures.size} of ${examples.size} state vectors differ:\n${failures.joinToString("\n")}", failures.isEmpty())
    }

    // The method lines Python adds to the settlement assumptions, in the order it prints them.
    @Test
    fun methodQuotesMatchPython() {
        for ((id, methods) in listOf(
            "tx-branch-representation" to listOf("per-capita", "representation"),
            "sc-branch-representation" to listOf("representation"),
        )) {
            val vector = example(id)
            val family = StateFamily.fromVector(vector.obj("family"))
            val tract = sheets.read(family, vector.text("as_of")).tracts[0] as StateTract.Shares
            assertEquals(id, methods, tract.methodQuotes.map { it.id })
            val before = sheets.read(family, "2025-12-31").tracts[0] as StateTract.Shares
            assertEquals(id, listOf("owner" to Rational.one), before.owners.map { it.owner to it.share })
            assertTrue(id, before.methodQuotes.isEmpty())
        }
    }

    @Test
    fun aFloridaSpouseWhoTakesTheWholeShareHasNoMethodQuotes() {
        val vector = example("ga-fl-shared-child")
        val tracts = sheets.read(StateFamily.fromVector(vector.obj("family")), vector.text("as_of")).tracts
        val fl = tracts.single { it.state == "FL" } as StateTract.Shares
        assertEquals(listOf("spouse" to Rational.one), fl.owners.map { it.owner to it.share })
        assertTrue(fl.methodQuotes.isEmpty())
    }

    @Test
    fun eachShareCarriesItsStatuteLine() {
        val vector = example("ga-fl-shared-child")
        val tracts = sheets.read(StateFamily.fromVector(vector.obj("family")), vector.text("as_of")).tracts
        val ga = tracts.single { it.state == "GA" } as StateTract.Shares
        val fl = tracts.single { it.state == "FL" } as StateTract.Shares
        for (owner in ga.owners + fl.owners) {
            val step = owner.lines.single().steps.single()
            assertTrue(step.statute.readingText.isNotBlank())
            assertTrue(step.statute.url.startsWith("https://"))
        }
        assertEquals("fl-2011/spouse-and-descendants", fl.owners.single().lines.single().steps.single().statute.key)
        assertTrue(ga.owners.all { o -> o.lines.single().steps.single().statute.cite.startsWith("O.C.G.A.") })
    }

    @Test
    fun theWorkedExampleMatchesItsVector() {
        val worked = Json.parse(repo.resolve("web/src/engine/state-worked-example.json").readText()).asObject()
        val vector = example(worked.text("id"))
        assertEquals(vector.text("as_of"), worked.text("as_of"))
        val family = StateFamily.fromVector(worked.obj("family"))
        assertEquals(StateFamily.fromVector(vector.obj("family")), family)
        assertEquals(expected(vector), actual(vector))
    }

    // The picker's list agrees with the release file the web reads, and the release gate needs both checks.
    @Test
    fun thePickerListMatchesTheReleaseGate() {
        val release = Json.parse(repo.resolve("web/src/engine/state-release.json").readText()).asObject().strings("released")
        assertEquals(listOf("GA") + States.names.keys.filter { it in release }, book.worksheetStates)
        assertEquals(listOf("GA", "FL", "NY", "NC", "SC", "TX", "VA", "AL"), book.worksheetStates)
        val era = book.erasFor("NY").single()
        assertFalse(era.copy(personChecked = false).released)
        assertFalse(era.copy(verified = false).released)
        assertFalse(era.copy(gapCode = "gap").released)
    }

    @Test
    fun theWorksheetRefusesTheNewYorkEraWhenAFlagIsOff() {
        val vector = example("ny-spouse-only")
        for ((change, code) in listOf<Pair<(StateEra) -> StateEra, String>>(
            { e: StateEra -> e.copy(verified = false) } to "unverified_era",
            { e: StateEra -> e.copy(personChecked = false) } to "not_person_checked",
        )) {
            val changed = StateRuleBook(book.states + ("NY" to book.erasFor("NY").map(change)), book.georgia)
            val tract = StateWorksheets(changed).read(StateFamily.fromVector(vector.obj("family")), vector.text("as_of")).tracts.single()
            assertEquals(listOf(code), (tract as StateTract.Stopped).stop.codes)
        }
    }

    @Test
    fun newYorkStopsWhenTheRecordedDaysDoNotEstablishSurvival() {
        val vector = example("ny-spouse-only")
        val family = StateFamily.fromVector(vector.obj("family"))
        val changed = family.copy(people = family.people.map { if (it.id == "spouse") it.copy(aliveOn = "2024-06-02") else it })
        val tract = sheets.read(changed, vector.text("as_of")).tracts.single() as StateTract.Stopped
        assertEquals(listOf("state_survivorship_unconfirmed"), tract.stop.codes)
    }

    @Test
    fun aFactRefusedInOneStateLeavesTheSharesInAnother() {
        val vector = example("ga-fl-shared-child")
        val family = StateFamily.fromVector(vector.obj("family"))
        val changed = family.copy(holdings = family.holdings.map { if (it.tract == "fl-tract") it.copy(num = 2.toBigInteger()) else it })
        val tracts = sheets.read(changed, vector.text("as_of")).tracts
        val ga = tracts.single { it.id == "ga-tract" } as StateTract.Shares
        assertEquals(mapOf("spouse" to "1/2", "child" to "1/2"), ga.owners.associate { it.owner to it.share.toString() })
        val fl = tracts.single { it.id == "fl-tract" } as StateTract.Stopped
        assertEquals(listOf("bad_value"), fl.stop.codes)
        assertTrue(fl.entry)
    }

    @Test
    fun anUnclearDeathDateWithholdsItsStatePartition() {
        val vector = example("ny-spouse-only")
        val family = StateFamily.fromVector(vector.obj("family"))
        val holding = family.holdings[0]
        val changed = family.copy(
            people = family.people.map { if (it.id == "owner") it.copy(died = "2024-06-01" to "2024-06-03") else it },
            holdings = family.holdings + holding.copy(tract = "ny-other", person = "spouse") +
                holding.copy(tract = "ga-other", person = "spouse", state = "GA"),
        )
        val tracts = sheets.read(changed, "2024-06-02").tracts
        assertEquals(listOf("as_of_unclear"), (tracts[0] as StateTract.Stopped).stop.codes)
        assertEquals(listOf("as_of_unclear"), (tracts[1] as StateTract.Stopped).stop.codes)
        assertEquals(listOf("spouse" to Rational.one), (tracts[2] as StateTract.Shares).owners.map { it.owner to it.share })
    }

    @Test
    fun aDateBeforeTheRecordIsRefused() {
        val vector = example("ny-spouse-only")
        val error = runCatching { sheets.read(StateFamily.fromVector(vector.obj("family")), "1900-01-01") }.exceptionOrNull()
        assertEquals(listOf("as_of_before_record"), (error as StateStop).codes)
    }

    // A share whose statute line is missing is a stop or an error, never an owner with no line (paths.ts throws).
    @Test
    fun aMissingStatuteLineIsNeverShownAsAnOriginalHolding() {
        val vector = example("ga-fl-shared-child")
        val family = StateFamily.fromVector(vector.obj("family"))
        val noFloridaLine = StateRuleBook(
            book.states + ("FL" to book.erasFor("FL").map { era -> era.copy(quotes = era.quotes.filter { it.id != "spouse-and-descendants" }) }),
            book.georgia,
        )
        val fl = StateWorksheets(noFloridaLine).read(family, vector.text("as_of")).tracts.single { it.state == "FL" }
        assertEquals(listOf("unverified_era"), (fl as StateTract.Stopped).stop.codes)
        val georgia = book.georgia
        val noGeorgiaLine = StateRuleBook(
            book.states,
            GeorgiaRules(georgia.eras, georgia.titles, georgia.statutes.filterKeys { !it.endsWith("/children-first-degree") }, georgia.survivorship),
        )
        val error = runCatching { StateWorksheets(noGeorgiaLine).read(family, vector.text("as_of")) }.exceptionOrNull()
        assertTrue("a missing Georgia line must fail the read, got $error", error is IllegalStateException)
    }

    // A rule file without every state's eras is refused, never read as Georgia only.
    @Test
    fun aRuleFileMissingAStateIsRefused() {
        val text = repo.resolve("web/src/engine/state-checks.json").readText()
        assertEquals(7, StateRuleBook.parseStates(text).size)
        assertTrue(runCatching { StateRuleBook.parseStates("""{"states":{}}""") }.exceptionOrNull() is IllegalArgumentException)
        val states = Json.parse(text).asObject().obj("states")
        val withoutAlabama = mapOf("states" to states - "AL")
        val noAlabama = runCatching { StateRuleBook.parseStates(jsonText(withoutAlabama)) }.exceptionOrNull()
        assertTrue("a file without Alabama must be refused, got $noAlabama", noAlabama is IllegalArgumentException)
    }

    // A state with no era, or an era with no statute line, is refused too: it would leave the state
    // out of the picker without a word.
    @Test
    fun aRuleFileWithAnEmptyStateOrEraIsRefused() {
        val text = repo.resolve("web/src/engine/state-checks.json").readText()
        val states = Json.parse(text).asObject().obj("states")
        val noEras = runCatching { StateRuleBook.parseStates(jsonText(mapOf("states" to states.mapValues { emptyList<Any>() }))) }
            .exceptionOrNull()
        assertTrue("states with no eras must be refused, got $noEras", noEras is IllegalArgumentException)
        val noAlabamaEra = runCatching { StateRuleBook.parseStates(jsonText(mapOf("states" to states + ("AL" to emptyList<Any>())))) }
            .exceptionOrNull()
        assertTrue("Alabama with no era must be refused, got $noAlabamaEra", noAlabamaEra is IllegalArgumentException)
        val quoteless = states.mapValues { (state, eras) ->
            if (state != "FL") eras else (eras as List<*>).map { (it as Map<*, *>) + ("quotes" to emptyList<Any>()) }
        }
        val noQuotes = runCatching { StateRuleBook.parseStates(jsonText(mapOf("states" to quoteless))) }.exceptionOrNull()
        assertTrue("an era with no statute line must be refused, got $noQuotes", noQuotes is IllegalArgumentException)
    }

    /** Writes parsed JSON back out, for a test that changes one part of a real file. */
    private fun jsonText(value: Any?): String = when (value) {
        null -> "null"
        is String -> com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(value)
        is Boolean -> value.toString()
        is Json.Number -> value.text
        is Map<*, *> -> value.entries.joinToString(",", "{", "}") { (k, v) -> jsonText(k) + ":" + jsonText(v) }
        is List<*> -> value.joinToString(",", "[", "]") { jsonText(it) }
        else -> error("not JSON: $value")
    }
}
