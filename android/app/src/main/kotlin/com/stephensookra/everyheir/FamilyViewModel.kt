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
import com.stephensookra.everyheir.engine.Land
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
    var before by mutableStateOf<Land?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var failure by mutableStateOf(false)
        private set

    init {
        run(store::open, ::show)
    }

    fun step(offset: Int) {
        snapshot?.let { selected = (selected + offset).coerceIn(it.days.indices) }
    }

    fun add(name: String, parent: String, born: String, alive: String) =
        edit { store.addChild(name, parent, born, alive) }

    fun breakIt(parent: String) = edit { store.breakIt(parent) }

    fun undo() {
        if (snapshot?.whatIf == true) run(store::undo, ::show)
    }

    private fun edit(action: () -> FamilyStore.Attempt) {
        val previous = snapshot?.today ?: return
        run(action) { attempt ->
            when (attempt) {
                is FamilyStore.Attempt.Added -> {
                    show(attempt.snapshot)
                    before = previous
                }
                is FamilyStore.Attempt.Refused -> stop = attempt.stop
            }
        }
    }

    private fun show(next: FamilySnapshot) {
        snapshot = next
        selected = next.days.lastIndex
        stop = null
        before = null
    }

    private fun <T> run(work: () -> T, accept: (T) -> Unit) {
        if (busy || failure) return
        busy = true
        worker.execute {
            val result = try {
                Result.success(work())
            } catch (error: Exception) {
                android.util.Log.e("EveryHeir", "The working copy did not verify", error)
                Result.failure(error)
            }
            main.post {
                if (!cleared) {
                    result.fold(accept, onFailure = { failure = true })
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
