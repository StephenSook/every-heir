package com.stephensookra.everyheir

import ai.relatedb.Database
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.BundledCypher
import java.io.File
import java.io.FileNotFoundException
import java.util.UUID
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The N1 contract spike: what the phone app needs from relate-android, asked on the emulator.
 *
 * Input: a store the Python engine wrote and settled from the committed court family, the
 * figures the engine read back from it, and the same store with the ontology opt-in stored in
 * the file. The build copies them into this test APK's assets from -PeveryheirFixtureDir.
 * Every statement here is a bundled one from cypher/.
 */
@RunWith(AndroidJUnit4::class)
class ContractSpikeTest {
    data class Owner(
        val owner: String,
        val num: String,
        val den: String,
        val paths: Long,
        val diedUnsettled: Boolean,
    )

    data class Share(val heir: String, val num: Long, val den: Long, val quote: String)

    data class Settlement(val x: String, val rule: String, val shares: List<Share>)

    data class Holding(val asOf: String, val owners: List<Owner>)

    class Fixture(json: JSONObject) {
        val tract: String = json.getJSONArray("tracts").getString(0)
        private val owners = json.getJSONObject("owners")
        val settlements: List<Settlement> =
            json.getJSONArray("settlements").let { list ->
                (0 until list.length()).map { i ->
                    val s = list.getJSONObject(i)
                    val shares = s.getJSONArray("shares")
                    Settlement(
                        s.getString("x"),
                        s.getString("rule"),
                        (0 until shares.length()).map { j ->
                            val h = shares.getJSONObject(j)
                            Share(h.getString("heir"), h.getLong("num"), h.getLong("den"), h.getString("quote"))
                        },
                    )
                }
            }

        fun holding(label: String): Holding {
            val h = owners.getJSONObject("$tract@$label")
            val list = h.getJSONArray("owners")
            return Holding(
                h.getString("as_of"),
                (0 until list.length()).map { i ->
                    val o = list.getJSONObject(i)
                    Owner(
                        o.getString("owner"),
                        o.getString("num"),
                        o.getString("den"),
                        o.getLong("paths"),
                        o.getBoolean("died_unsettled"),
                    )
                },
            )
        }
    }

    /** Every figure the spike compares: holdings at both dates and each death's settled flag. */
    data class Snapshot(val today: List<Owner>, val between: List<Owner>, val settled: List<Boolean>)

    private object Abort : RuntimeException("spike abort")

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val appAssets = instrumentation.targetContext.assets
    private val testAssets = instrumentation.context.assets
    private val workDirs = mutableListOf<File>()

    @After
    fun removeCopies() {
        workDirs.forEach { it.deleteRecursively() }
    }

    private fun fixture(): Fixture {
        val text =
            try {
                testAssets.open("fixtures/court.json").bufferedReader().use { it.readText() }
            } catch (e: FileNotFoundException) {
                throw AssertionError("no fixtures in the test APK: build with -PeveryheirFixtureDir=<folder>", e)
            }
        return Fixture(JSONObject(text))
    }

    /** A private copy of a fixture store, so a test may write to it. */
    private fun workingCopy(name: String): String {
        val dir = File(instrumentation.targetContext.cacheDir, "spike-${UUID.randomUUID()}")
        check(dir.mkdirs())
        workDirs += dir
        val copy = File(dir, name)
        testAssets.open("fixtures/$name").use { input -> copy.outputStream().use { input.copyTo(it) } }
        return copy.absolutePath
    }

    private fun statement(name: String) = BundledCypher.text(appAssets, name)

    private fun rows(result: Database.Result): List<Map<String, Any?>> {
        val columns = result.columns()
        return result.rows().map { row -> columns.zip(row).toMap() }
    }

    private fun holdings(conn: Database.Connection, tract: String, asOf: String): List<Owner> =
        rows(conn.query(statement("holdings"), mapOf("tract" to tract, "as_of" to asOf))).map {
            Owner(
                it["owner"] as String,
                it["num"] as String,
                it["den"] as String,
                it["paths"] as Long,
                it["died_unsettled"] as Boolean,
            )
        }

    private fun settled(conn: Database.Connection, x: String): Boolean {
        val found = rows(conn.query(statement("death_context"), mapOf("x" to x)))
        assertEquals("one death_context row for $x", 1, found.size)
        return found[0]["settled"] as Boolean
    }

