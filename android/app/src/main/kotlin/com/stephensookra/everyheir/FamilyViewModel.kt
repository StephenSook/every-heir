package com.stephensookra.everyheir

import android.app.Application
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.stephensookra.everyheir.engine.ChildEligibility
import com.stephensookra.everyheir.engine.CourtFamily
import com.stephensookra.everyheir.engine.FamilySession
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Holding
import com.stephensookra.everyheir.engine.Land
import com.stephensookra.everyheir.engine.LawSearchResult
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

internal data class OpenWorksheet(val snapshot: FamilySnapshot, val land: Land, val made: String, val text: String)

internal class FamilyViewModel(
    app: Application,
    private val store: FamilySession,
    private val worker: ExecutorService,
    clearWorksheets: () -> Boolean = { clearCachedWorksheets(app) },
) : AndroidViewModel(app) {
    constructor(app: Application) : this(app, FamilyStore(app.assets, app.cacheDir), Executors.newSingleThreadExecutor())

    private val main = Handler(Looper.getMainLooper())
    private var cleared = false
    private var editGeneration = 0L
    private var worksheetPending by mutableStateOf(false)
    private var worksheetsClearedOnOpen = true
    val worksheetShare = WorksheetShare(app)

    var snapshot by mutableStateOf<FamilySnapshot?>(null)
        private set
    var selected by mutableIntStateOf(0)
        private set
    var stop by mutableStateOf<FamilyStore.Stop?>(null)
        private set
    var before by mutableStateOf<List<Holding>?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var failure by mutableStateOf<String?>(null)
        private set
    var cleanupNotice by mutableStateOf<String?>(null)
        private set
    var worksheet by mutableStateOf<OpenWorksheet?>(null)
        private set
    var worksheetError by mutableStateOf(false)
        private set
    /** The own-family form's facts, kept here so they outlive a rotation and a failed attempt. */
    var ownDraft by mutableStateOf(OwnFamilyEntry())

    /**
     * The rule eras that need the widow's election, read from the rules-only store when the form
     * opens. Null until read: as on the web, shares are not worked out before.
     */
    var electionEras by mutableStateOf<List<OwnFamilyEntry.ElectionEra>?>(null)
        private set
    var electionErasFailed by mutableStateOf(false)
        private set
    private var readingEras = false
    var courts by mutableStateOf<List<CourtFamily>?>(null)
        private set
    var courtError by mutableStateOf(false)
        private set
    var courtPickerOpen by mutableStateOf(false)
        private set
    var lawResult by mutableStateOf(LawSearchResult(null))
        private set
    var searchingLaw by mutableStateOf(false)
        private set
    var lawSearchFailed by mutableStateOf(false)
        private set

    val verified: Boolean get() = snapshot?.let { it.verificationFailure == null } == true && failure == null
    val own: Boolean get() = snapshot?.own == true
    val canEdit: Boolean get() = verified && !busy && snapshot?.let { it.editable && it.days.isNotEmpty() } == true
    val canOpenWorksheet: Boolean
        get() = !busy && !worksheetPending && failure == null &&
            snapshot?.days?.getOrNull(selected)?.let { it.readFailure == null } == true

    init {
        run({
            worksheetsClearedOnOpen = clearWorksheets()
            store.open()
        }, ::show)
    }

    fun step(offset: Int) {
        val days = snapshot?.days.orEmpty()
        if (days.isNotEmpty()) selected = (selected + offset).coerceIn(days.indices)
    }

    fun clearReport() {
        stop = null
        before = null
    }

    fun add(name: String, parent: String, born: String, alive: String, eligibility: ChildEligibility?) {
        if (!canEdit) return
        val previous = snapshot?.days?.lastOrNull()?.holdings ?: return
        run({ store.addChild(name, parent, born, alive, eligibility) }) { attempt ->
            clearReport()
            when (attempt) {
                is FamilyStore.Attempt.Added -> {
                    show(attempt.snapshot)
                    before = previous
                }
                is FamilyStore.Attempt.Refused -> stop = attempt.stop
            }
        }
    }

    fun undo() {
        if (canEdit && snapshot?.canUndo == true) run(store::undo, ::show)
    }

    /**
     * "Work out shares" on the own-family form. [done] gets what happened; it is not called when
     * the form is not complete or a call is running. A failure keeps the family shown and the
     * facts entered.
     */
    fun startOwn(entry: OwnFamilyEntry, done: (FamilyStore.OwnAttempt) -> Unit) {
        val eras = electionEras
        if (busy || failure != null || !entry.submittable || eras == null) return
        busy = true
        editGeneration++
        worksheet = null
        worksheetError = false
        onWorker({ store.startOwn(entry, eras) }) { result ->
            busy = false
            val attempt = result.getOrElse { FamilyStore.OwnAttempt.Message(OwnFamilyEntry.failedMessage) } ?: return@onWorker
            if (attempt is FamilyStore.OwnAttempt.Shown) show(attempt.snapshot)
            done(attempt)
        }
    }

    /** Reads the election eras once, for the own-family form. */
    fun readElectionEras() {
        if (electionEras != null || readingEras) return
        readingEras = true
        electionErasFailed = false
        onWorker(store::electionEras) { result ->
            readingEras = false
            result.fold({ electionEras = it }, onFailure = { electionErasFailed = true })
        }
    }

    /** Shows the court family again. */
    fun backToCourt() {
        if (own) run(store::backToCourt, ::show)
    }

    fun showCourts() {
        courtPickerOpen = true
        courtError = false
        if (courts != null) return
        onWorker(store::courtFamilies) { result ->
            result.fold({ courts = it }, onFailure = { courtError = true })
        }
    }

    fun closeCourtPicker() {
        if (!busy) courtPickerOpen = false
    }

    fun openCourt(id: String) {
        if (busy) return
        courtError = false
        busy = true
        editGeneration++
        worksheet = null
        worksheetError = false
        onWorker({ store.openCourt(id) }) { result ->
            busy = false
            result.fold({
                show(it)
                closeCourtPicker()
            }, onFailure = { courtError = true })
        }
    }

    fun searchLaw(text: String) {
        if (searchingLaw) return
        searchingLaw = true
        onWorker({ store.searchLaw(text) }) { result ->
            searchingLaw = false
            lawSearchFailed = result.isFailure
            lawResult = result.getOrElse { LawSearchResult(null) }
        }
    }

    fun requestWorksheet() {
        if (!canOpenWorksheet) return
        val current = snapshot ?: return
        val dayIndex = selected
        val land = current.days.getOrNull(dayIndex) ?: return
        val started = editGeneration
        worksheetPending = true
        worksheetError = false
        onWorker({
            val made = worksheetDate()
            OpenWorksheet(current, land, made, worksheetText(current, land, made))
        }) { result ->
            worksheetPending = false
            if (busy || editGeneration != started || selected != dayIndex) return@onWorker
            result.fold({ worksheet = it }, onFailure = { worksheetError = true })
        }
    }

    fun closeWorksheet() {
        worksheet = null
    }

    private fun show(next: FamilySnapshot) {
        snapshot = next
        selected = next.latestSettledIndex.coerceAtLeast(0)
        clearReport()
    }

    private fun <T> run(work: () -> T, accept: (T) -> Unit) {
        if (busy || failure != null) return
        busy = true
        // Even a refused edit invalidates any worksheet requested before it started.
        editGeneration++
        worksheet = null
        worksheetError = false
        onWorker(work) { result ->
            result.fold(accept, onFailure = {
                // The store can have committed before readback failed. Drop the previous view.
                snapshot = null
                clearReport()
                failure = it.toString()
            })
            busy = false
        }
    }

    private fun <T> onWorker(work: () -> T, complete: (Result<T>) -> Unit) {
        worker.execute {
            val result = try {
                Result.success(work())
            } catch (error: Exception) {
                Result.failure(error)
            }
            val notice = when {
                store.factsCleanupFailed -> "Facts entered last time could not be cleared from this phone."
                !store.factsClearedOnOpen && !worksheetsClearedOnOpen ->
                    "Facts entered last time and a worksheet PDF could not be cleared from this phone."
                !store.factsClearedOnOpen -> "Facts entered last time could not be cleared from this phone."
                !worksheetsClearedOnOpen -> "A worksheet PDF saved last time could not be cleared from this phone."
                else -> null
            }
            main.post {
                if (!cleared) {
                    cleanupNotice = notice
                    complete(result)
                }
            }
        }
    }

    override fun onCleared() {
        cleared = true
        worksheetShare.finish()
        worker.execute(store::close)
        worker.shutdown()
    }
}
