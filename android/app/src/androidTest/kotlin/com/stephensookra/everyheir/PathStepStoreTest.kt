package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.BundledStore
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Row
import com.stephensookra.everyheir.engine.TransferRows
import com.stephensookra.everyheir.engine.buildTransfers
import com.stephensookra.everyheir.engine.strings
import java.nio.file.Files
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class PathStepStoreTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext

    @Test
    fun eachReedPathStepCarriesTheRecordedDeathRangeAndRuleEra() {
        val reed = export("export/reed-v-norman.json")
        val people = reed.getJSONObject("facts").getJSONArray("people").objects().associateBy { it.getString("id") }
        val deaths = reed.getJSONArray("deaths").objects().associateBy { it.getString("person") }
        val nodes = export("rules-export/rules-only.json").getJSONObject("store").getJSONArray("nodes")
        val rules = nodes.objects().filter { it.getJSONArray("labels").optString(0) == "Rule" }
            .map { it.getJSONObject("properties") }.associateBy { it.getString("id") }

        FamilyStore(app.assets, app.cacheDir).use { store ->
            val land = store.open().days.single { it.day.toString() == "1920-12-31" }
            val paths = land.holdings.single { it.owner.id == "jc-reed" }.paths
            assertEquals(listOf(1, 2), paths.map { it.transfers.size })
            for (step in paths.flatMap { it.transfers }) {
                val person = people.getValue(step.from)
                val era = deaths.getValue(step.from).getString("era")
                assertEquals(person.getString("died_from"), step.death.from.toString())
                assertEquals(person.getString("died_to"), step.death.to.toString())
                assertEquals(era, step.era.id)
                assertEquals(rules.getValue(era).getString("title"), step.era.title)
            }
        }
    }

    @Test
    fun aMissingRuleTitleThrows() {
        val rows = courtRows()
        val nodes = rows.nodes.withNodeProps("Rule", "ga-1863-widow-elects") { it + ("title" to " ") }
        val error = assertThrows(IllegalStateException::class.java) {
            buildTransfers(rows.copy(nodes = nodes))
        }
        assertEquals("Missing rule title for ga-1863-widow-elects.", error.message)
    }

    @Test
    fun aMissingPersonDeathRangeThrowsEvenWithDatesOnTheEdge() {
        val rows = courtRows()
        val nodes = rows.nodes.withNodeProps("Person", "jj-reed") { it - "died_from" }
        val error = assertThrows(IllegalStateException::class.java) {
            buildTransfers(rows.copy(nodes = nodes))
        }
        assertEquals("Missing death range for jj-reed.", error.message)
    }

    @Suppress("UNCHECKED_CAST")
    private fun List<Row>.withNodeProps(label: String, id: String, change: (Row) -> Row): List<Row> {
        val node = single { label in it.strings("labels") && (it.getValue("props") as Map<*, *>)["id"] == id }
        val replacement = node + ("props" to change(node.getValue("props") as Row))
        return map { if (it === node) replacement else it }
    }

    private fun courtRows(): TransferRows {
        val directory = Files.createTempDirectory(app.cacheDir.toPath(), "path-steps-").toFile()
        try {
            val rows = FamilyStore(app.assets, app.cacheDir).use { store ->
                BundledStore.openVerified(app.assets, directory.resolve("court.rl"), readOnly = true).use { db ->
                    db.connect().use { conn -> store.readTransferRows(conn) }
                }
            }
            buildTransfers(rows)
            return rows
        } finally {
            directory.deleteRecursively()
        }
    }

    private fun export(path: String): JSONObject =
        instrumentation.context.assets.open(path).bufferedReader().use { JSONObject(it.readText()) }

    private fun JSONArray.objects(): List<JSONObject> = List(length(), ::getJSONObject)
}
