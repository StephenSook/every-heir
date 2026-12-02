package com.stephensookra.everyheir.engine

import android.content.res.AssetManager
import java.io.FileNotFoundException

/**
 * The engine's shared statements, read from the app's `cypher/` assets. The build copies every
 * `.cypher` file in the repo's `cypher/` folder there byte for byte, and a check compares the
 * two. The app writes no Cypher of its own.
 */
object BundledCypher {
    /** The assets have no `cypher/<name>.cypher`. */
    class Missing(val name: String) : Exception("missing statement cypher/$name.cypher")

    fun text(assets: AssetManager, name: String): String =
        try {
            assets.open("cypher/$name.cypher").use { it.readBytes().toString(Charsets.UTF_8) }
        } catch (e: FileNotFoundException) {
            throw Missing(name)
        }
}
