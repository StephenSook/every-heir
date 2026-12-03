package com.stephensookra.everyheir

import android.content.ContextWrapper
import androidx.activity.compose.setContent
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LaunchCleanupTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val models = ViewModelStore()
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var cache: File
    private lateinit var staleStore: File
    private lateinit var worksheet: File

    @Before
    fun seedTestCache() {
        cache = Files.createTempDirectory(ui.activity.cacheDir.toPath(), "launch-cleanup-test-").toFile()
        staleStore = cache.resolve("every-heir-own-test").apply {
            assertTrue(mkdir())
            resolve("own-family.rl").writeText("Stale family test fixture")
        }
        val worksheets = cache.resolve("worksheets").apply { assertTrue(mkdir()) }
        worksheet = worksheets.resolve("prior.pdf").apply { writeText("Worksheet PDF test fixture") }
    }

    @After
    fun removeTestCache() {
        try {
            ui.runOnUiThread { models.clear() }
            worker.shutdown()
            assertTrue(worker.awaitTermination(30, TimeUnit.SECONDS))
        } finally {
            if (::cache.isInitialized) cache.deleteRecursively()
        }
    }

    @Test
    fun retriesTransientCleanupFailuresWithoutShowingANotice() {
        var storeAttempts = 0
        var pdfAttempts = 0
        launch(
            removeFacts = { file ->
                storeAttempts++
                if (storeAttempts == 1) throw IOException("Test fixture deletion failed once")
                file.deleteRecursively()
            },
            removePdf = { file ->
                pdfAttempts++
                pdfAttempts > 1 && file.delete()
            },
        )

        assertEquals(2, storeAttempts)
        assertEquals(2, pdfAttempts)
        assertFalse(staleStore.exists())
        assertFalse(worksheet.exists())
        notice().assertDoesNotExist()
    }

    @Test
    fun showsFactsNoticeWhenTheWorkingCopyRemains() {
        var attempts = 0
        launch(removeFacts = {
            attempts++
            throw IOException("Test fixture deletion failed")
        })

        assertEquals(2, attempts)
        assertTrue(staleStore.isDirectory)
        assertFalse(worksheet.exists())
        notice().assertIsDisplayed().assertTextEquals(
            "Facts entered last time could not be cleared from this phone.",
        )
    }

    @Test
    fun showsPdfNoticeAndClearsTheOtherPdf() {
        val second = cache.resolve("worksheets/second.PDF").apply { writeText("Second PDF test fixture") }
        var blocked: File? = null
        var attempts = 0
        launch(removePdf = { file ->
            if (blocked == null) blocked = file
            if (file == blocked) {
                attempts++
                false
            } else {
                file.delete()
            }
        })

        assertEquals(2, attempts)
        assertEquals(blocked, listOf(worksheet, second).single { it.exists() })
        assertFalse(staleStore.exists())
        notice().assertIsDisplayed().assertTextEquals(
            "A worksheet PDF saved last time could not be cleared from this phone.",
        )
    }

    @Test
    fun showsOneCombinedNoticeWhenBothItemsRemain() {
        launch(removeFacts = { false }, removePdf = { throw IOException("Test fixture deletion failed") })

        assertTrue(staleStore.isDirectory)
        assertTrue(worksheet.isFile)
        notice().assertIsDisplayed().assertTextEquals(
            "Facts entered last time and a worksheet PDF could not be cleared from this phone.",
        )
    }

    @Test
    fun successfulCleanupLeavesNoNoticeAndKeepsOtherFiles() {
        val unrelated = cache.resolve("worksheets/other.txt").apply { writeText("Unrelated test fixture") }
        launch()

        assertFalse(staleStore.exists())
        assertFalse(worksheet.exists())
        assertTrue(unrelated.isFile)
        notice().assertDoesNotExist()
    }

    @Test
    fun aGoneItemCountsAsClearedEvenWhenRemovalReportsFailure() {
        var storeAttempts = 0
        var pdfAttempts = 0
        launch(
            removeFacts = { file ->
                storeAttempts++
                file.deleteRecursively()
                throw IOException("Test fixture was removed before the error")
            },
            removePdf = { file ->
                pdfAttempts++
                file.delete()
                false
            },
        )

        assertEquals(1, storeAttempts)
        assertEquals(1, pdfAttempts)
        assertFalse(staleStore.exists())
        assertFalse(worksheet.exists())
        notice().assertDoesNotExist()
    }

    @Test
    fun refusedOwnStoreRetriesAndShowsNoticeIfTheFactsRemain() {
        val removals = mutableListOf<File>()
        val model = launch(removeFacts = { file ->
            if (file == staleStore || !file.resolve("own-family.rl").isFile) {
                file.deleteRecursively()
            } else {
                removals.add(file)
                throw IOException("Test fixture deletion failed")
            }
        })
        val entry = OwnFamilyEntry(holder = "Test holder", tract = "Test tract", share = "1/1", death = "2010-05-01")
        val refusal = enter(model, entry) as FamilyStore.OwnAttempt.Refused

        assertEquals("no_heirs_in_scope", refusal.stop.code)
        val directory = removals.first()
        assertEquals(listOf(directory, directory), removals)
        assertTrue(directory.resolve("own-family.rl").isFile)
        notice().assertTextEquals("Facts entered last time could not be cleared from this phone.")
        ui.onNodeWithTag("as-of").assertTextContains("Rachel Norman Reed", substring = true)
    }

    @Test
    fun replacedOwnStoreRetriesAndShowsNoticeIfTheFactsRemain() {
        val removals = mutableListOf<File>()
        val model = launch(removeFacts = { file ->
            if (file == staleStore || !file.resolve("own-family.rl").isFile) {
                file.deleteRecursively()
            } else {
                removals.add(file)
                false
            }
        })
        var entry = OwnFamilyEntry(holder = "Test holder", tract = "Test tract", share = "1/1", death = "2010-05-01")
            .addHeir()
        val heir = entry.heirs.single().id
        entry = entry.rename(heir, "Test child").heir(heir) { it.copy(evidence = OwnFamilyEntry.Evidence.Alive, day = "2015-01-01") }
            .addChildLink()
        val link = entry.children.single().id
        entry = entry.relink(link, child = heir, parent = OwnFamilyEntry.holderId).answer(link, true)
        assertTrue(enter(model, entry) is FamilyStore.OwnAttempt.Shown)
        val directory = cache.listFiles().orEmpty().single { it.resolve("own-family.rl").isFile }

        ui.runOnUiThread { model.backToCourt() }
        worker.submit(Runnable {}).get(30, TimeUnit.SECONDS)
        notice().assertTextEquals("Facts entered last time could not be cleared from this phone.")
        ui.onNodeWithTag("as-of").assertTextContains("Rachel Norman Reed", substring = true)
        assertEquals(listOf(directory, directory), removals)
        assertTrue(directory.resolve("own-family.rl").isFile)
    }

    private fun enter(model: FamilyViewModel, entry: OwnFamilyEntry): FamilyStore.OwnAttempt {
        ui.runOnUiThread { model.readElectionEras() }
        worker.submit(Runnable {}).get(30, TimeUnit.SECONDS)
        var attempt: FamilyStore.OwnAttempt? = null
        ui.runOnIdle { model.startOwn(entry) { attempt = it } }
        worker.submit(Runnable {}).get(30, TimeUnit.SECONDS)
        return ui.runOnIdle { checkNotNull(attempt) }
    }

    private fun launch(removeFacts: ((File) -> Boolean)? = null, removePdf: ((File) -> Boolean)? = null): FamilyViewModel {
        val app = ui.activity.application
        val context = object : ContextWrapper(app) {
            override fun getCacheDir(): File = cache
        }
        val store = if (removeFacts == null) {
            FamilyStore(app.assets, cache)
        } else {
            FamilyStore(app.assets, cache, removeFacts)
        }
        val factory = viewModelFactory {
            initializer {
                FamilyViewModel(app, store, worker) {
                    if (removePdf == null) clearCachedWorksheets(context) else clearCachedWorksheets(context, removePdf)
                }
            }
        }
        val model = ui.runOnUiThread {
            val model = ViewModelProvider(models, factory)[FamilyViewModel::class.java]
            ui.activity.setContent { EveryHeirTheme { EveryHeir(model) } }
            model
        }
        worker.submit(Runnable {}).get(30, TimeUnit.SECONDS)
        ui.onNodeWithTag("as-of").assertTextContains("Rachel Norman Reed", substring = true)
        ui.onNodeWithTag("add-relative").assertIsEnabled()
        return model
    }

    private fun notice() = ui.onNodeWithTag("cleanup-notice")
}
