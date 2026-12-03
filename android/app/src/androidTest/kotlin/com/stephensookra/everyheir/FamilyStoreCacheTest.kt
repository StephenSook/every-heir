package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.FamilyStore
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FamilyStoreCacheTest {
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
