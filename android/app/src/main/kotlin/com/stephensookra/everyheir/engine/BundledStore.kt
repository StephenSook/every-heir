package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.Reason
import java.io.File
import java.io.InputStream
import java.security.DigestOutputStream
import java.security.MessageDigest

/** Copies a bundled store into a new file and proves its bytes before a caller opens it. */
object BundledStore {
    private val manifestLine = Regex("([0-9a-f]{64})  (.+)")

    /** A shipped store, by the asset path the manifest names it with. */
    enum class Store(val asset: String) {
        /** The court families. */
        Court("data/every-heir.rl"),

        /** The rules and no family: a person's own family is entered into a copy of it. */
        RulesOnly("data/rules-only.rl"),
    }

    class Unverified(val reason: Reason) : IllegalStateException(reason.message)

    fun openVerified(
        assets: AssetManager,
        target: File,
        readOnly: Boolean = false,
        store: Store = Store.Court,
    ): Database {
        val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        copyVerified(target, pinnedDigest(manifest, store)) { assets.open(store.asset) }
        return if (readOnly) Database.openReadOnly(target.path) else Database.open(target.path)
    }

    internal fun copyVerified(target: File, expected: String, source: () -> InputStream) {
        check(target.createNewFile()) { "the working copy already exists" }
        try {
            val digest = MessageDigest.getInstance("SHA-256")
            source().use { input ->
                DigestOutputStream(target.outputStream(), digest).use { output -> input.copyTo(output) }
            }
            val actual = digest.digest().hex()
            if (actual != expected) unverified("the bundled store's SHA-256 is $actual, and the manifest pins $expected")
        } catch (error: Throwable) {
            if (!target.delete()) error.addSuppressed(IllegalStateException("could not remove unverified working copy"))
            throw error
        }
    }

    internal fun pinnedDigest(manifest: String, store: Store = Store.Court): String = pinnedDigest(manifest, store.asset)

    /** The SHA-256 the manifest pins for [asset], the path it names the file by. */
    internal fun pinnedDigest(manifest: String, asset: String): String {
        val entries = mutableMapOf<String, String>()
        for (line in manifest.split('\n').filter { it.isNotEmpty() }) {
            val (digest, path) = manifestLine.matchEntire(line)?.destructured
                ?: unverified("the store's manifest could not be read")
            if (entries.put(path, digest) != null) unverified("the store's manifest could not be read")
        }
        return entries[asset] ?: unverified("the manifest does not name $asset")
    }

    private fun unverified(message: String): Nothing = throw Unverified(Reason("store_not_verified", message))
}

internal fun ByteArray.hex(): String = joinToString("") { "%02x".format(it) }
