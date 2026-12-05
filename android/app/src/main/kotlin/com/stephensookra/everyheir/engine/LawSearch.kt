package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.terms
import java.io.File
import java.nio.file.Files

internal data class LawMatch(
    val quoteId: String, val era: String, val quote: StatuteQuote,
    val start: CivilDate, val end: CivilDate?, val unused: String?,
)

internal data class LawSearchResult(val sent: String?, val matches: List<LawMatch> = emptyList())

/** Searches the pinned rules-only store. Only the family worker calls this. */
internal class LawSearch(private val assets: AssetManager, private val cache: File) {
    private val queries = StoreQueries(assets)
    private var metadata: Map<Pair<String, String>, LawMatch>? = null

    fun search(text: String): LawSearchResult {
        val sent = terms(text) ?: return LawSearchResult(null)
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-search-").toFile()
        try {
            return BundledStore.openVerified(
                assets, dir.resolve("rules-only.rl"), readOnly = true, store = BundledStore.Store.RulesOnly,
            ).use { db ->
                db.connect().use { conn ->
                    val quotes = metadata ?: readMetadata(conn).also { metadata = it }
                    val matches = queries.run(conn, "search_quotes", mapOf("q" to sent)).map { row ->
                        val match = quotes.getValue(row.text("era") to row.text("quote"))
                        check(row.text("cite") == match.quote.cite && row.text("source") == match.quote.url) {
                            "The search result's source does not match the stored quote."
                        }
                        match
                    }
                    LawSearchResult(sent, matches)
                }
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    private fun readMetadata(conn: Database.Connection): Map<Pair<String, String>, LawMatch> {
        val nodes = queries.run(conn, "store_nodes").associateBy { it.properties().text("id") }
        val matches = mutableMapOf<Pair<String, String>, LawMatch>()
        for (edge in queries.run(conn, "store_relationships")) {
            if (edge.text("type") !in setOf("QUOTES", "STATED_BY")) continue
            val era = edge.text("start")
            val quoteId = edge.properties().text("id")
            val ruleNode = nodes.getValue(era)
            val rule = ruleNode.properties()
            val quote = nodes.getValue(edge.text("end")).properties()
            val unused = (rule["gap_code"] as String?) ?: when {
                !rule.flag("verified") -> if ("Rule" in ruleNode.strings("labels")) "unverified_era"
                    else "unverified_survivorship_rule"
                !rule.flag("person_checked") -> "not_person_checked"
                else -> null
            }
            val match = LawMatch(
                quoteId, era, StatuteQuote(quote.text("reading_text"), quote.text("cite"), quote.text("text"), quote.text("url")),
                requireNotNull(rule["start"] as CivilDate?), rule["end_before"] as CivilDate?, unused,
            )
            check(matches.put(era to quoteId, match) == null) { "The store repeats a rule's quote id." }
        }
        return matches
    }

    @Suppress("UNCHECKED_CAST")
    private fun Row.properties(): Row = getValue("props") as Row
}
