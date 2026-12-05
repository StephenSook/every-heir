package com.stephensookra.everyheir.core

import com.fasterxml.jackson.databind.JsonNode
import java.math.BigInteger
import org.junit.Assert.*
import org.junit.Test

class CoreVectorTest {
    private val vectors = vectors("core-vectors")
    private val rationals = vectors.required("rationals")

    private data class Share(val heir: String, val num: String, val den: String, val quote: String)

    private fun shares(plan: Plan) = plan.shares.map { Share(it.heir, it.share.numText, it.share.denText, it.quote) }
    private fun shares(rows: List<JsonNode>, quote: String = "quote") =
        rows.map { Share(it.text("heir"), it.text("num"), it.text("den"), it.text(quote)) }

    private fun runDeath(fixture: JsonNode, label: String): Outcome<Plan> {
        val row = fixture.required("context")
        val eras = fixture.fieldsOf("eras").map { it.era() }
        assertEquals(label, row.strings("era_ids"), eras.map { it.id })
        val ctx = DeathContext(
            row.text("id"), row.text("name"), row.day("died_from"), row.day("died_to"),
            row.optionalText("election"), row.flag("settled"), eras,
        )
        val development = fixture.flag("development")
        var asked = 0
        val era = Settle.era(ctx, development) {
            asked++
            fixture.flag("descent_over_bound")
        }
        assertEquals(label, if (fixture.hasNonNull("descent_over_bound")) 1 else 0, asked)
        return when (era) {
            is Outcome.Refused -> {
                assertFalse(label, fixture.hasNonNull("spouses"))
                era
            }
            is Outcome.Ok -> {
                // The later reads come from the engine's recorded rows; each records that it ran, so
                // the core reads only where the engine read.
                var askedKinBound = false
                var askedRemote = false
                val datesAsked = mutableListOf<String>()
                val calls = fixture.fieldsOf("person_dates")
                val reads = Settle.Reads(
                    survivorship = { fixture.fieldsOf("survivorship").map { it.survivorship() } },
                    personDates = { id ->
                        datesAsked += id
                        val call = calls.getOrNull(datesAsked.size - 1)
                        check(call != null && call.text("id") == id) { "$label: person_dates asked for $id out of turn" }
                        val dates = call.required("row")
                        PersonDates(dates.day("born_to"), dates.day("died_from"), dates.day("alive_on"))
                    },
                    kinOverBound = {
                        askedKinBound = true
                        check(fixture.hasNonNull("kin_over_bound")) { "$label: the core asked kin_over_bound, the engine did not" }
                        fixture.flag("kin_over_bound")
                    },
                    remoteKin = {
                        askedRemote = true
                        check(fixture.hasNonNull("remote_kin")) { "$label: the core read remote_kin, the engine did not" }
                        fixture.fieldsOf("remote_kin").map {
                            RemoteKin(
                                it.text("id"), it.text("name"), it.text("status"), it.strings("up_path"),
                                it.strings("down_path"), it.flag("birth_unrecorded"),
                            )
                        }
                    },
                    quote = { id ->
                        val row = fixture.fieldsOf("quotes").firstOrNull { it.text("era") == era.value.id && it.text("id") == id }
                        checkNotNull(row) { "$label: no quotes_cited row for $id" }
                        QuoteText(row.text("cite"), row.text("text"), row.text("url"))
                    },
                )
                val outcome = Settle.plan(
                    ctx, era.value, fixture.fieldsOf("spouses").map { it.kin() },
                    fixture.fieldsOf("descendants").map { it.kin() }, development, reads,
                )
                assertEquals("$label kin_over_bound", fixture.hasNonNull("kin_over_bound"), askedKinBound)
                assertEquals("$label remote_kin", fixture.hasNonNull("remote_kin"), askedRemote)
                assertEquals("$label person_dates", calls.map { it.text("id") }, datesAsked)
                outcome
            }
        }
    }

    private fun assertWritten(fixture: JsonNode, actual: List<Share>, label: String) {
        assertEquals("$label written shares", shares(fixture.fieldsOf("written")), actual)
    }