    private fun clearDerived(conn: Database.Connection) {
        conn.query(statement("clear_derived"))
    }

    private fun writeShares(conn: Database.Connection, s: Settlement) {
        val shares = s.shares.map { mapOf("heir" to it.heir, "num" to it.num, "den" to it.den, "quote" to it.quote) }
        conn.query(statement("write_shares"), mapOf("x" to s.x, "rule" to s.rule, "shares" to shares))
    }

    private fun snapshot(conn: Database.Connection, fx: Fixture) =
        Snapshot(
            holdings(conn, fx.tract, fx.holding("today").asOf),
            holdings(conn, fx.tract, fx.holding("between").asOf),
            fx.settlements.map { settled(conn, it.x) },
        )

    private fun <T> withConnection(database: Database, body: (Database.Connection) -> T): T =
        try {
            database.connect().use(body)
        } finally {
            database.close()
        }

    // (a) a copied .rl opens writable

    @Test
    fun aCopiedStoreOpensWritableAndCommitsAWrite() {
        val fx = fixture()
        withConnection(Database.open(workingCopy("court.rl"))) { conn ->
            val before = snapshot(conn, fx)
            assertEquals(fx.holding("today").owners, before.today)
            assertEquals(fx.settlements.map { true }, before.settled)

            clearDerived(conn)
            assertEquals("the cleared store committed", fx.settlements.map { false }, snapshot(conn, fx).settled)
        }
    }

    // (b) a statement loaded from a bundled file runs, with parameters; the as-of re-read

    @Test
    fun aBundledStatementRunsWithParametersAtBothDates() {
        val fx = fixture()
        val today = fx.holding("today")
        val between = fx.holding("between")
        assertNotEquals("the two dates must differ for this to prove anything", today.owners, between.owners)
        withConnection(Database.openReadOnly(workingCopy("court.rl"))) { conn ->
            assertEquals(today.owners, holdings(conn, fx.tract, today.asOf))
            assertEquals(between.owners, holdings(conn, fx.tract, between.asOf))
        }
    }

    // (d) delete and re-create edges in one write transaction, reads see the writes

    @Test
    fun deleteAndRecreateInOneTransactionSeesItsOwnWrites() {
        val fx = fixture()
        val expected =
            Snapshot(fx.holding("today").owners, fx.holding("between").owners, fx.settlements.map { true })
        withConnection(Database.open(workingCopy("court.rl"))) { conn ->
            conn.begin()
            clearDerived(conn)
            val cleared = snapshot(conn, fx)
            fx.settlements.forEach { writeShares(conn, it) }
            val rewritten = snapshot(conn, fx)
            conn.commit()

            assertEquals("the read saw the delete", fx.settlements.map { false }, cleared.settled)
            assertNotEquals("the read saw the delete", expected.today, cleared.today)
            assertEquals("the read saw the re-created shares", expected, rewritten)
            assertEquals(expected, snapshot(conn, fx))
        }
    }

    // (e) a throw inside the transaction leaves everything unchanged

    @Test
    fun aThrowInsideTheWriteLeavesTheStoreUnchanged() {
        val fx = fixture()
        withConnection(Database.open(workingCopy("court.rl"))) { conn ->
            val before = snapshot(conn, fx)
            conn.begin()
            try {
                clearDerived(conn)
                assertEquals(fx.settlements.map { false }, snapshot(conn, fx).settled)
                throw Abort
            } catch (e: Abort) {
                conn.rollback()
            }
            assertEquals(before, snapshot(conn, fx))
        }
    }

    // (f) a store with the ontology opt-in inside the file opens

    @Test
    fun aStoreWithTheOntologyOptInOpensReadOnlyAndWritable() {
        val fx = fixture()
        val today = fx.holding("today")
        withConnection(Database.openReadOnly(workingCopy("court-ontology.rl"))) { conn ->
            assertEquals(today.owners, holdings(conn, fx.tract, today.asOf))
        }
        withConnection(Database.open(workingCopy("court-ontology.rl"))) { conn ->
            conn.begin()
            clearDerived(conn)
            fx.settlements.forEach { writeShares(conn, it) }
            val rewritten = holdings(conn, fx.tract, today.asOf)
            conn.commit()
            assertEquals(today.owners, rewritten)
        }
    }
}
