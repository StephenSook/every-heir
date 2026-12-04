package com.stephensookra.everyheir

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.compose.setContent
import androidx.activity.result.ActivityResultRegistry
import androidx.activity.result.ActivityResultRegistryOwner
import androidx.activity.result.contract.ActivityResultContract
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.core.app.ActivityOptionsCompat
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.DataInputStream
import java.io.File
import org.junit.Assert.assertEquals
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

    @Test
    fun openingWorksheetDoesNotCreateAPdf() {
        ActivityScenario.launch(MainActivity::class.java).use {
            openWorksheet()
            assertTrue(pdfs().isEmpty())
        }
    }

    // The chooser returns as soon as a target is picked, and its result code does not say whether
    // that app has read the file yet. So the PDF stays in the app's private cache until the next
    // cold start, which clears cache/worksheets (launchClearsEveryCachedWorksheetPdf).
    @Test
    fun aPickedShareTargetCanStillReadThePdfAfterTheChooserReturns() = assertShareKeepsPdf(Activity.RESULT_OK)

    @Test
    fun aCancelledChooserLeavesThePdfForTheNextLaunchToClear() = assertShareKeepsPdf(Activity.RESULT_CANCELED)

    @Test
    fun aShareThatCannotOpenRemovesItsPdf() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val share = WorksheetShare(context)
        val pdf = WorksheetPdf(context, "A worksheet that never leaves the phone.")
        // Another test's kept PDF may still be in the cache: this share must add none.
        val before = pdfs().toSet()
        val opened = share.start(pdf) { throw ActivityNotFoundException("no app can take a PDF") }
        assertFalse(opened)
        assertFalse(share.active)
        assertEquals(before, pdfs().toSet())
    }

    private fun assertShareKeepsPdf(resultCode: Int) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        var chooserRequestCode = -1
        var chooser: Intent? = null
        val owner = object : ActivityResultRegistryOwner {
            override val activityResultRegistry = object : ActivityResultRegistry() {
                override fun <I, O> onLaunch(
                    requestCode: Int, contract: ActivityResultContract<I, O>, input: I, options: ActivityOptionsCompat?,
                ) {
                    chooserRequestCode = requestCode
                    chooser = contract.createIntent(context, input)
                }
            }
        }
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                val model = ViewModelProvider(activity)[FamilyViewModel::class.java]
                activity.setContent {
                    CompositionLocalProvider(LocalActivityResultRegistryOwner provides owner) {
                        EveryHeirTheme { EveryHeir(model) }
                    }
                }
            }
            openWorksheet()
            ui.onNodeWithTag("share-pdf").performClick()
            ui.runOnIdle {
                val launched = checkNotNull(chooser)
                assertEquals(Intent.ACTION_CHOOSER, launched.action)
                val uri = checkNotNull(launched.clipData).getItemAt(0).uri
                val header = ByteArray(5)
                DataInputStream(checkNotNull(context.contentResolver.openInputStream(uri))).use { it.readFully(header) }
                assertEquals("%PDF-", header.decodeToString())
                assertEquals(1, pdfs().size)
                assertTrue(owner.activityResultRegistry.dispatchResult(chooserRequestCode, resultCode, null))
                assertEquals(1, pdfs().size)
                DataInputStream(checkNotNull(context.contentResolver.openInputStream(uri))).use { it.readFully(header) }
                assertEquals("%PDF-", header.decodeToString())
            }
        }
    }

    private fun openWorksheet() {
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithTag("headline").fetchSemanticsNodes().isNotEmpty()
        }
        ui.onNodeWithTag("open-worksheet").performClick()
        ui.waitUntil(timeoutMillis = 30_000) {
            ui.onAllNodesWithTag("share-pdf").fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun pdfs(): List<File> = InstrumentationRegistry.getInstrumentation().targetContext.cacheDir
        .resolve("worksheets").listFiles { file -> file.isFile && file.extension == "pdf" }.orEmpty().toList()
}