    @Test
    fun everyDeathMatchesEngine() {
        val families = vectors.fieldsOf("deaths")
        var deaths = 0
        val codes = mutableSetOf<String>()
        val documented = mapper.readTree(repo.resolve("docs/refusals.json")).fieldsOf("refusals")
            .associateBy { it.text("code") }
        for (family in families) {
            for (fixture in family.fieldsOf("deaths")) {
                val label = "${family.text("family")}/${fixture.text("decedent")}"
                val refused = fixture.get("refused")?.takeUnless { it.isNull }?.map { it.reason() }.orEmpty()
                when (val got = runDeath(fixture, label)) {
                    is Outcome.Refused -> {
                        assertFalse(label, fixture.hasNonNull("written"))
                        assertEquals(label, refused, got.reasons)
                        codes += got.reasons.map { it.code }
                    }
                    is Outcome.Ok -> {
                        assertWritten(fixture, shares(got.value), label)
                        assertTrue(label, got.value.shares.all { it.share.fitsInt64 })
                        if (fixture.hasNonNull("settled")) {
                            val want = fixture.required("settled")
                            assertEquals(label, shares(want.fieldsOf("shares")), shares(got.value))
                            assertEquals(label, want.text("era_id"), got.value.eraId)
                            assertEquals(label, want.strings("assumptions"), got.value.assumptions)
                            assertEquals(label, want.flag("person_checked"), got.value.personChecked)
                        } else {
                            val expected = refused.single()
                            val actual = when (expected.code) {
                                "chain_too_deep" -> Settle.chainTooDeep(fixture.required("context").text("name"))
                                "shares_do_not_sum" -> Settle.notOne(fixture.required("context").text("name"))
                                Settle.outOfRange -> Settle.outOfRangeReason(fixture.required("context").text("name"))
                                else -> error("unexpected store-side refusal: $expected")
                            }
                            assertEquals(label, expected, actual)
                            codes += actual.code
                        }
                    }
                }
                deaths++
            }
        }
        assertTrue(deaths > 0)
        assertTrue(Settle.outOfRange in codes)
        assertTrue("descent_too_deep" in codes)
        for (code in codes) {
            val copy = documented.getValue(code)
            assertTrue(copy.text("reason").isNotBlank() && copy.text("fix").isNotBlank())
        }
        println("Core parity: ${families.size} families, $deaths death cases")
    }

    /**
     * The sentences the worksheet shows beside each share of a family a person entered (the
     * web's childLineAssumptions): each share's line is Python's line for that heir, link for
     * link (the generator checked it against the engine's own link sentences), and the links on
     * every share's line, each once, give the engine's child-link assumptions word for word. Two
     * people can share a name, so the links are compared by id.
     */
    @Test
    fun childLineSentencesAreTheEngines() {
        var withLinks = 0
        var deep = 0
        for (family in vectors.fieldsOf("deaths")) {
            for (fixture in family.fieldsOf("deaths")) {
                if (!fixture.hasNonNull("settled") || !fixture.hasNonNull("descendants")) continue
                val decedent = fixture.text("decedent")
                val kin = fixture.fieldsOf("descendants")
                val links = kin.mapNotNull { row -> row.optionalText("parent")?.let { Settle.ChildLink(row.text("id"), it) } }
                val names = kin.associate { it.text("id") to it.text("name") } +
                    (decedent to fixture.required("context").text("name"))
                val line = mutableListOf<Settle.ChildLink>()
                for (share in fixture.required("settled").fieldsOf("shares")) {
                    val heir = share.text("heir")
                    val label = "${family.text("family")}/$decedent/$heir"
                    val python = share.fieldsOf("line").map { Settle.ChildLink(it.text("child"), it.text("parent")) }
                    assertEquals(label, python, Settle.childLinks(decedent, heir, links))
                    assertEquals(
                        label,
                        python.map { Settle.linkAssumption(names.getValue(it.child), names.getValue(it.parent)) },
                        Settle.childLine(decedent, heir, links, names),
                    )
                    python.filterTo(line) { it !in line }
                    if (python.size >= 2) deep++
                }
                val lines = line.map { Settle.linkAssumption(names.getValue(it.child), names.getValue(it.parent)) }
                val engine = fixture.required("settled").strings("assumptions")
                    .filter { " is treated as a birth child able to inherit from " in it }
                assertEquals("${family.text("family")}/$decedent", engine.sorted(), lines.sorted())
                if (engine.isNotEmpty()) withLinks++
            }
        }
        assertTrue("few settled deaths pass through a child link", withLinks > 5)
        assertTrue("few shares pass through two links or more", deep > 100)
    }

