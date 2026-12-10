package com.stephensookra.everyheir.core

/** The eight states the land page covers, in the web's order, with their names. */
object States {
    val names: Map<String, String> = linkedMapOf(
        "GA" to "Georgia", "FL" to "Florida", "NY" to "New York", "NC" to "North Carolina",
        "SC" to "South Carolina", "TX" to "Texas", "VA" to "Virginia", "AL" to "Alabama",
    )
    const val georgia = "GA"
}

/**
 * One statute line a share can cite, with the text the page reads out ([readingText]) and the
 * text as it sits in the source file ([text]). [key] is `era/id`.
 */
data class Statute(
    val key: String,
    val rule: String,
    val id: String,
    val cite: String,
    val text: String,
    val readingText: String,
    val url: String,
    val sha256: String,
)

/** One dated rule for a state other than Georgia, as web/src/engine/state-checks.json holds it. */
data class StateEra(
    val id: String,
    val title: String,
    val start: CivilDate,
    val endBefore: CivilDate?,
    val verified: Boolean,
    val personChecked: Boolean,
    val problems: List<String>,
    val personProblems: List<String>,
    val gapCode: String?,
    val gapReason: String,
    val spouseMode: String,
    val descendants: String,
    val quotes: List<Statute>,
) {
    /** The release gate: verified, with a recorded check, and not a gap (state-rules.ts releasedEra). */
    val released: Boolean get() = verified && personChecked && gapCode == null
}

/**
 * The rules the state worksheet reads: each other state's eras from the generated state-checks.json,
 * and Georgia's eras, quotes and survivorship rule from the pinned rules-only export, the same two
 * files the web worker reads. No statute text is typed here.
 */
class StateRuleBook(
    val states: Map<String, List<StateEra>>,
    val georgia: GeorgiaRules,
) {
    fun erasFor(state: String): List<StateEra> = states[state] ?: emptyList()

    /** The states the picker may offer: Georgia, then each state with a released era, in the web's order. */
    val worksheetStates: List<String>
        get() = States.names.keys.filter { it == States.georgia || erasFor(it).any { era -> era.released } }

    companion object {
        fun parse(stateChecks: String, rulesOnlyExport: String): StateRuleBook =
            StateRuleBook(parseStates(stateChecks), GeorgiaRules.parse(rulesOnlyExport))

        fun parseStates(text: String): Map<String, List<StateEra>> {
            val root = Json.parse(text).asObject("state checks")
            val states = root.obj("states")
            // Every state the page covers must be in the file: a short file is refused, never read
            // as fewer states.
            val others = States.names.keys - States.georgia
            require(states.keys == others) { "the state rules name ${states.keys.sorted()}, not ${others.sorted()}" }
            return states.entries.associate { (state, eras) ->
                require(state in States.names && state != States.georgia) { "unknown state $state" }
                val read = eras.asList(state).map { it.asObject("era").stateEra() }
                // A state with no era, or an era with no statute line, would drop out of the picker
                // without a word, so it is refused.
                require(read.isNotEmpty()) { "the state rules give $state no era" }
                for (era in read) require(era.quotes.isNotEmpty()) { "the state rules give ${era.id} no statute line" }
                state to read
            }
        }

        private fun JsonObject.stateEra(): StateEra {
            val id = text("id")
            return StateEra(
                id, text("title"), day("start"), optionalText("end_before")?.let { parseDay(it) }, flag("verified"),
                flag("person_checked"), strings("problems"), strings("person_problems"), optionalText("gap_code"),
                text("gap_reason"), text("spouse_mode"), text("descendants"),
                objects("quotes").map { q ->
                    val quoteId = q.text("id")
                    val key = q.text("key")
                    require(key == "$id/$quoteId") { "quote key $key does not name $id/$quoteId" }
                    Statute(key, id, quoteId, q.text("cite"), q.text("text"), q.text("reading_text"), q.text("url"), q.text("sha256"))
                },
            )
        }
    }
}

