package com.stephensookra.everyheir.core

import java.math.BigInteger

/**
 * A family for the state worksheet, as the web's StateFamily holds it (state-worksheet.ts). Dates
 * stay as entered text until the worksheet enters them, so a bad date is refused there, as the web
 * refuses it, rather than here.
 */
data class StateFamily(
    val people: List<Person>,
    val children: List<Link>,
    val marriages: List<Link>,
    val simultaneousDeaths: List<Link> = emptyList(),
    val holdings: List<Holding>,
    /** The deaths to work out, in order. Null: every recorded death, in the store's death order. */
    val deaths: List<String>? = null,
) {
    /** A pair of people: (child, parent) for a child link, (a, b) for a marriage or a simultaneous death. */
    data class Link(val first: String, val second: String)

    data class Person(
        val id: String,
        val name: String,
        val born: Pair<String, String>? = null,
        val died: Pair<String, String>? = null,
        val aliveOn: String? = null,
        val sex: String? = null,
        val spouseElection: String? = null,
        val descendantsComplete: Boolean? = null,
        val specialRightsResolved: Boolean? = null,
        // Read only on Alabama land, as the web passes them only there.
        val alabamaParentsComplete: Boolean? = null,
        val alabamaSurvivalConfirmed: Boolean? = null,
    )

    data class Holding(
        val person: String,
        val tract: String,
        val tractName: String,
        val num: BigInteger,
        val den: BigInteger,
        /** Null means Georgia, as the web reads a holding with no state. */
        val state: String? = null,
        /** Florida only: whether the tract was each named person's homestead at death. */
        val homestead: Map<String, Boolean>? = null,
    )

    companion object {
        /**
         * A family in the vector form (vectors/states.json and the worked example): a year or a
         * year-month stands for its first and last days, and a share is a two-number list. This is
         * the web's vectorFamily.
         */
        fun fromVector(family: Any?): StateFamily {
            val f = family.asObject("family")
            return StateFamily(
                people = f.objects("people").map { p ->
                    Person(
                        p.text("id"), p.text("name"), p["born"]?.let { range(it) }, p["died"]?.let { range(it) },
                        p.optionalText("alive_on"), p.optionalText("sex"), p.optionalText("spouse_election"),
                        p.optionalFlag("descendants_complete"), p.optionalFlag("special_rights_resolved"),
                        p.optionalFlag("alabama_parents_complete"), p.optionalFlag("alabama_survival_confirmed"),
                    )
                },
                children = f.objects("children").map { Link(it.text("child"), it.text("parent")) },
                marriages = f.objects("marriages").map { Link(it.text("a"), it.text("b")) },
                simultaneousDeaths = (f["simultaneous_deaths"] as List<*>?).orEmpty().map {
                    val pair = it.asObject("simultaneous death").strings("people")
                    require(pair.size == 2) { "a simultaneous death names two people" }
                    Link(pair[0], pair[1])
                },
                holdings = f.objects("holdings").map { h ->
                    val share = h.list("share").map { (it as Json.Number).integer }
                    require(share.size == 2) { "a share is two numbers" }
                    Holding(
                        h.text("person"), h.text("tract"), h.text("tract_name"), share[0], share[1], h.optionalText("state"),
                        (h["homestead"] as Map<*, *>?)?.entries?.associate { (k, v) -> k as String to (v as Boolean) },
                    )
                },
                deaths = (f["deaths"] as List<*>?)?.map { it as String },
            )
        }

        private fun range(value: Any): Pair<String, String> {
            val (first, last) = when (value) {
                is String -> value to value
                is List<*> -> {
                    require(value.size == 2) { "a date range is two dates" }
                    value[0] as String to value[1] as String
                }
                else -> throw Json.Malformed("a date must be text or a pair")
            }
            return dateEdge(first, false) to dateEdge(last, true)
        }

        private fun dateEdge(value: String, last: Boolean): String = when (value.length) {
            4 -> value + if (last) "-12-31" else "-01-01"
            7 -> {
                val month = java.time.YearMonth.parse(value)
                if (last) month.atEndOfMonth().toString() else "$value-01"
            }
            else -> value
        }
    }
}
