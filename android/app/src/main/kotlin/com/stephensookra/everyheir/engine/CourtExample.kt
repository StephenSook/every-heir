package com.stephensookra.everyheir.engine

import android.content.res.AssetManager
import java.security.MessageDigest
import org.json.JSONArray
import org.json.JSONObject

/**
 * "Try the 1899 court death": the court family's export read into the own-family form, as
 * web/src/ui/court-example.ts reads it. The first holding's person is the first holder, with the
 * tract's name, the share and the death range. Their spouses and children are the heirs, each
 * with the export's death date or range, or the date they were known alive. Each marriage
 * carries the export's sex, and each child links to the first holder. The app reads the bundled
 * export only when its SHA-256 matches the one in data/MANIFEST.sha256.
 */
internal data class CourtExample(
    val holder: String,
    val tract: String,
    val share: String,
    val death: String,
    val heirs: List<OwnFamilyEntry.Heir>,
    /** Each spouse's id and sex, as the export records them. */
    val marriages: List<Pair<String, String>>,
    /** Each child of the first holder, by id. */
    val children: List<String>,
    val assumptions: Map<String, List<String>> = emptyMap(),
) {
    companion object {
        /** The asset path, the same path the manifest names the file by. */
        const val asset = "data/export/reed-v-norman.json"

        /** The court family's example, or null when the bundled copy is not the pinned one. */
        fun read(assets: AssetManager): CourtExample? {
            val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
            return verified(assets.open(asset).use { it.readBytes() }, manifest)
        }

        fun verified(bytes: ByteArray, manifest: String): CourtExample? {
            val pinned = runCatching { BundledStore.pinnedDigest(manifest, asset) }.getOrNull() ?: return null
            if (MessageDigest.getInstance("SHA-256").digest(bytes).hex() != pinned) return null
            val export = JSONObject(bytes.decodeToString())
            val assumptions = export.optJSONArray("deaths")?.objects().orEmpty().mapNotNull { death ->
                val lines = death.optJSONArray("assumptions") ?: return@mapNotNull null
                death.getString("person") to List(lines.length()) { lines.getString(it) }
            }.toMap()
            return of(export.getJSONObject("facts"))?.copy(assumptions = assumptions)
        }

        fun of(facts: JSONObject): CourtExample? {
            val holding = facts.getJSONArray("held").objects().firstOrNull() ?: return null
            val people = facts.getJSONArray("people").objects().associateBy { it.getString("id") }
            val holder = people[holding.getString("person")] ?: return null
            val tract = facts.getJSONArray("tracts").objects().firstOrNull { it.getString("id") == holding.getString("tract") }
                ?: return null
            val id = holder.getString("id")
            val spouses = facts.getJSONArray("married").objects().mapNotNull {
                when (id) {
                    it.getString("a") -> it.getString("b")
                    it.getString("b") -> it.getString("a")
                    else -> null
                }
            }
            val children = facts.getJSONArray("child_of").objects().filter { it.getString("parent") == id }
                .map { it.getString("child") }
            val heirs = (spouses + children).distinct().map { heir ->
                val person = people[heir] ?: return null
                val died = person.text("died_from")
                val alive = person.text("alive_on")
                when {
                    died != null -> OwnFamilyEntry.Heir(
                        heir, person.getString("name"), OwnFamilyEntry.Evidence.Died, died,
                        diedTo = person.text("died_to")?.takeUnless { it == died },
                    )
                    else -> OwnFamilyEntry.Heir(
                        heir, person.getString("name"), alive?.let { OwnFamilyEntry.Evidence.Alive }, alive.orEmpty(),
                    )
                }
            }
            val from = holder.text("died_from")
            val to = holder.text("died_to")
            return CourtExample(
                holder = holder.getString("name"),
                tract = tract.getString("name"),
                share = "${holding.getString("num")}/${holding.getString("den")}",
                death = if (from != null && to != null && from != to) "$from to $to" else from.orEmpty(),
                heirs = heirs,
                marriages = spouses.map { it to (people[it]?.text("sex") ?: "") },
                children = children,
            )
        }

        private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
        private fun JSONObject.text(key: String): String? = if (!has(key) || isNull(key)) null else getString(key)
    }
}