/** Georgia's rule eras, their quotes and the survivorship rule, read from the rules-only export's store. */
class GeorgiaRules(
    val eras: List<Era>,
    val titles: Map<String, String>,
    val statutes: Map<String, Statute>,
    val survivorship: List<SurvivorshipRule>,
) {
    fun statute(era: String, quote: String): Statute? = statutes["$era/$quote"]

    companion object {
        fun parse(text: String): GeorgiaRules {
            val root = Json.parse(text).asObject("rules-only export")
            require(root.text("set") == "rules-only") { "not the rules-only export" }
            val store = root.obj("store")
            val nodes = store.objects("nodes")
            val links = store.objects("relationships")
            fun labelled(label: String) = nodes.filter { it.strings("labels") == listOf(label) }
            val quotes = labelled("Quote").associate { node ->
                val p = node.obj("properties")
                p.text("id") to p
            }
            val eraQuotes = links.filter { it.text("type") == "QUOTES" }.groupBy { it.text("start") }
            val statutes = LinkedHashMap<String, Statute>()
            val titles = LinkedHashMap<String, String>()
            val eras = labelled("Rule").map { node ->
                val p = node.obj("properties")
                val dates = node.obj("dates")
                val id = p.text("id")
                titles[id] = p.text("title")
                // As death_context.cypher returns them: each era's quotes in id order.
                val cited = eraQuotes[id].orEmpty().map { it.obj("properties").text("id") to it.text("end") }
                    .sortedWith { a, b -> Settle.codePointCompare(a.first, b.first) }
                for ((quoteId, end) in cited) {
                    val q = quotes[end] ?: error("quote $end is missing")
                    statutes["$id/$quoteId"] = Statute(
                        "$id/$quoteId", id, quoteId, q.text("cite"), q.text("text"), q.text("reading_text"),
                        q.text("url"), q.text("sha256"),
                    )
                }
                val floorNum = (p["floor_num"] as Json.Number?)?.integer?.toLong()
                val floorDen = (p["floor_den"] as Json.Number?)?.integer?.toLong()
                // death_context.cypher's floor_quote: the clause that names the floor fraction, when quoted apart.
                val floorQuote = when {
                    floorNum == null || floorDen == null -> null
                    floorNum * 4 == floorDen -> "one-fourth"
                    floorNum * 5 == floorDen -> "one-fifth"
                    else -> null
                }?.takeIf { name -> cited.any { it.first == name } }
                Era(
                    id, p.text("title"), parseDay(dates.text("start")), dates.optionalText("end_before")?.let { parseDay(it) },
                    p.flag("verified"), p.strings("problems"), p.flag("person_checked"), p.strings("person_problems"),
                    p.optionalText("gap_code"), p.optionalText("gap_reason").orEmpty(), p.optionalText("descendants"),
                    p.optionalText("spouse_mode")?.let { mode ->
                        SpouseRule(
                            mode, floorNum ?: 0, floorDen ?: 1, p.flag("requires_election"), p.text("applies_to"),
                            p.list("unsettled_line_counts").map { (it as Json.Number).integer.toInt() }, floorQuote,
                        )
                    },
                    cited.map { it.first },
                )
            }.sortedBy { it.start }
            val stated = links.filter { it.text("type") == "STATED_BY" }
            val survivorship = labelled("SurvivorshipRule").map { node ->
                val p = node.obj("properties")
                val dates = node.obj("dates")
                val link = stated.single { it.text("start") == p.text("id") }
                val q = quotes[link.text("end")] ?: error("quote ${link.text("end")} is missing")
                SurvivorshipRule(
                    p.text("id"), parseDay(dates.text("start")), dates.optionalText("end_before")?.let { parseDay(it) }, p.text("cite"),
                    p.flag("verified"), p.strings("problems"), p.flag("person_checked"), p.strings("person_problems"),
                    q.text("text"), q.text("url"),
                )
            }
            return GeorgiaRules(eras, titles, statutes, survivorship)
        }
    }
}

private fun JsonObject.day(key: String): CivilDate = parseDay(text(key))
private fun parseDay(text: String): CivilDate = civilDate(text) ?: throw Json.Malformed("invalid day $text")
