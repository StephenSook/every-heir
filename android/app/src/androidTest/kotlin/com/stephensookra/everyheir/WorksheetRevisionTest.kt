package com.stephensookra.everyheir

import androidx.activity.compose.setContent
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.engine.ChildEligibility
import com.stephensookra.everyheir.engine.CourtFamilies
import com.stephensookra.everyheir.engine.DeathMoment
import com.stephensookra.everyheir.engine.FamilySession
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Land
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import java.time.LocalDate
import java.util.concurrent.ConcurrentLinkedDeque
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class WorksheetRevisionTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val jobs = ConcurrentLinkedDeque<Runnable>()
    private val worker = object : ExecutorService by Executors.newSingleThreadExecutor() {
        override fun execute(command: Runnable) { jobs.addLast(command) }
    }
    private val store = TestSession()
    private lateinit var model: FamilyViewModel

    @Before
    fun openLand() {
        ui.runOnUiThread {
            model = FamilyViewModel(ui.activity.application, store, worker)
            ui.activity.setContent { EveryHeirTheme { EveryHeir(model) } }
        }
        jobs.removeFirst().run()
        worksheetButton().assertIsEnabled()
    }

    @Test
    fun worksheetButtonIsDisabledDuringAnEditAndUndo() {
        startEdit()
        worksheetButton().assertIsNotEnabled()
        ui.runOnIdle { model.requestWorksheet() }
        assertEquals(1, jobs.size)
        jobs.removeFirst().run()
        worksheetButton().assertIsEnabled()
        ui.runOnIdle { assertEquals(store.edited, model.snapshot) }

        ui.runOnIdle { model.undo() }
        worksheetButton().assertIsNotEnabled()
        ui.runOnIdle { model.requestWorksheet() }
        assertEquals(1, jobs.size)
        jobs.removeFirst().run()
        worksheetButton().assertIsEnabled()
        ui.runOnIdle { assertEquals(store.initial, model.snapshot) }
    }

    @Test
    fun worksheetRequestedBeforeEditIsDiscardedEvenAfterEditSettles() {
        ui.runOnIdle { model.requestWorksheet() }
        startEdit()
        // Complete the edit first so the stale worksheet's completion sees busy = false.
        jobs.removeLast().run()
        ui.runOnIdle { assertEquals(store.edited, model.snapshot) }
        jobs.removeFirst().run()

        ui.onNodeWithTag("share-pdf").assertDoesNotExist()
        worksheetButton().assertIsEnabled()
    }

    @Test
    fun failedReadAfterCommittedEditDoesNotRestoreTheOldSnapshot() {
        store.failAfterCommit = true
        startEdit()
        jobs.removeFirst().run()

        assertEquals(store.edited, store.committed)
        worksheetButton().assertIsNotEnabled()
        ui.runOnIdle { assertNull(model.snapshot) }
    }

    private fun startEdit() = ui.runOnIdle { model.add("Child", "parent", "", "", ChildEligibility.Yes) }

    private fun worksheetButton() = ui.onNodeWithTag("open-worksheet")

    private class TestSession : FamilySession {
        val initial = FamilySnapshot(
            "Original tract", "test", "hash",
            listOf(Land(DeathMoment("parent", "Parent", null, LocalDate.of(1920, 1, 1)))),
            emptyList(), null, false,
            // Reed: the one court family that takes edits.
            courtTitle = CourtFamilies.reedTitle,
        )
        val edited = initial.copy(tract = "Edited tract", canUndo = true)
        var committed = initial
        var failAfterCommit = false

        override fun open() = initial

        override fun addChild(
            name: String, parent: String, bornYear: String, aliveOn: String, eligibility: ChildEligibility?,
        ): FamilyStore.Attempt {
            committed = edited
            check(!failAfterCommit) { "Could not read the newly committed shares" }
            return FamilyStore.Attempt.Added(committed)
        }

        override fun undo(): FamilySnapshot {
            committed = initial
            return committed
        }

        override fun startOwn(entry: OwnFamilyEntry, eras: List<OwnFamilyEntry.ElectionEra>) =
            throw UnsupportedOperationException("not used by this test")

        override fun backToCourt() = throw UnsupportedOperationException("not used by this test")

        override fun courtFamilies() = throw UnsupportedOperationException("not used by this test")

        override fun openCourt(id: String) = throw UnsupportedOperationException("not used by this test")

        override fun searchLaw(text: String) = throw UnsupportedOperationException("not used by this test")

        override fun electionEras() = throw UnsupportedOperationException("not used by this test")

        override fun close() = Unit
    }
}
