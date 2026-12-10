package com.stephensookra.everyheir.engine

import android.content.res.AssetManager
import com.stephensookra.everyheir.core.Json
import com.stephensookra.everyheir.core.StateFamily
import com.stephensookra.everyheir.core.StateRuleBook
import com.stephensookra.everyheir.core.StateStop
import com.stephensookra.everyheir.core.StateWorksheet
import com.stephensookra.everyheir.core.StateWorksheets
import java.math.BigInteger
import java.security.MessageDigest

/**
 * Land in the eight states, on the phone: the core's state engine reading the same rule files the
 * web page reads, bundled into the app's assets (states/). Nothing here touches the network.
 */
internal object StateLand {
    /** The worked example the web page opens: a family made for the calculation, with no court case. */
    data class Worked(val asOf: String, val basis: String, val family: StateFamily)

    sealed interface Read {
        data class Shares(val worksheet: StateWorksheet) : Read
        /** The date or the family was refused as a whole, as the web's state_read_refused. */
        data class Refused(val codes: List<String>, val messages: List<String>) : Read
    }

    @Volatile private var loaded: StateRuleBook? = null

    private fun AssetManager.text(path: String) = open(path).bufferedReader().use { it.readText() }

    /**
     * The rule book, once. The Georgia rules come from the rules-only export, which must match the
     * SHA-256 the bundled data/MANIFEST.sha256 pins for it, as the web checks its copy.
     */
    fun book(assets: AssetManager): StateRuleBook = loaded ?: synchronized(this) {
        loaded ?: run {
            val export = assets.open("states/rules-only.json").use { it.readBytes() }
            val pin = assets.text("data/MANIFEST.sha256").lineSequence()
                .single { it.endsWith("  data/export/rules-only.json") }.substringBefore("  ")
            val actual = MessageDigest.getInstance("SHA-256").digest(export).joinToString("") { "%02x".format(it) }
            check(actual == pin) { "the bundled rules-only export does not match its manifest" }
            StateRuleBook.parse(assets.text("states/state-checks.json"), String(export, Charsets.UTF_8)).also { loaded = it }
        }
    }

    fun worked(assets: AssetManager): Worked {
        val root = Json.parse(assets.text("states/state-worked-example.json")) as Map<*, *>
        return Worked(root["as_of"] as String, root["basis"] as String, StateFamily.fromVector(root["family"]))
    }

    /** A stable name for a family's facts across process restarts: the SHA-256 of their text. */
    fun identity(facts: String): String =
        MessageDigest.getInstance("SHA-256").digest(facts.toByteArray()).joinToString("") { "%02x".format(it) }

    fun read(assets: AssetManager, family: StateFamily, asOf: String): Read = try {
        Read.Shares(StateWorksheets(book(assets)).read(family, asOf))
    } catch (stop: StateStop) {
        Read.Refused(stop.codes, stop.messages)
    }

    /** The words the land page shows for each stop code, before the shared catalog's (web StateLand.tsx). */
    private const val usualShares =
        "Check the estate record for rights that could change the shares. Answer the question about the usual land shares."
    private val reasons = mapOf(
        "fl_homestead" to "Florida has separate rules for a homestead. Ask a Florida probate lawyer.",
        "fl_homestead_unknown" to "Record whether this tract was the person's homestead at death.",
        "fl_descendants_unconfirmed" to "Check which children and later generations each spouse has.",
        "ny_estate_value_required" to "New York uses the value of the estate to find the spouse's share. Ask a New York probate lawyer.",
        "state_descendants_incomplete" to "Check that the list includes all their children, grandchildren and later generations.",
        "state_era_unavailable" to "The state rules here do not cover those death dates.",
        "state_heir_class_unmodeled" to "The state rules here do not cover these heirs.",
        "state_survivorship_unconfirmed" to "The dates do not show whether a person lived long enough to inherit.",
        "state_special_rights_unresolved" to usualShares,
        "sc_ordinary_shares_unconfirmed" to usualShares,
        "tx_ordinary_shares_unconfirmed" to usualShares,
        "va_ordinary_shares_unconfirmed" to usualShares,
        "al_ordinary_shares_unconfirmed" to usualShares,
        "al_parents_unconfirmed" to "Add each parent who could inherit. Enter their dates and link them as children. Answer the question about the parents.",
        "birth_unclear" to "Check the birth date for each child who could receive a share.",
        "as_of_unclear" to "Choose a date before the first possible day of death or on or after the last day.",
    )

