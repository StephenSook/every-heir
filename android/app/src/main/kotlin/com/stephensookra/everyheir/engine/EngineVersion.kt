package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager

/**
 * The Relate version the app is running on, read from the engine itself through the shared
 * statement `cypher/engine_version.cypher`.
 */
object EngineVersion {
    fun read(connection: Database.Connection, assets: AssetManager): String {
        val rows = connection.query(BundledCypher.text(assets, "engine_version")).rows()
        check(rows.size == 1 && rows[0].size == 1) { "engine_version returned ${rows.size} rows" }
        return rows[0][0] as String
    }

    /** The text of the engine cell. Opens an in-memory store, reads, and closes it. */
    fun line(assets: AssetManager): String =
        try {
            val database = Database.open(":memory:")
            try {
                database.connect().use { "RELATE ${read(it, assets)}" }
            } finally {
                database.close()
            }
        } catch (e: BundledCypher.Missing) {
            "version statement missing"
        } catch (e: Exception) {
            "engine error: ${e.javaClass.simpleName}: ${e.message}"
        }
}
