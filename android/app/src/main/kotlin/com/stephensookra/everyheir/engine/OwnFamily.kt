package com.stephensookra.everyheir.engine

import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Settle
import com.stephensookra.everyheir.core.civilDate

/**
 * The facts entered on "Start your own family". The form sends all facts before settlement.
 * Each change returns a new entry.
 */
internal data class OwnFamilyEntry(
    val holder: String = "",
    val tract: String = "",
    val share: String = "",
    val death: String = "",
    val heirs: List<Heir> = emptyList(),
    val marriages: List<Marriage> = emptyList(),
    val children: List<ChildLink> = emptyList(),
    private val made: Int = 0,
    /** The widow's election as last chosen ([elect]), and the first holder's qualifying widows it was chosen for. */
    private val chosenElection: String = "",
    private val electionFor: List<String> = emptyList(),
) {
    enum class Evidence(val wire: String) { Alive("alive"), Died("died") }

    data class Heir(
        val id: String, val name: String = "", val evidence: Evidence? = null, val day: String = "",
        /** The last day of a death range when it differs from the first. */
        val diedTo: String? = null,
    ) {
        val dateText: String
            get() = if (diedTo != null && diedTo != day) "between $day and $diedTo" else day

        fun withDay(day: String) = copy(day = day, diedTo = null)
    }
    /**
     * A marriage between [partner], the person under "Married to" (the first holder by default, or
     * any heir), and [spouse], who is always an heir, as the page's rows are since 9af67cf. [sex] is
     * "F", "M", or empty until chosen.
     */
    data class Marriage(val id: String, val spouse: String = "", val sex: String = "", val partner: String = holderId)
    /** [eligible] is the answer to the inheritance question: null until chosen. */
    data class ChildLink(val id: String, val child: String = "", val parent: String = "", val eligible: Boolean? = null)
    /** A rule era that needs the widow's election, as election_eras reads it. */
    data class ElectionEra(val start: String, val end: String?)
    data class Option(val id: String, val label: String)

    data class Calls(
        val entries: List<StoreRunner.Entry>,
        /** The child links as entered, for the worksheet's link sentences. */
        val links: List<Settle.ChildLink>,
        /**
         * A refusal at the call after the entries: an heir's date in the right shape that is not a
         * real day, refused as bad_value at that heir's call, after the calls before it.
         */
        val stop: String? = null,
    )

    sealed interface Checked {
        /** A field the web marks required is empty: the form cannot be sent. */
        data object Incomplete : Checked
        /** A field is wrong, in the web's words. */
        data class Message(val text: String) : Checked
        /** A refusal before any call, by code. */
        data class Refused(val code: String) : Checked
        data class Ready(val calls: Calls) : Checked
    }

    // Rows

    fun addHeir() = copy(heirs = heirs + Heir("heir-${made + 1}"), made = made + 1)
    fun addMarriage() = copy(marriages = marriages + Marriage("marriage-${made + 1}"), made = made + 1)
    fun addChildLink() = copy(children = children + ChildLink("link-${made + 1}"), made = made + 1)

    /** Removing an heir removes every marriage they are in, on either side, and their child links, as the web does. */
    fun removeHeir(id: String) = copy(
        heirs = heirs.filter { it.id != id },
        marriages = marriages.filter { it.spouse != id && it.partner != id },
        children = children.filter { it.child != id && it.parent != id },
    )

    fun removeMarriage(id: String) = copy(marriages = marriages.filter { it.id != id })
    fun removeChildLink(id: String) = copy(children = children.filter { it.id != id })

    /** A changed name clears the inheritance answer on every link that names the person. */
    fun rename(id: String, name: String): OwnFamilyEntry {
        val named = if (id == holderId) copy(holder = name) else copy(heirs = heirs.map { if (it.id == id) it.copy(name = name) else it })
        return named.copy(children = named.children.map {
            if (it.child == id || it.parent == id) it.copy(eligible = null) else it
        })
    }

    fun heir(id: String, change: (Heir) -> Heir) = copy(heirs = heirs.map { if (it.id == id) change(it) else it })

    /** A changed child or parent clears that link's answer. */
    fun relink(id: String, child: String? = null, parent: String? = null) = copy(children = children.map {
        if (it.id == id) it.copy(child = child ?: it.child, parent = parent ?: it.parent, eligible = null) else it
    })

    fun answer(id: String, eligible: Boolean?) =
        copy(children = children.map { if (it.id == id) it.copy(eligible = eligible) else it })

    /**
     * A changed spouse clears the spouse's sex, as the web does. The widow's election reads as
     * Unknown once a different widow qualifies ([election]).
     */
    fun marry(id: String, spouse: String) =
        copy(marriages = marriages.map { if (it.id == id) it.copy(spouse = spouse, sex = "") else it })

    /** The person under "Married to": the first holder or an heir. The spouse's sex stays, as the page keeps it. */
    fun partner(id: String, partner: String) =
        copy(marriages = marriages.map { if (it.id == id) it.copy(partner = partner) else it })

    fun sex(id: String, sex: String) = copy(marriages = marriages.map { if (it.id == id) it.copy(sex = sex) else it })

    /**
     * The first holder's qualifying widows: their own spouses who are female and survive their death, by
     * id. Empty while the death date is unfinished or one of their own marriages is entered twice.
     */
    private val widowKey: List<String>
        get() = status(emptyList())?.spouses.orEmpty()
            .filter { it.sex == "F" && it.status == OwnFamilyStatus.Status.Survives }.map { it.id }.sorted()

    /**
     * The widow's election: empty for Unknown, or child_part, dower, none. It is tied to the first
     * holder's qualifying widows at the moment it was chosen, as the page's is since 40ef0b5, and
     * reads as Unknown while they are not the first holder's qualifying widows: a different widow, two widows for a
     * moment, or none while a date is retyped. The answer comes back when they are again.
     */
    val election: String
        get() = if (electionFor.isNotEmpty() && electionFor == widowKey) chosenElection else ""

    /** The widow's election chosen for the first holder's qualifying widows as they are now. */
    fun elect(answer: String) = copy(chosenElection = answer, electionFor = widowKey)

    /**
     * The form filled from the court family's [example], replacing what was entered, as the web's
     * "Try the 1899 court death" does. Each child is linked to the first holder and answered yes,
     * because the 1899 court record treats each child in the example as the holder's heir. The
     * widow's election is left for the person to answer. Row ids continue from this form's own.
     */
    fun filled(example: CourtExample): OwnFamilyEntry {
        var made = made
        val marriages = example.marriages.map { (spouse, sex) -> Marriage("marriage-${++made}", spouse, sex) }
        val children = example.children.map { ChildLink("link-${++made}", it, holderId, eligible = true) }
        return OwnFamilyEntry(
            example.holder, example.tract, example.share, example.death, example.heirs, marriages, children, made = made,
        )
    }

    // What the form shows

    /** The people a picker offers, by name, with "(n)" after a name two people share. */
    fun options(includeHolder: Boolean): List<Option> {
        val people = listOf(holderId to holder) + heirs.map { it.id to it.name }
        val named = people.drop(if (includeHolder) 0 else 1).filter { it.second.isNotBlank() }
        return named.mapIndexed { i, (id, name) ->
            val shared = named.count { it.second.trim() == name.trim() } > 1
            Option(id, if (shared) "${name.trim()} (${i + 1})" else name.trim())
        }
    }

    fun name(id: String): String? = if (id == holderId) holder.trim() else heirs.firstOrNull { it.id == id }?.name?.trim()

    /** The inheritance question for a link, the engine's own words. */
    fun question(link: ChildLink) =
        eligibilityQuestion(name(link.child) ?: "this child", name(link.parent) ?: "this parent")

    /** The death date, or two dates joined with "to", as the first and last possible day. */
    val deathSpan: Pair<String, String>?
        get() {
            val match = deathPattern.matchEntire(death.trim()) ?: return null
            val from = match.groupValues[1]
            return from to match.groupValues[2].ifEmpty { from }
        }

    /** A person's name as the marriage messages give it: an unnamed first holder is "First holder". */
    private fun personName(id: String): String =
        if (id == holderId) holder.trim().ifEmpty { "First holder" } else name(id).orEmpty()

    /**
     * A marriage entered twice, in the web's words (7ca398b on main): an entry error, shown beside
     * the marriage rows and on "Work out shares", with nothing sent to the engine. Null when no two
     * rows marry the same two people.
     */
    val duplicateMarriage: String?
        get() = repeatedMarriage(marriages)?.let {
            "${personName(it.partner)} and ${personName(it.spouse)} are in more than one marriage row. Enter each marriage once."
        }

    /** The first holder's own marriages: the ones their death counts. */
    private val holderMarriages: List<Marriage> get() = marriages.filter { it.partner == holderId }

    /** A spouse entered with two different sexes in two marriages, by id, as the page's `sexConflict` finds it. */
    private val sexConflict: String?
        get() {
            val sexes = mutableMapOf<String, String>()
            return marriages.firstOrNull { row ->
                if (row.spouse.isEmpty() || row.sex.isEmpty()) return@firstOrNull false
                val known = sexes.getOrPut(row.spouse) { row.sex }
                known != row.sex
            }?.spouse
        }

    /**
     * Who outlived the first holder and whether the election is asked ([OwnFamilyStatus]), from
     * their own marriages, when the death date is whole and none of those is entered twice. A
     * duplicate among the heirs' marriages doesn't touch it, as on the page since 2c8c1f7.
     */
    fun status(eras: List<ElectionEra>): OwnFamilyStatus.Result? {
        val (from, to) = deathSpan ?: return null
        if (repeatedMarriage(holderMarriages) != null) return null
        val eraNeedsElection = eras.any { it.start <= from && (it.end == null || to < it.end) }
        return OwnFamilyStatus.of(holderId, from to to, eraNeedsElection, heirs, holderMarriages, children)
    }

    /** Whether the widow's election is asked: only when the engine would read the answer. */
    fun electionNeeded(eras: List<ElectionEra>): Boolean = status(eras)?.electionNeeded ?: false

    // The calls

    /** Every field the web marks required has a value. */
    val complete: Boolean
        get() = listOf(holder, tract, share, death).none { it.isEmpty() } &&
            heirs.all { it.name.isNotEmpty() && it.evidence != null && it.day.isNotEmpty() } &&
            marriages.all { it.partner.isNotEmpty() && it.spouse.isNotEmpty() && it.sex.isNotEmpty() } &&
            children.all { it.child.isNotEmpty() && it.parent.isNotEmpty() }

    /**
     * Whether "Work out shares" can be pressed: every required field has a value, or a marriage is
     * entered twice, which the page reports on the press even with a field still empty.
     */
    val submittable: Boolean
        get() = complete || duplicateMarriage != null

    /**
     * The web's checks in the web's order, then the calls. A marriage entered twice is reported
     * first, before an empty field, as the page reports it. A date in the right shape that is not
     * a real day is refused as bad_value at its own call, as the engine refuses it there: the
     * first holder's dates at the first call, an heir's at that heir's call ([Calls.stop]), so a
     * refusal at an earlier call comes first.
     */
    fun check(electionEras: List<ElectionEra>): Checked {
        duplicateMarriage?.let { return Checked.Message(it) }
        if (!complete) return Checked.Incomplete
        if (holder.isBlank() || tract.isBlank() || heirs.any { it.name.isBlank() }) return Checked.Message(namesMessage)
        val (fromText, toText) = deathSpan ?: return Checked.Message(deathMessage)
        val parts = sharePattern.matchEntire(share.trim()) ?: return Checked.Message(shareMessage)
        if (heirs.any { !dayPattern.matches(it.day) }) return Checked.Message(dayMessage)
        if (marriages.any { it.partner == it.spouse }) return Checked.Message(twoPeopleMessage)
        sexConflict?.let { return Checked.Message("Choose the same sex for ${personName(it)} in each marriage.") }
        if (children.any { it.eligible == false }) return Checked.Refused(childNotEligible)
        if (children.any { it.eligible == null }) return Checked.Refused(inheritanceUnconfirmed)
        val from = civilDate(fromText) ?: return Checked.Refused("bad_value")
        val to = civilDate(toText) ?: return Checked.Refused("bad_value")

        val needed = electionNeeded(electionEras)
        val entries = mutableListOf<StoreRunner.Entry>(
            StoreRunner.Entry.Person(
                Edit.Person(
                    holderId, holder.trim(), died = Edit.DateRange(from, to),
                    spouseElection = if (needed && election.isNotEmpty()) election else null,
                ),
            ),
            StoreRunner.Entry.Holding(
                Edit.Holding(holderId, tractId, tract.trim(), parts.groupValues[1], parts.groupValues[2]),
            ),
        )
        var stop: String? = null
        for (heir in heirs) {
            val day = civilDate(heir.day)
            val end = civilDate(heir.diedTo ?: heir.day)
            if (day == null || end == null) {
                stop = "bad_value"
                break
            }
            val sex = marriages.firstOrNull { it.spouse == heir.id }?.sex
            entries += StoreRunner.Entry.Person(
                if (heir.evidence == Evidence.Alive) Edit.Person(heir.id, heir.name.trim(), aliveOn = day, sex = sex)
                else Edit.Person(heir.id, heir.name.trim(), died = Edit.DateRange(day, end), sex = sex),
            )
        }
        if (stop == null) {
            entries += marriages.map { StoreRunner.Entry.Marriage(it.partner, it.spouse) }
            entries += children.map { StoreRunner.Entry.Child(it.child, it.parent) }
        }
        return Checked.Ready(Calls(entries, children.map { Settle.ChildLink(it.child, it.parent) }, stop))
    }

    companion object {
        /** The person and tract ids the web uses. */
        const val holderId = "first-holder"
        const val tractId = "tract"
        const val inheritanceUnconfirmed = "inheritance_unconfirmed"
        const val childNotEligible = "child_not_eligible"

        const val namesMessage = "Enter a name or role for each person and a name for the tract."
        const val deathMessage = "Enter the death date as YYYY-MM-DD, or join two dates with \"to\"."
        const val shareMessage = "Enter the share as a fraction, such as 1/1."
        /** The phone's evidence date is typed, where the web's is a date input that only takes a date. */
        const val dayMessage = "Enter each evidence date as YYYY-MM-DD."
        const val failedMessage = "The family could not be worked out. Your entered facts are still here."
        const val courtExample = "Try the 1899 court death"
        /** The line shown once the court example is loaded, in the web's words. */
        const val courtExampleLine = "Filled from the 1899 court record. Answer the widow's election, then work out shares."

        const val twoPeopleMessage = "A marriage needs two different people."

        /**
         * The first row whose two people an earlier row already married, in either order, as the
         * page's `repeatedMarriage` finds it. One person can be in two marriages to different people.
         */
        private fun repeatedMarriage(rows: List<Marriage>): Marriage? {
            val seen = mutableSetOf<Set<String>>()
            return rows.firstOrNull { it.partner.isNotEmpty() && it.spouse.isNotEmpty() && !seen.add(setOf(it.partner, it.spouse)) }
        }

        fun eligibilityQuestion(child: String, parent: String) =
            "Is $child a birth child able to inherit from $parent: not adopted out, not born outside the marriage" +
                " without proof, not the parent's killer?"

        private val deathPattern = Regex("""(\d{4}-\d{2}-\d{2})(?:\s+to\s+(\d{4}-\d{2}-\d{2}))?""")
        private val sharePattern = Regex("""(\d+)\s*/\s*(\d+)""")
        private val dayPattern = Regex("""\d{4}-\d{2}-\d{2}""")
    }
}
