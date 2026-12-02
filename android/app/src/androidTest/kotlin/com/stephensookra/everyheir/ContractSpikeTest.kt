package com.stephensookra.everyheir

import ai.relatedb.Database
import ai.relatedb.RelateException
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.BundledCypher
import java.io.File
import java.io.FileNotFoundException
import java.util.UUID
import java.util.zip.ZipInputStream
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The N1 contract spike: what the phone app needs from relate-android, asked on the emulator.
 *
 * Input: a store the Python engine wrote and settled from the committed Reed v. Norman family
 * (a Relate store folder, carrying the ontology the engine applied and its preview opt-in), and
 * the figures the engine read back from it. The build puts them in this test APK's assets from
 * -PeveryheirFixtureDir, the store folder as court.zip. Every statement here is a bundled one
 * from cypher/.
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

    /** A private copy of the fixture store folder, unpacked from court.zip, so a test may write to it. */
    private fun workingCopy(): String {
        val dir = File(instrumentation.targetContext.cacheDir, "spike-${UUID.randomUUID()}")
        check(dir.mkdirs())
        workDirs += dir
        val root = dir.canonicalFile
        var files = 0
        ZipInputStream(testAssets.open("fixtures/court.zip")).use { zip ->
            generateSequence { zip.nextEntry }.forEach { entry ->
                val target = File(root, entry.name).canonicalFile
                check(target.path.startsWith(root.path + File.separator)) { "a zip entry outside the copy: ${entry.name}" }
                if (entry.isDirectory) {
                    target.mkdirs()
                } else {
                    checkNotNull(target.parentFile).mkdirs()
                    target.outputStream().use { zip.copyTo(it) }
                    files++
                }
            }
        }
        val store = File(root, "court")
        check(files > 0) { "court.zip holds no files" }
        check(File(store, ".relate/schema/ontology.json").isFile) { "the copy lost the store's schema" }
        return store.absolutePath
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

    // (a) a copied store opens writable

    @Test
    fun aCopiedStoreOpensWritableAndCommitsAWrite() {
        val fx = fixture()
        withConnection(Database.open(workingCopy())) { conn ->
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
        withConnection(Database.openReadOnly(workingCopy())) { conn ->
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
        withConnection(Database.open(workingCopy())) { conn ->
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
        withConnection(Database.open(workingCopy())) { conn ->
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

    // (f) the store carries its ontology: it opens both ways and its constraints hold

    @Test
    fun theStoreCarriesItsOntologyOpensBothWaysAndKeepsItsConstraints() {
        val fx = fixture()
        val today = fx.holding("today")
        withConnection(Database.openReadOnly(workingCopy())) { conn ->
            assertEquals(today.owners, holdings(conn, fx.tract, today.asOf))
        }
        withConnection(Database.open(workingCopy())) { conn ->
            conn.begin()
            clearDerived(conn)
            fx.settlements.forEach { writeShares(conn, it) }
            val rewritten = holdings(conn, fx.tract, today.asOf)
            conn.commit()
            assertEquals(today.owners, rewritten)

            // The ontology's uniqueness constraint on a person's id is what refuses a second
            // person with an id already entered: the engine's duplicate_person. It must hold here.
            val entered = fx.settlements.first().x
            val error = assertThrows(RelateException::class.java) {
                conn.query(statement("add_person"), addPerson(entered))
            }
            assertTrue(error.code, error.code.endsWith(".ConstraintValidationFailed"))
        }
    }

    /** The bundled add_person statement's parameters, for a person with only an id and a name. */
    private fun addPerson(id: String): Map<String, Any?> = mapOf(
        "id" to id, "name" to "a second entry", "born_from" to null, "born_to" to null,
        "died_from" to null, "died_to" to null, "alive_on" to null, "sex" to null,
        "spouse_election" to null,
    )
}
