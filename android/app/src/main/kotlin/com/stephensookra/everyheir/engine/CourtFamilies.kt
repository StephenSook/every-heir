package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.Outcome
import com.stephensookra.everyheir.core.Rational
import java.io.File
import java.security.MessageDigest
import java.time.LocalDate
import org.json.JSONObject

internal data class CourtFamily(val id: String, val title: String)

/** Reads the pinned court exports and replays their deaths in a fresh rules-only store. */
internal class CourtFamilies(private val assets: AssetManager) {
    private val queries = StoreQueries(assets)
    private val runner = StoreRunner(assets)
    private val manifest by lazy { assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() } }

    fun list(): List<CourtFamily> = ids.map { id -> CourtFamily(id, export(id).getString("title")) }

    fun <T> open(
        id: String, target: File, read: (Database, CourtFamily, List<StoreRunner.Death>) -> T,
    ): T {
        val family = export(id)
        return BundledStore.openVerified(assets, target, store = BundledStore.Store.RulesOnly).use { db ->
            db.connect().use { conn ->
                transact(conn, { true }) { enterCourtFacts(queries, conn, family.getJSONObject("facts")) }
            }
            val deaths = runner.replay(db, family.objects("deaths").map { it.getString("person") })
            read(db, CourtFamily(id, family.getString("title")), deaths)
        }
    }

    /** The family's pinned export. */
    fun exportOf(id: String): JSONObject = export(id)

    /** [Companion.verdict], with this runner's owners read. */
    fun verdict(family: JSONObject, db: Database, replay: List<StoreRunner.Death>): String? =
        verdict(family, db, replay, runner::owners)

    private fun export(id: String): JSONObject {
        require(id in ids)
        val path = "data/export/$id.json"
        val bytes = assets.open(path).use { it.readBytes() }
        val export = checkNotNull(verified(bytes, manifest, path)) { "The manifest does not pin this copy of $path." }
        check(export.getString("family_id") == id) { "The court export has the wrong family id." }
        return export
    }

    companion object {
        const val reedId = "reed-v-norman"
        const val reedTitle = "Reed v. Norman (Ga. 1924)"
        private val ids = listOf(
            "bell-v-carter", "brittain-bros-v-davis", "frady-v-irvin", "gigger-v-white", "hughes-v-heard",
            "jones-v-alexander", "payton-v-johnson", "reed-v-norman", "roach-v-roach",
        )

        /**
         * Null when the replay matches the export: every death settles or stops as the export says,
         * with the same codes, and each tract's owners at each settled death's date are the
         * export's. Otherwise the reason, which the land screen shows as "did not verify".
         */
        fun verdict(
            family: JSONObject, db: Database, replay: List<StoreRunner.Death>,
            owners: (Database.Connection, String, LocalDate) -> List<StoreRunner.Owner>,
        ): String? {
            val want = family.objects("deaths").map { death ->
                val codes = death.getJSONArray("codes")
                Triple(death.getString("person"), death.getBoolean("settled"), List(codes.length()) { codes.getString(it) })
            }
            val got = replay.map { death ->
                when (val outcome = death.outcome) {
                    is Outcome.Ok -> Triple(death.person, true, emptyList<String>())
                    is Outcome.Refused -> Triple(death.person, false, outcome.reasons.map { it.code })
                }
            }
            if (got != want) return "a death did not settle as the court record's export says"
            val facts = family.getJSONObject("facts")
            val diedTo = facts.objects("people").associate { person ->
                person.getString("id") to if (person.isNull("died_to")) null else person.getString("died_to")
            }
            val tracts = facts.objects("tracts").map { it.getString("id") }
            val expected = family.getJSONObject("expected")
            val dates = got.takeWhile { it.second }.map { diedTo[it.first] ?: return "a settled death has no date" }
            if (dates.toSet() != expected.keys().asSequence().toSet()) {
                return "the owners read back differ from the export's"
            }
            return db.connect().use { conn ->
                dates.firstNotNullOfOrNull { date ->
                    val wantRows = expected.getJSONArray(date).let { rows -> List(rows.length()) { rows.getJSONObject(it) } }
                        .map { row ->
                            listOf(
                                row.getString("tract"), row.getString("owner"), row.getString("num"), row.getString("den"),
                                row.getLong("paths").toString(), row.getBoolean("died_unsettled").toString(),
                            )
                        }
                    val gotRows = tracts.flatMap { tract ->
                        owners(conn, tract, LocalDate.parse(date)).map { owner ->
                            listOf(
                                tract, owner.id, owner.num, owner.den, owner.paths.toString(), owner.diedUnsettled.toString(),
                            )
                        }
                    }
                    if (gotRows != wantRows) "the owners read back differ from the export's" else null
                }
            }
        }

        /** Read JSON only after the bytes match the pin for this exact path. */
        fun verified(bytes: ByteArray, manifest: String, path: String): JSONObject? {
            val pinned = runCatching { BundledStore.pinnedDigest(manifest, path) }.getOrNull() ?: return null
            return if (MessageDigest.getInstance("SHA-256").digest(bytes).hex() == pinned) {
                JSONObject(bytes.decodeToString())
            } else null
        }
    }
}

/** Enters the export's facts before replay freezes them. The caller owns the transaction. */
internal fun enterCourtFacts(queries: StoreQueries, conn: Database.Connection, facts: JSONObject) {
    for (p in facts.objects("people")) {
        val params = listOf(
            "id", "name", "born_from", "born_to", "died_from", "died_to", "alive_on", "sex", "spouse_election",
        ).associateWith { if (p.isNull(it)) null else p.getString(it) }
        queries.run(conn, "add_person", params)
    }
    for (link in facts.objects("child_of")) {
        queries.run(conn, "add_child", mapOf("child" to link.getString("child"), "parent" to link.getString("parent")))
    }
    for ((key, statement) in listOf("married" to "add_marriage", "died_with" to "add_simultaneous_death")) {
        for (pair in facts.objects(key)) {
            queries.run(conn, statement, mapOf("a" to pair.getString("a"), "b" to pair.getString("b")))
        }
    }

    val names = facts.objects("tracts").associate { it.getString("id") to it.getString("name") }
    for (held in facts.objects("held")) {
        val tract = held.getString("tract")
        val num = Rational.wireInteger(held.getString("num")).longValueExact()
        val den = Rational.wireInteger(held.getString("den")).longValueExact()
        queries.run(conn, "add_holding", mapOf(
            "person" to held.getString("person"), "tract" to tract, "tract_name" to names.getValue(tract),
            "num" to num, "den" to den,
        ))
    }
}

private fun JSONObject.objects(key: String) = getJSONArray(key).let { array ->
    (0 until array.length()).map { array.getJSONObject(it) }
}
