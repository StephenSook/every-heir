package com.stephensookra.everyheir.core

import com.fasterxml.jackson.databind.JsonNode
import org.junit.Assert.*
import org.junit.Test

class EditVectorTest {
    private val vectors = vectors("edit-vectors")

    private fun JsonNode?.range(): Edit.DateRange? = this?.takeUnless { it.isNull }?.let {
        check(it.isArray && it.size() == 2)
        Edit.DateRange(requireNotNull(it[0].day()), requireNotNull(it[1].day()))
    }

    private fun JsonNode.change(): Edit.Change = when (val kind = text("kind")) {
        "add_person" -> Edit.Change.AddPerson(
            Edit.Person(
                text("id"), text("name"), get("born").range(), get("died").range(), day("alive_on"),
                optionalText("sex"), optionalText("spouse_election"),
            ),
        )
        "add_child" -> Edit.Change.AddChild(text("child"), text("parent"))
        "add_marriage" -> Edit.Change.AddMarriage(text("a"), text("b"))
        "move_dates" -> Edit.Change.Move(
            Edit.MoveDates(
                text("id"), if (has("born")) Edit.Field.Set(get("born").range()) else Edit.Field.Keep,
                if (has("died")) Edit.Field.Set(get("died").range()) else Edit.Field.Keep,
                if (has("alive_on")) Edit.Field.Set(day("alive_on")) else Edit.Field.Keep,
            ),
        )
        else -> Edit.Change.Unknown(kind)
    }

    private class Reads(entries: List<JsonNode>, private val label: String) {
        private val remaining = ArrayDeque(entries)

        fun next(key: String, value: String): JsonNode {
            val entry = remaining.removeFirstOrNull()
            assertEquals("$label: next $key", value, entry?.optionalText(key))
            return requireNotNull(entry)
        }

        fun read(name: String): JsonNode = next("read", name)
        fun path(name: String): List<String> = read(name).fieldsOf("rows").single().strings("ids")
        fun marriedInLine(a: String, b: String): Boolean {
            val guard = read("guard_add_marriage")
            val params = guard.required("params")
            assertEquals(a, params.text("a"))
            assertEquals(b, params.text("b"))
            return guard.fieldsOf("rows").single().flag("married_in_line")
        }

        fun deaths(): List<Edit.DeathRow> = read("deaths").fieldsOf("rows").map {
            Edit.DeathRow(it.text("id"), it.text("name"), it.flag("settled"))
        }

        fun settle(death: Edit.DeathRow): List<Reason>? =
            next("settle", death.id).get("refused")?.takeUnless { it.isNull }?.map { it.reason() }

        fun assertExhausted() {
            assertEquals("$label: unconsumed engine reads", 0, remaining.size)
        }
    }

    private fun apply(change: Edit.Change, reads: Reads, codes: List<String>): Reason? = when (change) {
        is Edit.Change.AddPerson -> Edit.checkPerson(change.person)
            ?: Edit.duplicatePerson(change.person.id).takeIf { codes == listOf(it.code) }
        is Edit.Change.AddChild -> {
            val guard = reads.read("guard_add_child").fieldsOf("rows").firstOrNull()?.let {
                Edit.ChildGuard(
                    it.flag("cycle"), it.flag("born_before_parent"), it.flag("already_linked"),
                    it.flag("married_in_line"),
                )
            }
            Edit.checkChild(change.child, change.parent, guard, cyclePath = { reads.path("loop_path") },
                marriedLinkPath = { reads.path("married_link_path") })
        }
        is Edit.Change.AddMarriage -> Edit.checkMarriage(change.a, change.b, countPeople = {
            reads.read("count_people").fieldsOf("rows").single().integer("n").toInt()
        }, marriedInLine = { reads.marriedInLine(change.a, change.b) }, path = { reads.path("loop_path") })
        is Edit.Change.Move -> {
            val got = Edit.moveDates(change.dates, read = {
                reads.read("person_dates").fieldsOf("rows").firstOrNull()?.let {
                    Edit.PersonDates(
                        it.text("name"), it.day("born_from"), it.day("born_to"),
                        it.day("died_from"), it.day("died_to"), it.day("alive_on"),
                    )
                }
            }, guardDates = { from, to ->
                val entry = reads.read("guard_dates")
                assertEquals(entry.required("params").day("born_from"), from)
                assertEquals(entry.required("params").day("born_to"), to)
                val guard = entry.fieldsOf("rows").single()
                Edit.DatesGuard(guard.flag("born_before_parent"), guard.fieldsOf("together").map {
                    Edit.Together(it.text("id"), requireNotNull(it.day("died_from")), requireNotNull(it.day("died_to")), it.day("alive_on"))
                })
            })
            (got as? Outcome.Refused)?.reasons?.single()
        }
        is Edit.Change.Unknown -> Edit.unknownKind(change.kind)
    }