    @Test
    fun childLineReadsFromTheDecedentDown() {
        val links = listOf(Settle.ChildLink("c2", "x"), Settle.ChildLink("g1", "c2"))
        val names = mapOf("x" to "decedent", "c2" to "child 2", "g1" to "grandchild 1")
        assertEquals(
            listOf(Settle.linkAssumption("child 2", "decedent"), Settle.linkAssumption("grandchild 1", "child 2")),
            Settle.childLine("x", "g1", links, names),
        )
        assertEquals(emptyList<String>(), Settle.childLine("x", "s", links, names))
        assertEquals(emptyList<String>(), Settle.childLine("x", "x", links, names))
    }

    @Test
    fun committedPlansMatchExports() {
        // rules-only.json is the rules-only store's export: the rules and no family.
        val files = checkNotNull(repo.resolve("data/export").listFiles())
            .filter { it.extension == "json" && it.name != "schema.json" && it.name != "rules-only.json" }
        val expectedFamilies = vectors.fieldsOf("deaths").filter { it.flag("committed") }.associateBy { it.text("family") }
        assertEquals(expectedFamilies.keys, files.map { it.nameWithoutExtension }.toSet())
        assertTrue(files.isNotEmpty())
        var settled = 0
        for (file in files) {
            val export = mapper.readTree(file)
            val family = expectedFamilies.getValue(export.text("family_id"))
            val wantDeaths = export.fieldsOf("deaths")
            val cases = family.fieldsOf("deaths")
            assertEquals(file.name, wantDeaths.map { it.text("person") }, cases.map { it.text("decedent") })
            var blocked: String? = null
            for ((fixture, want) in cases.zip(wantDeaths)) {
                val id = fixture.text("decedent")
                val got = blocked?.let { Outcome.Refused(listOf(Settle.earlierDeathRefused(it))) }
                    ?: runDeath(fixture, "${file.name}/$id")
                when (got) {
                    is Outcome.Ok -> {
                        assertTrue(id, want.flag("settled"))
                        assertEquals(id, shares(want.fieldsOf("shares"), "quote_id"), shares(got.value))
                        assertEquals(id, want.text("era"), got.value.eraId)
                        assertEquals(id, want.flag("person_checked"), got.value.personChecked)
                        settled++
                    }
                    is Outcome.Refused -> {
                        assertFalse(id, want.flag("settled"))
                        assertEquals(id, want.strings("codes"), got.reasons.map { it.code })
                        if (blocked == null) blocked = id
                    }
                }
            }
        }
        assertTrue(settled > 0)
        println("Export plan parity: ${files.size} families, $settled settled deaths")
    }

    @Test
    fun seededExportWireFormat() {
        val corpus = mapper.readTree(repo.resolve("vectors/random.json"))
        val families = corpus.fieldsOf("vectors")
        assertEquals(corpus.integer("count"), families.size.toLong())
        assertTrue(families.isNotEmpty())
        var fractions = 0
        for (family in families) {
            val facts = family.required("facts")
            val shares = facts.fieldsOf("held") +
                family.fieldsOf("deaths").flatMap { it.fieldsOf("shares") } +
                family.required("expected").elements().asSequence().flatMap { it.elements().asSequence() }.toList()
            for (row in shares) {
                row.fraction()
                fractions++
            }
        }
        assertTrue(fractions > 0)
        println("Seeded wire format: ${families.size} vectors, $fractions fractions")
    }

