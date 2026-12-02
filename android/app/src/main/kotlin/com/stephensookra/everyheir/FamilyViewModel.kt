package com.stephensookra.everyheir

import android.app.Application
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Holding
import java.util.concurrent.Executors

internal class FamilyViewModel(app: Application) : AndroidViewModel(app) {
    private val store = FamilyStore(app.assets, app.cacheDir)
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var cleared = false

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

    val verified: Boolean get() = snapshot?.let { it.verificationFailure == null } == true && failure == null
    val canEdit: Boolean get() = verified && !busy && snapshot?.days?.isNotEmpty() == true

    init {
        run(store::open, ::show)
    }

    fun step(offset: Int) {
        val days = snapshot?.days.orEmpty()
        if (days.isNotEmpty()) selected = (selected + offset).coerceIn(days.indices)
    }

    fun clearReport() {
        stop = null
        before = null
    }

    fun add(name: String, parent: String, born: String, alive: String) {
        if (!canEdit) return
        val previous = snapshot?.days?.lastOrNull()?.holdings ?: return
        run({ store.addChild(name, parent, born, alive) }) { attempt ->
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

    private fun show(next: FamilySnapshot) {
        snapshot = next
        selected = next.days.lastIndex.coerceAtLeast(0)
        clearReport()
    }

    private fun <T> run(work: () -> T, accept: (T) -> Unit) {
        if (busy || failure != null) return
        busy = true
        worker.execute {
            val result = try {
                Result.success(work())
            } catch (error: Exception) {
                Result.failure(error)
            }
            main.post {
                if (!cleared) {
                    result.fold(accept, onFailure = { failure = it.toString() })
                    busy = false
                }
            }
        }
    }

    override fun onCleared() {
        cleared = true
        worker.execute(store::close)
        worker.shutdown()
    }
}
