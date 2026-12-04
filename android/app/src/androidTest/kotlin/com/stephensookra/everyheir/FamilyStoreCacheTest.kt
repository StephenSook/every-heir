package com.stephensookra.everyheir

import androidx.core.content.FileProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.FamilyStore
import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FamilyStoreCacheTest {
    /**
     * The app's own Relate (relate-android 1.5.1) writes stores only as working copies in its cache.
     * None lands where another Relate, a judge or the repo could read it: no store outside the
     * cache, and the one FileProvider (cache/worksheets, for PDFs) refuses a store file.
     */
    @Test
    fun storesTheAppWritesStayInItsCacheAndCannotBeShared() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val cache = Files.createTempDirectory(app.cacheDir.toPath(), "store-scope-test-").toFile()
        try {
            // Read while the store is open: closing it deletes its working copies.
            FamilyStore(app.assets, cache).use { store ->
                store.open()
                val written = cache.walkTopDown().filter { it.isFile && it.extension == "rl" }.toList()
                assertTrue("opening the court family wrote no store", written.isNotEmpty())
                val roots = listOfNotNull(app.dataDir, app.getExternalFilesDir(null), app.externalCacheDir)
                val stores = roots.flatMap { root -> root.walkTopDown().filter { it.isFile && it.extension == "rl" }.toList() }
                val cacheRoot = app.cacheDir.canonicalPath + File.separator
                assertEquals(emptyList<String>(), stores.map { it.canonicalPath }.filterNot { it.startsWith(cacheRoot) })
                assertThrows(IllegalArgumentException::class.java) {
                    FileProvider.getUriForFile(app, "${app.packageName}.worksheets", written.first())
                }
            }
        } finally {
            cache.deleteRecursively()
        }
    }

    @Test
    fun openingCourtFamilyClearsOnlyStaleStoreDirectories() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val cache = Files.createTempDirectory(app.cacheDir.toPath(), "store-cache-test-").toFile()
        try {
            val staleDirectories = listOf("every-heir-stale-test", "every-heir-own-test", "every-heir-eras-test")
                .map { name ->
                    cache.resolve(name).apply {
                        assertTrue(mkdir())
                        resolve("working.rl").writeText("Stale store test fixture")
                    }
                }
            val worksheets = cache.resolve("worksheets").apply { assertTrue(mkdir()) }
            val worksheetFixture = worksheets.resolve("fixture.txt").apply { writeText("Worksheet test fixture") }
            val prefixedFile = cache.resolve("every-heir-file-test.txt").apply { writeText("Cache file test fixture") }

            FamilyStore(app.assets, cache).use { store ->
                val snapshot = store.open()

                staleDirectories.forEach { assertFalse("Stale directory still exists: ${it.name}", it.exists()) }
                assertTrue(worksheets.isDirectory)
                assertEquals("Worksheet test fixture", worksheetFixture.readText())
                assertEquals("Cache file test fixture", prefixedFile.readText())
                assertNull(snapshot.verificationFailure)
            }
        } finally {
            cache.deleteRecursively()
        }
    }
}
