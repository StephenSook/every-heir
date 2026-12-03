package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.ChildEligibility
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.RefusalCopy
import java.nio.file.Files
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FamilyStoreEligibilityTest {
    @Test
    fun onlyYesAddsAChildToTheCourtFamily() {
        assertRefusedAnswersLeaveTheCourtStoreUntouched(listOf(null, ChildEligibility.Unknown), "inheritance_unconfirmed")
    }

    @Test
    fun answeringNoLeavesTheCourtStoreUntouched() {
        assertRefusedAnswersLeaveTheCourtStoreUntouched(listOf(ChildEligibility.No), "child_not_eligible")
    }

    private fun assertRefusedAnswersLeaveTheCourtStoreUntouched(answers: List<ChildEligibility?>, code: String) {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val cache = Files.createTempDirectory(app.cacheDir.toPath(), "court-eligibility-test-").toFile()
        try {
            FamilyStore(app.assets, cache).use { store ->
                val initial = store.open()
                val land = initial.days.last()
                val working = checkNotNull(cache.listFiles()).single().resolve("working.rl")
                val before = working.readBytes()
                val copy = RefusalCopy.load(app.assets).getValue(code)
                // The preset child is a test fixture.
                val name = "a child nobody listed"
                val alive = checkNotNull(initial.recordDate).toString()

                for (answer in answers) {
                    val attempt = store.addChild(name, land.moment.id, "", alive, answer)
                    assertTrue("Expected a refusal for $answer", attempt is FamilyStore.Attempt.Refused)
                    val stop = (attempt as FamilyStore.Attempt.Refused).stop
                    assertEquals(code, stop.code)
                    assertEquals(copy.reason, stop.reason)
                    assertEquals(copy.fix, stop.fix)
                    assertArrayEquals("Working store after $answer", before, working.readBytes())
                }

                val added = store.addChild(
                    name, land.moment.id, "", alive, ChildEligibility.Yes,
                ) as FamilyStore.Attempt.Added
                val child = added.snapshot.people.single { it.name == name }
                assertEquals("added-1", child.id)
                val owners = added.snapshot.days.last().holdings
                assertEquals(land.holdings.size + 1, owners.size)
                assertTrue(owners.any { it.owner.id == child.id })
            }
        } finally {
            cache.deleteRecursively()
        }
    }
}
