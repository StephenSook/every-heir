package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.BundledStore
import com.stephensookra.everyheir.engine.CourtExample
import com.stephensookra.everyheir.engine.CourtFamilies
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.hex
import java.security.MessageDigest
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith

/**
 * "Try the 1899 court death" fills the own-family form from the court family's export, as
 * web/src/ui/court-example.test.ts does: every value compared with the Reed and Roach exports.
 */
@RunWith(AndroidJUnit4::class)
class CourtExampleTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext.assets

    /** The repo's data/export file, as the test APK carries it. */
    private fun exported(name: String) = instrumentation.context.assets.open("export/$name").use { it.readBytes() }

    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONObject.text(key: String): String? = if (isNull(key)) null else getString(key)

    @Test
    fun theBundledCourtExportIsTheRepoFileThatTheManifestPins() {
        val bundled = app.open(CourtExample.asset).use { it.readBytes() }
        assertArrayEquals(exported("reed-v-norman.json"), bundled)
        val manifest = app.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        assertEquals(
            BundledStore.pinnedDigest(manifest, "data/export/reed-v-norman.json"),
            MessageDigest.getInstance("SHA-256").digest(bundled).hex(),
        )
        assertEquals("J. J. Reed", CourtExample.read(app)?.holder)
    }

    @Test
    fun aCopyTheManifestDoesNotPinIsNotRead() {
        val bundled = app.open(CourtExample.asset).use { it.readBytes() }
        val manifest = app.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        assertEquals("J. J. Reed", CourtExample.verified(bundled, manifest)?.holder)
        assertNull(CourtExample.verified(bundled + ' '.code.toByte(), manifest))
    }

    @Test
    fun aNonReedExportMustMatchItsOwnPinBeforeItIsRead() {
        val path = "data/export/bell-v-carter.json"
        val bundled = app.open(path).use { it.readBytes() }
        val manifest = app.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
        assertArrayEquals(exported("bell-v-carter.json"), bundled)
        assertEquals("Bell v. Carter (Ga. 1912)", CourtFamilies.verified(bundled, manifest, path)?.getString("title"))
        assertNull(CourtFamilies.verified(bundled + ' '.code.toByte(), manifest, path))
    }

    @Test
    fun fillsTheFormFromTheReedAndRoachExports() {
        for (name in listOf("reed-v-norman.json", "roach-v-roach.json")) {
            val facts = JSONObject(exported(name).decodeToString()).getJSONObject("facts")
            val holding = facts.getJSONArray("held").getJSONObject(0)
            val people = facts.getJSONArray("people").objects().associateBy { it.getString("id") }
            val holder = people.getValue(holding.getString("person"))
            val tract = facts.getJSONArray("tracts").objects().single { it.getString("id") == holding.getString("tract") }
            val id = holder.getString("id")
            val spouses = facts.getJSONArray("married").objects().mapNotNull {
                when (id) {
                    it.getString("a") -> it.getString("b")
                    it.getString("b") -> it.getString("a")
                    else -> null
                }
            }
            val children = facts.getJSONArray("child_of").objects().filter { it.getString("parent") == id }
                .map { it.getString("child") }
            val heirs = (spouses + children).distinct().map { heir ->
                val person = people.getValue(heir)
                val died = person.text("died_from")
                val diedTo = person.text("died_to")
                OwnFamilyEntry.Heir(
                    heir, person.getString("name"),
                    if (died != null) OwnFamilyEntry.Evidence.Died else OwnFamilyEntry.Evidence.Alive,
                    died ?: person.getString("alive_on"),
                    diedTo = if (died != null && diedTo != died) diedTo else null,
                )
            }

            val example = checkNotNull(CourtExample.of(facts)) { name }
            assertEquals(name, holder.getString("name"), example.holder)
            assertEquals(name, tract.getString("name"), example.tract)
            assertEquals(name, "${holding.getString("num")}/${holding.getString("den")}", example.share)
            assertEquals(
                name, listOf(holder.text("died_from"), holder.text("died_to")).distinct().joinToString(" to "), example.death,
            )
            assertEquals(name, heirs, example.heirs)
            assertEquals(name, spouses.map { it to people.getValue(it).getString("sex") }, example.marriages)
            assertEquals(name, children, example.children)
        }
    }

    @Test
    fun theExampleReplacesTheFormAndLeavesTheElectionToAnswer() {
        val example = checkNotNull(CourtExample.read(app))
        val entered = OwnFamilyEntry(share = "1/3").addHeir().addMarriage().elect("dower")
        val filled = entered.filled(example)
        assertEquals("1/1", filled.share)
        assertEquals("1898-01-01 to 1899-12-31", filled.death)
        assertEquals("", filled.election)
        assertEquals(listOf("rachel-norman-reed", "jc-reed"), filled.heirs.map { it.id })
        // Row ids continue from the form's own, so a row added later never repeats one.
        assertEquals(listOf(OwnFamilyEntry.Marriage("marriage-3", "rachel-norman-reed", "F")), filled.marriages)
        // The court record treats J. C. Reed as J. J. Reed's heir, so the link is answered yes.
        assertEquals(listOf(OwnFamilyEntry.ChildLink("link-4", "jc-reed", OwnFamilyEntry.holderId, true)), filled.children)
        assertEquals("heir-5", filled.addHeir().heirs.last().id)

        // An answer given for this widow stays through a change of name; loading again asks again.
        val answered = filled.elect("child_part").let { it.rename("jc-reed", "J. C. Reed, Jr.") }
        assertEquals("child_part", answered.election)
        assertEquals("", answered.let { it.filled(example) }.election)
    }
}
