package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.CourtFamilies
import com.stephensookra.everyheir.engine.FamilyStore
import java.nio.file.Files
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith

/**
 * A court family other than Reed is shown verified only when the phone's replay matches its export:
 * every death settles or stops with the export's codes, and the owners at each settled death's date
 * are the export's. A planted owner difference or a planted code is reported, not verified.
 */
@RunWith(AndroidJUnit4::class)
class CourtVerdictTest {
    private val app = InstrumentationRegistry.getInstrumentation().targetContext
    private val courts = CourtFamilies(app.assets)
    private val ids = listOf(
        "bell-v-carter", "brittain-bros-v-davis", "frady-v-irvin", "gigger-v-white", "hughes-v-heard",
        "jones-v-alexander", "payton-v-johnson", "reed-v-norman", "roach-v-roach",
    )

    private fun export(id: String) = JSONObject(app.assets.open("data/export/$id.json").bufferedReader().use { it.readText() })

    private fun <T> opened(id: String, read: (String?, (JSONObject) -> String?) -> T): T {
        val dir = Files.createTempDirectory(app.cacheDir.toPath(), "verdict-").toFile()
        try {
            return courts.open(id, dir.resolve("working.rl")) { db, _, replay ->
                read(courts.verdict(export(id), db, replay)) { planted -> courts.verdict(planted, db, replay) }
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun everyCourtFamilyMatchesItsExport() {
        for (id in ids) opened(id) { verdict, _ -> assertNull(id, verdict) }
    }

    @Test
    fun aPlantedOwnerOrCodeIsNotVerified() {
        opened("roach-v-roach") { verdict, check ->
            assertNull(verdict)
            val owners = export("roach-v-roach")
            val expected = owners.getJSONObject("expected")
            val date = expected.keys().next()
            expected.getJSONArray(date).getJSONObject(0).put("num", "999")
            assertNotNull(check(owners))
        }
        opened("bell-v-carter") { verdict, check ->
            assertNull(verdict)
            val codes = export("bell-v-carter")
            codes.getJSONArray("deaths").getJSONObject(0).put("codes", org.json.JSONArray(listOf("no_era")))
            assertNotNull(check(codes))
        }
    }

    @Test
    fun theStoreShowsEveryCourtFamilyVerifiedAndOnlyReedTakesEdits() {
        val cache = Files.createTempDirectory(app.cacheDir.toPath(), "store-").toFile()
        try {
            FamilyStore(app.assets, cache).use { store ->
                store.open()
                for (id in ids) {
                    val snapshot = store.openCourt(id)
                    assertNull(id, snapshot.verificationFailure)
                    assertEquals(id, id == "reed-v-norman", snapshot.editable)
                }
            }
        } finally {
            cache.deleteRecursively()
        }
    }
}
