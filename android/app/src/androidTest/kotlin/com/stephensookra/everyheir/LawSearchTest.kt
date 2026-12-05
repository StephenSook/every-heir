package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.LawSearch
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LawSearchTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext

    @Test
    fun matchesEverySearchVectorAndTheStoreMetadata() {
        val cases = fixture("vectors/search-terms.json").objects("vectors")
        val store = fixture("rules-export/rules-only.json").getJSONObject("store")
        val nodes = store.objects("nodes").associateBy { it.getJSONObject("properties").getString("id") }
        val edges = store.objects("relationships")
        val search = LawSearch(app.assets, app.cacheDir)
        assertEquals(14, cases.size)
        for (case in cases) {
            val text = case.getString("text")
            val result = search.search(text)
            assertEquals(text, case.optional("sent"), result.sent)
            val found = result.matches.map { it.quoteId to it.era }
            compareFound(text, case, found)
            if (text == "widow") {
                val planted = JSONObject(case.toString())
                planted.getJSONArray("found").getJSONObject(0).put("quote", "planted-wrong-quote")
                assertThrows(AssertionError::class.java) { compareFound(text, planted, found) }
            }
            for (match in result.matches) {
                val node = nodes.getValue(match.era)
                val props = node.getJSONObject("properties")
                val dates = node.getJSONObject("dates")
                val unused = props.optional("gap_code") ?: when {
                    !props.getBoolean("verified") && node.getJSONArray("labels").getString(0) == "SurvivorshipRule" ->
                        "unverified_survivorship_rule"
                    !props.getBoolean("verified") -> "unverified_era"
                    !props.getBoolean("person_checked") -> "not_person_checked"
                    else -> null
                }
                assertEquals(match.era, unused, match.unused)
                assertEquals(match.era, dates.getString("start"), match.start.toString())
                assertEquals(match.era, dates.optional("end_before"), match.end?.toString())
                val link = edges.single {
                    it.getString("start") == match.era && it.getJSONObject("properties").optional("id") == match.quoteId
                }
                val quote = nodes.getValue(link.getString("end")).getJSONObject("properties")
                assertEquals(quote.getString("text"), match.quote.text)
                assertEquals(quote.getString("reading_text"), match.quote.readingText)
                assertEquals(quote.getString("cite"), match.quote.cite)
                assertEquals(quote.getString("url"), match.quote.url)
            }
        }
    }

    private fun compareFound(text: String, case: JSONObject, found: List<Pair<String, String>>) {
        assertEquals(text, case.objects("found").map { it.getString("quote") to it.getString("era") }, found)
    }

    private fun fixture(path: String) =
        instrumentation.context.assets.open(path).bufferedReader().use { JSONObject(it.readText()) }

    private fun JSONObject.objects(key: String) = getJSONArray(key).let { rows ->
        (0 until rows.length()).map { rows.getJSONObject(it) }
    }

    private fun JSONObject.optional(key: String): String? = if (isNull(key)) null else getString(key)
}