    fun reason(code: String, state: String, catalog: Map<String, RefusalCopy>): String =
        if (state == "AL" && code == "state_survivorship_unconfirmed") {
            "Check the dates for each surviving heir. Answer the question about living at least five days after the death."
        } else {
            reasons[code] ?: catalog[code]?.reason ?: "The record does not give enough facts to show shares."
        }

    /**
     * The facts the state rules ask for beyond the Georgia form, for a family entered on "Start your
     * own family": each person's birth, and for each person who died, the answers the web's family
     * form asks (state-family-fields.tsx). Null answers stay unanswered, and the engine stops on them.
     */
    data class Facts(
        val state: String = "FL",
        val born: Map<String, String> = emptyMap(),
        val complete: Map<String, Boolean> = emptyMap(),
        val rights: Map<String, Boolean> = emptyMap(),
        val parents: Map<String, Boolean> = emptyMap(),
        val survival: Map<String, Boolean> = emptyMap(),
        val homestead: Map<String, Boolean> = emptyMap(),
    ) {
        /**
         * The land moved to [next]: the estate answers were given for the old state's rules, so they
         * go, as the web's form clears them (state-family-fields.tsx). Births and complete-family
         * answers stay. The same state keeps everything.
         */
        fun withState(next: String): Facts = if (next == state) this else copy(
            state = next, rights = emptyMap(), parents = emptyMap(), survival = emptyMap(), homestead = emptyMap(),
        )

        /** A birth as typed: a year, a year and month, or a day. Anything else is not a birth date. */
        fun bornRange(id: String): Pair<String, String>? {
            val text = born[id]?.trim().orEmpty()
            if (text.isEmpty()) return null
            return when {
                Regex("[0-9]{4}").matches(text) -> "$text-01-01" to "$text-12-31"
                Regex("[0-9]{4}-[0-9]{2}").matches(text) -> runCatching {
                    val month = java.time.YearMonth.parse(text)
                    "$text-01" to month.atEndOfMonth().toString()
                }.getOrElse { text to text }
                else -> text to text
            }
        }

        val bornProblem: Boolean
            get() = born.values.map { it.trim() }.any { it.isNotEmpty() && !Regex("[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?").matches(it) }

        /**
         * The entered family as the state worksheet takes it, with every holding on land in [state].
         * Each person carries every answer given for them, living or not, as the web's form sends
         * them: Florida, Virginia and Alabama read a living spouse's complete-family answer. The
         * homestead answers are only for people who died, as the web keeps them.
         */
        fun family(calls: OwnFamilyEntry.Calls): StateFamily {
            val people = mutableListOf<StateFamily.Person>()
            val holdings = mutableListOf<StateFamily.Holding>()
            val marriages = mutableListOf<StateFamily.Link>()
            val children = mutableListOf<StateFamily.Link>()
            val deceased = calls.entries.filterIsInstance<StoreRunner.Entry.Person>().filter { it.person.died != null }
                .map { it.person.id }.toSet()
            for (entry in calls.entries) when (entry) {
                is StoreRunner.Entry.Person -> {
                    val p = entry.person
                    people += StateFamily.Person(
                        p.id, p.name, bornRange(p.id), p.died?.let { it.from.toString() to it.to.toString() },
                        p.aliveOn?.toString(), p.sex, p.spouseElection,
                        descendantsComplete = complete[p.id],
                        specialRightsResolved = rights[p.id],
                        alabamaParentsComplete = parents[p.id],
                        alabamaSurvivalConfirmed = survival[p.id],
                    )
                }
                is StoreRunner.Entry.Holding -> {
                    val h = entry.holding
                    val answers = homestead.filterKeys { it in deceased }
                    holdings += StateFamily.Holding(
                        h.person, h.tract, h.tractName, BigInteger(h.num), BigInteger(h.den), state,
                        answers.takeIf { state == "FL" && it.isNotEmpty() },
                    )
                }
                is StoreRunner.Entry.Marriage -> marriages += StateFamily.Link(entry.a, entry.b)
                is StoreRunner.Entry.Child -> children += StateFamily.Link(entry.child, entry.parent)
            }
            return StateFamily(people, children, marriages, emptyList(), holdings)
        }
    }
}