    private fun decision(row: JsonNode) = Edit.Result(
        row.flag("committed"), row.strings("codes"), row.text("message"), row.optionalText("death"),
        row.strings("replayed"), row.strings("unsettled"),
    )

    private fun verify(case: JsonNode, label: String, skipReplay: Boolean = false): Edit.Result {
        val expected = decision(case.required("result"))
        val reads = Reads(case.fieldsOf("reads"), label)
        val before = reads.deaths()
        val refusal = apply(case.required("change").change(), reads, expected.codes)
        val actual = if (refusal != null) Edit.Result.refused(refusal) else {
            val after = reads.deaths()
            if (skipReplay) Edit.Result(true, emptyList(), "", null, emptyList(), after.map { it.id })
            else Edit.replay(before, after, reads::settle)
        }
        assertEquals("$label: edit decision", expected, actual)
        reads.assertExhausted()
        return actual
    }

    @Test
    fun everyEditDecisionMatchesEngine() {
        val cases = vectors.fieldsOf("edits")
        val codes = mutableSetOf<String>()
        var committed = 0
        for ((index, case) in cases.withIndex()) {
            val result = verify(case, "${case.text("family")} #$index")
            codes += result.codes
            if (result.committed) committed++
        }
        assertTrue(committed > 0)
        assertTrue(codes.size > 5)
        println("Edit parity: ${cases.size} decisions ($committed committed)")
    }

    @Test
    fun removedReplayTripsParityAssertion() {
        val case = vectors.fieldsOf("edits").first { it.required("result").hasNonNull("death") }
        verify(case, "control")
        val failure = assertThrows(AssertionError::class.java) { verify(case, "control", skipReplay = true) }
        assertTrue(failure.message.orEmpty().contains("edit decision"))
    }

    /**
     * Each add_holding case, as a client enters its own family: the open check on settled_count,
     * then the fraction and its size, then count_people for the holder and tract_holders, each
     * only once the checks before it pass.
     */
    @Test
    fun everyHoldingDecisionMatchesEngine() {
        val cases = vectors.fieldsOf("holdings")
        assertTrue(cases.size > 10)
        val codes = mutableSetOf<String>()
        var accepted = 0
        for ((index, case) in cases.withIndex()) {
            val h = case.required("holding")
            val holding = Edit.Holding(h.text("person"), h.text("tract"), h.text("tract_name"), h.text("num"), h.text("den"))
            val label = "${case.text("family")} #$index ${holding.person} ${holding.num}/${holding.den}"
            val reads = Reads(case.fieldsOf("reads"), label)
            val settled = reads.read("settled_count").fieldsOf("rows").single().integer("n").toInt()
            val got = Edit.checkOpen(settled) ?: Edit.checkHolding(
                holding,
                entered = { reads.read("count_people").fieldsOf("rows").single().integer("n") == 1L },
                holders = {
                    reads.read("tract_holders").fieldsOf("rows").map {
                        Edit.Holder(it.text("person"), Rational.fromWire(it.text("num"), it.text("den")))
                    }
                },
            )
            reads.assertExhausted()
            val want = case.required("result")
            if (want.get("ok")?.asBoolean() == true) {
                assertNull("$label: the engine accepted it", got)
                accepted++
            } else {
                assertEquals("$label: refusal", Reason(want.text("code"), want.text("message")), got)
                codes += want.text("code")
            }
        }
        assertEquals(setOf("bad_value", "duplicate_holding", "facts_frozen", "tract_over_one", "unknown_person"), codes)
        assertTrue("few accepted holdings", accepted > 3)
    }

    @Test
    fun deathOrderMatchesEngine() {
        fun side(row: JsonNode) = Triple(requireNotNull(row[0].day()), requireNotNull(row[1].day()), row[2].day())
        val cases = vectors.fieldsOf("deaths_ordered")
        assertTrue(cases.isNotEmpty())
        for (case in cases) {
            assertEquals(case.toString(), case.flag("ordered"), Edit.deathsOrdered(side(case["a"]), side(case["b"])))
        }
        println("Death ordering: ${cases.size} cases")
    }

    @Test
    fun reprMatchesEngine() {
        val cases = vectors.fieldsOf("repr")
        assertTrue(cases.isNotEmpty())
        for (case in cases) assertEquals(case.toString(), case.text("repr"), Edit.repr(case.text("text")))
    }
}
