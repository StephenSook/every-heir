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

    fun checkChild(child: String, parent: String, row: ChildGuard?): Reason? = when {
        row == null -> Reason("unknown_person", "${repr(child)} or ${repr(parent)} has not been entered")
        row.cycle -> Reason("cycle", "${repr(child)} would become their own ancestor")
        row.bornBeforeParent -> Reason("child_born_before_parent", "${repr(child)} is born before ${repr(parent)}")
        row.alreadyLinked -> Reason("already_linked", "${repr(child)} is already a child of ${repr(parent)}")
        row.marriedInLine -> Reason("married_in_line", "linking ${repr(child)} to ${repr(parent)} would put a married couple in one line")
        else -> null
    }

    fun checkMarriage(a: String, b: String, countPeople: () -> Int, marriedInLine: () -> Boolean): Reason? = when {
        a == b -> Reason("bad_value", "a person cannot marry themselves")
        countPeople() != 2 -> Reason("unknown_person", "${repr(a)} or ${repr(b)} has not been entered")
        marriedInLine() -> Reason("married_in_line", "${repr(a)} and ${repr(b)} are in one line of descent")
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
