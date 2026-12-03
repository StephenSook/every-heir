package com.stephensookra.everyheir.core

/** The edit guards and replay decision. The caller owns the write transaction. */
object Edit {
    data class DateRange(val from: CivilDate, val to: CivilDate)

    sealed interface Field<out T> {
        data object Keep : Field<Nothing>
        data class Set<T>(val value: T?) : Field<T>
    }

    data class Person(
        val id: String,
        val name: String,
        val born: DateRange? = null,
        val died: DateRange? = null,
        val aliveOn: CivilDate? = null,
        val sex: String? = null,
        val spouseElection: String? = null,
    )

    data class MoveDates(
        val id: String,
        val born: Field<DateRange> = Field.Keep,
        val died: Field<DateRange> = Field.Keep,
        val aliveOn: Field<CivilDate> = Field.Keep,
    )

    sealed interface Change {
        data class AddPerson(val person: Person) : Change
        data class AddChild(val child: String, val parent: String) : Change
        data class AddMarriage(val a: String, val b: String) : Change
        data class Move(val dates: MoveDates) : Change
        data class Unknown(val kind: String) : Change
    }

    private val sexes = setOf("F", "M")
    private val elections = setOf("child_part", "dower", "none")

    fun checkRange(label: String, range: DateRange?): Reason? =
        if (range != null && range.from > range.to) {
            Reason("bad_date_range", "$label range ${range.from} to ${range.to} runs backwards")
        } else null

    fun checkPerson(person: Person): Reason? {
        (checkRange("birth", person.born) ?: checkRange("death", person.died))?.let { return it }
        val diedTo = person.died?.to
        val bornFrom = person.born?.from
        if (bornFrom != null && diedTo != null && bornFrom > diedTo) {
            return Reason("bad_date_range", "${person.name} is born after they died")
        }
        if (person.aliveOn != null && diedTo != null && person.aliveOn > diedTo) {
            return Reason("bad_date_range", "${person.name} is recorded alive after their death")
        }
        if (person.sex != null && person.sex !in sexes) {
            return Reason("bad_value", "sex must be F, M or unrecorded, not ${repr(person.sex)}")
        }
        if (person.spouseElection != null && person.spouseElection !in elections) {
            return Reason("bad_value", "unknown election ${repr(person.spouseElection)}")
        }
        return null
    }

    fun duplicatePerson(id: String) = Reason("duplicate_person", "a person with id ${repr(id)} exists")

    data class ChildGuard(
        val cycle: Boolean,
        val bornBeforeParent: Boolean,
        val alreadyLinked: Boolean,
        val marriedInLine: Boolean,
    )

    private fun descentLine(ids: List<String>, proposed: Pair<String, String>? = null): String =
        ids.zipWithNext().joinToString(", and ") { step ->
            val verb = if (step == proposed) "would be" else "is"
            "${repr(step.first)} $verb a child of ${repr(step.second)}"
        }

    fun checkChild(
        child: String, parent: String, row: ChildGuard?,
        cyclePath: () -> List<String>, marriedLinkPath: () -> List<String>,
    ): Reason? = when {
        row == null -> Reason("unknown_person", "${repr(child)} or ${repr(parent)} has not been entered")
        row.cycle -> {
            val ids = if (child == parent) listOf(child, parent) else cyclePath()
            Reason("cycle", "${repr(child)} would become their own ancestor: ${descentLine(ids, child to parent)}")
        }
        row.bornBeforeParent -> Reason("child_born_before_parent", "${repr(child)} is born before ${repr(parent)}")
        row.alreadyLinked -> Reason("already_linked", "${repr(child)} is already a child of ${repr(parent)}")
        row.marriedInLine -> {
            val line = descentLine(marriedLinkPath(), child to parent)
            Reason("married_in_line", "linking ${repr(child)} to ${repr(parent)} would put a married couple in one line: $line")
        }
        else -> null
    }

    fun checkMarriage(
        a: String, b: String, countPeople: () -> Int, marriedInLine: () -> Boolean, path: () -> List<String>,
    ): Reason? = when {
        a == b -> Reason("bad_value", "a person cannot marry themselves")
        countPeople() != 2 -> Reason("unknown_person", "${repr(a)} or ${repr(b)} has not been entered")
        marriedInLine() -> Reason("married_in_line", "${repr(a)} and ${repr(b)} are in one line of descent: ${descentLine(path())}")
        else -> null
    }