    @Test
    fun arithmeticMatchesEngine() {
        assertEquals(vectors.text("int64_max"), Long.MAX_VALUE.toString())
        val operations = rationals.fieldsOf("operations")
        assertTrue(operations.isNotEmpty())
        for ((index, row) in operations.withIndex()) {
            val a = row.required("a").fraction()
            val b = row.required("b").fraction()
            val k = row.integer("k").toInt()
            for ((key, value) in mapOf(
                "sum" to a + b, "difference" to a - b, "product" to a * b,
                "a_over_k" to a.dividedBy(k), "reciprocal_k_plus_1" to Rational.reciprocal(k + 1),
                "max" to maxOf(a, b),
            )) assertFraction(row.required(key), value, "$index/$key")
            assertEquals("$index compare", row.integer("compare").toInt(), a.compareTo(b))
            assertEquals("$index a fits", row.flag("a_fits"), a.fitsInt64)
            assertEquals("$index b fits", row.flag("b_fits"), b.fitsInt64)
            assertEquals("$index sum fits", row.flag("sum_fits"), (a + b).fitsInt64)
            assertEquals("$index parts", row.flag("a_fits") && a.num >= Long.MIN_VALUE.toBigInteger(), a.int64Parts != null)
        }
        for (row in rationals.fieldsOf("unreduced")) {
            assertFraction(row.required("reduced"), row.fraction(), row.toString())
        }
        assertThrows(Rational.Failure.ZeroDenominator::class.java) { Rational.fromWire("1", "0") }
    }

    private fun assertFraction(want: JsonNode, got: Rational, label: String) {
        assertEquals(label, want.text("num"), got.numText)
        assertEquals(label, want.text("den"), got.denText)
    }

    private fun checkWire(row: JsonNode, parse: (String) -> BigInteger) {
        val input = row.text("text")
        val expected = row.optionalText("value")
        val actual = try {
            parse(input).toString()
        } catch (failure: Rational.Failure.NotAnInteger) {
            assertEquals(input, input, failure.text)
            null
        }
        assertEquals("wire integer ${Edit.repr(input)}", expected, actual)
    }

    @Test
    fun wireIntegersMatchEngine() {
        val rows = rationals.fieldsOf("wire_int")
        assertTrue(rows.any { it.hasNonNull("value") })
        assertTrue(rows.any { !it.hasNonNull("value") })
        for (row in rows) {
            checkWire(row, Rational::wireInteger)
            val input = row.text("text")
            val expected = row.optionalText("value")
            if (expected == null) {
                assertThrows(Rational.Failure.NotAnInteger::class.java) { Settle.sumIsOne(input, "1") }
                assertThrows(Rational.Failure.NotAnInteger::class.java) { Settle.sumIsOne("1", input) }
            } else {
                assertEquals(input, expected == "1", Settle.sumIsOne(input, "1"))
                assertEquals(input, expected == "1", Settle.sumIsOne("1", input))
            }
        }
        assertFalse(Settle.sumIsOne("2", "2"))
        assertThrows(IllegalStateException::class.java) {
            mapper.readTree("""{"num":1,"den":"1"}""").fraction()
        }
    }

    @Test
    fun wrongShareTripsParityAssertion() {
        val case = vectors.fieldsOf("deaths").flatMap { it.fieldsOf("deaths") }
            .first { it.hasNonNull("settled") }
        val plan = (runDeath(case, "control") as Outcome.Ok).value
        val correct = shares(plan)
        assertWritten(case, correct, "control")
        val wrong = correct.toMutableList()
        wrong[0] = wrong[0].copy(num = wrong[0].num + "0")
        val failure = assertThrows(AssertionError::class.java) { assertWritten(case, wrong, "control") }
        assertTrue(failure.message.orEmpty().contains("written shares"))
    }

    @Test
    fun plusSignParserTripsParityAssertion() {
        val row = rationals.fieldsOf("wire_int").single { it.text("text") == "+1" }
        checkWire(row, Rational::wireInteger)
        val failure = assertThrows(AssertionError::class.java) { checkWire(row, ::BigInteger) }
        assertTrue(failure.message.orEmpty().contains("+1"))
    }
}
