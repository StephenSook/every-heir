package com.stephensookra.everyheir

import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class WorksheetCacheTest {
    @get:Rule
    val ui = createEmptyComposeRule()

    @Test
    fun launchClearsEveryCachedWorksheetPdf() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val folder = context.cacheDir.resolve("worksheets").apply { mkdirs() }
        val oldWorksheets = List(2) { File.createTempFile("Every-Heir-", ".pdf", folder) }
        val otherCache = File.createTempFile("cache-control-", ".txt", context.cacheDir)
        try {
            val pdf = WorksheetPdf(context, "Worksheet from a previous app session")
            oldWorksheets.forEach { file -> file.outputStream().use { pdf.writeTo(it) } }
            assertTrue(oldWorksheets.all { it.length() > 0 })

            ActivityScenario.launch(MainActivity::class.java).use {
                ui.waitUntil(timeoutMillis = 30_000) {
                    ui.onAllNodesWithTag("headline").fetchSemanticsNodes().isNotEmpty()
                }
                oldWorksheets.forEach { assertFalse("A prior worksheet still exists", it.exists()) }
                assertTrue(otherCache.exists())
            }
        } finally {
            oldWorksheets.forEach(File::delete)
            otherCache.delete()
        }
    }
}