    data class PersonDates(
        val name: String,
        val bornFrom: CivilDate?,
        val bornTo: CivilDate?,
        val diedFrom: CivilDate?,
        val diedTo: CivilDate?,
        val aliveOn: CivilDate?,
    )

    data class Together(val id: String, val diedFrom: CivilDate, val diedTo: CivilDate, val aliveOn: CivilDate?)
    data class DatesGuard(val bornBeforeParent: Boolean, val together: List<Together>)

    data class NewDates(
        val bornFrom: CivilDate?,
        val bornTo: CivilDate?,
        val diedFrom: CivilDate?,
        val diedTo: CivilDate?,
        val aliveOn: CivilDate?,
    )

    fun moveDates(
        change: MoveDates,
        read: () -> PersonDates?,
        guardDates: (CivilDate?, CivilDate?) -> DatesGuard,
    ): Outcome<NewDates> {
        val row = read() ?: return refuse("unknown_person", "${repr(change.id)} has not been entered")
        val (bornFrom, bornTo) = when (val field = change.born) {
            Field.Keep -> row.bornFrom to row.bornTo
            is Field.Set -> {
                checkRange("birth", field.value)?.let { return Outcome.Refused(listOf(it)) }
                field.value?.from to field.value?.to
            }
        }
        val (diedFrom, diedTo) = when (val field = change.died) {
            Field.Keep -> row.diedFrom to row.diedTo
            is Field.Set -> {
                checkRange("death", field.value)?.let { return Outcome.Refused(listOf(it)) }
                field.value?.from to field.value?.to
            }
        }
        val alive = when (val field = change.aliveOn) {
            Field.Keep -> row.aliveOn
            is Field.Set -> field.value
        }
        val name = row.name
        if (bornFrom != null && diedTo != null && bornFrom > diedTo) {
            return refuse("bad_date_range", "$name is born after they died")
        }
        if (alive != null && diedTo != null && alive > diedTo) {
            return refuse("bad_date_range", "$name is recorded alive after their death")
        }
        val found = guardDates(bornFrom, bornTo)
        if (found.bornBeforeParent) {
            return refuse("child_born_before_parent", "the new dates put a child of $name, or $name, born before their parent")
        }
        for (other in found.together) {
            if (diedFrom == null || diedTo == null) {
                return refuse("bad_value", "$name died together with ${repr(other.id)} and needs a date")
            }
            if (deathsOrdered(Triple(diedFrom, diedTo, alive), Triple(other.diedFrom, other.diedTo, other.aliveOn))) {
                return refuse(
                    "deaths_ordered",
                    "the new dates show which of $name and ${repr(other.id)} died first;" +
                        " their deaths are recorded as simultaneous",
                )
            }
        }
        return Outcome.Ok(NewDates(bornFrom, bornTo, diedFrom, diedTo, alive))
    }

    /** `_check_open`, the first check of every entry call: facts freeze once a death is settled. */
    fun checkOpen(settledCount: Int): Reason? =
        if (settledCount != 0) {
            Reason("facts_frozen", "a death is already settled; enter the change in a new graph and replay")
        } else null

    /**
     * A share of a tract, as `add_holding` takes it. The numerator and denominator are decimal
     * integers ([Rational.wireInteger]), so the core is the only place they are numbers.
     */
    data class Holding(val person: String, val tract: String, val tractName: String, val num: String, val den: String)

    /** A `tract_holders` row, its share already read with `wire_int`. */
    data class Holder(val person: String, val share: Rational)

    /**
     * `add_holding` up to its write, after [checkOpen]. [holders] runs the `tract_holders` read,
     * and only once the fraction passes. Text that is not a decimal integer is refused with the
     * engine's sentence for a fraction out of range: the engine takes integers and never sees text.
     */
    /**
     * add_holding up to its write, after [checkOpen], in the engine's order: the fraction; a part
     * past the store's 64-bit integer; [entered], the count_people read for the holder; then
     * [holders], the tract_holders read. Each read runs only once the checks before it pass.
     */
    fun checkHolding(holding: Holding, entered: () -> Boolean, holders: () -> List<Holder>): Reason? {
        val badValue = Reason("bad_value", "a holding must be a fraction above 0 and at most 1, not ${holding.num}/${holding.den}")
        val num = runCatching { Rational.wireInteger(holding.num) }.getOrNull() ?: return badValue
        val den = runCatching { Rational.wireInteger(holding.den) }.getOrNull() ?: return badValue
        if (num.signum() <= 0 || num > den) return badValue
        // The numerator is at most the denominator, so the denominator is the part to check.
        if (den > java.math.BigInteger.valueOf(Long.MAX_VALUE)) {
            return Reason("bad_value", "$num/$den has a part past ${Long.MAX_VALUE}, the most Relate can hold")
        }
        if (!entered()) return Reason("unknown_person", "${repr(holding.person)} has not been entered")
        val rows = holders()
        if (rows.any { it.person == holding.person }) {
            return Reason("duplicate_holding", "${repr(holding.person)} already holds ${repr(holding.tract)}; enter it once")
        }
        val total = rows.fold(Rational.of(num, den)) { sum, row -> sum + row.share }
        if (total > Rational.one) {
            return Reason("tract_over_one", "${repr(holding.tract)} would be held $total, more than whole")
        }
        return null
    }

    fun unknownKind(kind: String) = Reason("bad_value", "unknown change kind ${repr(kind)}")

    fun deathsOrdered(a: Triple<CivilDate, CivilDate, CivilDate?>, b: Triple<CivilDate, CivilDate, CivilDate?>): Boolean {
        fun outlived(u: Triple<CivilDate, CivilDate, CivilDate?>, lastDay: CivilDate): Boolean =
            u.first > lastDay || (u.third?.let { it > lastDay } == true)
        return outlived(a, b.second) || outlived(b, a.second)
    }

    data class DeathRow(val id: String, val name: String, val settled: Boolean)

    data class Result(
        val committed: Boolean,
        val codes: List<String>,
        val message: String,
        val death: String?,
        val replayed: List<String>,
        val unsettled: List<String>,
    ) {
        companion object {
            fun refused(reason: Reason) = Result(false, listOf(reason.code), reason.message, null, emptyList(), emptyList())
        }
    }

    fun replay(before: List<DeathRow>, after: List<DeathRow>, settle: (DeathRow) -> List<Reason>?): Result {
        val settledBefore = before.filter { it.settled }.map { it.id }.toSet()
        val replayed = mutableListOf<String>()
        for (death in after.filter { it.id in settledBefore }) {
            val reasons = settle(death)
            if (reasons != null) {
                val why = reasons.joinToString("; ") { "${it.code}: ${it.message}" }
                return Result(
                    false, reasons.map { it.code }, "the edit would leave ${death.name}'s settled death unsettled: $why",
                    death.id, emptyList(), emptyList(),
                )
            }
            replayed += death.id
        }
        val gone = Settle.codePointSorted(settledBefore - after.map { it.id }.toSet())
        if (gone.isNotEmpty()) {
            return Result(
                false, listOf("no_death_date"), "the edit would remove the settled death of ${gone.joinToString(", ")}",
                gone.first(), emptyList(), emptyList(),
            )
        }
        return Result(true, emptyList(), "", null, replayed, after.map { it.id }.filter { it !in settledBefore })
    }

    /** Reproduce the engine's quoted identifiers in a refusal sentence. */
    fun repr(text: String): String {
        val quote = if ('\'' in text && '"' !in text) '"' else '\''
        return buildString {
            append(quote)
            text.codePoints().forEachOrdered { point ->
                when (point) {
                    '\\'.code -> append("\\\\")
                    '\t'.code -> append("\\t")
                    '\n'.code -> append("\\n")
                    '\r'.code -> append("\\r")
                    quote.code -> append('\\').append(quote)
                    in 0..31, 127 -> append("\\x").append(point.toString(16).padStart(2, '0'))
                    else -> appendCodePoint(point)
                }
            }
            append(quote)
        }
    }
}
