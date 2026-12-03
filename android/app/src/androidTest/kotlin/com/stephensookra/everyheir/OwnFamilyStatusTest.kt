package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.engine.OwnFamilyEntry.ChildLink
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Evidence
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Heir
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Marriage
import com.stephensookra.everyheir.engine.OwnFamilyStatus
import com.stephensookra.everyheir.engine.OwnFamilyStatus.Descendant
import com.stephensookra.everyheir.engine.OwnFamilyStatus.Spouse
import com.stephensookra.everyheir.engine.OwnFamilyStatus.Status
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The web's own-family-status.test.ts (b3da83e on lane/web), case for case: who outlived the first
 * holder, which descendants the queries reach, and when the widow's election is asked.
 */
@RunWith(AndroidJUnit4::class)
class OwnFamilyStatusTest {
    private val death = "1950-01-01" to "1950-12-31"
    private val wife = Heir("wife", evidence = Evidence.Alive, day = "1960-01-01")
    private val child = Heir("child", evidence = Evidence.Died, day = "1951-01-01")
    private val grandchild = Heir("grandchild", evidence = Evidence.Alive, day = "1960-01-01")
    private val childLink = link("holder", "child")
    private val grandchildLink = link("child", "grandchild")

    private fun link(parent: String, child: String) = ChildLink("$parent-$child", child, parent)

    private fun status(
        heirs: List<Heir> = listOf(wife, child),
        marriages: List<Marriage> = listOf(Marriage("marriage-wife", "wife", "F")),
        children: List<ChildLink> = listOf(childLink),
        eraNeedsElection: Boolean = true,
    ) = OwnFamilyStatus.of("holder", death, eraNeedsElection, heirs, marriages, children)

    @Test
    fun hidesTheElectionWhenAnUnclearChildHasASurvivingChild() {
        val result = status(
            heirs = listOf(wife, child.copy(day = "1950-06-01"), grandchild),
            children = listOf(childLink, grandchildLink),
        )
        assertFalse(result.electionNeeded)
        assertEquals(listOf(Descendant("child", "holder", 1, Status.Unclear)), result.descendants)
    }

    @Test
    fun classifiesAChildByTheDayTheyDied() {
        for ((day, want, electionNeeded) in listOf(
            Triple("1949-12-31", Status.Predeceased, false),
            Triple("1950-01-01", Status.Unclear, false),
            Triple("1950-06-01", Status.Unclear, false),
            Triple("1950-12-31", Status.Unclear, false),
            Triple("1951-01-01", Status.Survives, true),
        )) {
            val result = status(heirs = listOf(wife, child.copy(day = day)))
            assertEquals(day, listOf(Descendant("child", "holder", 1, want)), result.descendants)
            assertEquals(day, electionNeeded, result.electionNeeded)
        }
    }

    @Test
    fun classifiesASpouseByTheDayTheyWereKnownAlive() {
        for ((day, want, electionNeeded) in listOf(
            Triple("1960-01-01", Status.Survives, true),
            Triple("1950-06-01", Status.Unclear, false),
        )) {
            val result = status(heirs = listOf(wife.copy(day = day), child))
            assertEquals(day, listOf(Spouse("wife", "F", want)), result.spouses)
            assertEquals(day, electionNeeded, result.electionNeeded)
        }
    }

    @Test
    fun followsTheGrandchildLinkOnlyIfTheChildDiedFirst() {
        for ((day, reached) in listOf("1949-12-31" to true, "1951-01-01" to false)) {
            val result = status(
                heirs = listOf(wife, child.copy(day = day), grandchild),
                children = listOf(childLink, grandchildLink),
            )
            assertEquals(
                day,
                if (reached) listOf(Descendant("grandchild", "child", 2, Status.Survives)) else emptyList(),
                result.descendants.drop(1),
            )
            assertTrue(day, result.electionNeeded)
        }
    }

    @Test
    fun anUnclearReachableDescendantBlocksTheElectionEvenWithAnotherLiveLine() {
        val result = status(
            heirs = listOf(wife, child, grandchild.copy(day = "1950-06-01")),
            children = listOf(childLink, link("holder", "grandchild")),
        )
        assertFalse(result.electionNeeded)
    }

    @Test
    fun hidesTheElectionWhenASurvivingDescendantIsReachedThroughTwoLines() {
        val otherChild = child.copy(id = "other-child", day = "1949-12-31")
        val heirs = listOf(wife, child.copy(day = "1949-12-31"), otherChild, grandchild)
        val oneLine = listOf(childLink, grandchildLink, link("holder", otherChild.id))
        assertTrue(status(heirs = heirs, children = oneLine).electionNeeded)

        val result = status(heirs = heirs, children = oneLine + link(otherChild.id, grandchild.id))
        assertEquals(2, result.descendants.count { it.id == grandchild.id })
        assertFalse(result.electionNeeded)
    }

    @Test
    fun aSecondSpouseHasTheStatusTheirEvidenceGives() {
        for ((evidence, day, want, electionNeeded) in listOf(
            Case(Evidence.Alive, "1960-01-01", Status.Survives, false),
            Case(Evidence.Alive, "1950-06-01", Status.Unclear, false),
            Case(Evidence.Died, "1949-12-31", Status.Predeceased, true),
        )) {
            val result = status(
                heirs = listOf(wife, child, Heir("husband", evidence = evidence, day = day)),
                marriages = listOf(Marriage("marriage-wife", "wife", "F"), Marriage("marriage-husband", "husband", "M")),
            )
            assertTrue("$evidence $day", Spouse("husband", "M", want) in result.spouses)
            assertEquals("$evidence $day", electionNeeded, result.electionNeeded)
        }
    }

    @Test
    fun requiresAnElectionEraAndAFemaleSurvivor() {
        assertFalse(status(eraNeedsElection = false).electionNeeded)
        assertFalse(status(marriages = listOf(Marriage("marriage-wife", "wife", "M"))).electionNeeded)
    }

    @Test
    fun visitsGeneration30AndStopsBeforeGeneration31() {
        val ancestors = (1..30).map { Heir("generation-$it", evidence = Evidence.Died, day = "1949-12-31") }
        val links = ancestors.mapIndexed { i, heir -> link(ancestors.getOrNull(i - 1)?.id ?: "holder", heir.id) }
        val result = status(
            heirs = listOf(wife) + ancestors + grandchild,
            children = links + link("generation-30", "grandchild"),
        )
        assertEquals(30, result.descendants.size)
        assertEquals("generation-30" to 30, result.descendants.last().let { it.id to it.depth })
        assertFalse(result.electionNeeded)
    }

    /**
     * The phone's evidence date is typed. The page's date input stays empty until it holds a whole
     * date, so a date part-way through being typed counts as no date: unclear.
     */
    @Test
    fun aTypedDateCountsOnceItIsWhole() {
        for (day in listOf("", "1960", "1960-01-0")) {
            assertEquals(day, listOf(Spouse("wife", "F", Status.Unclear)), status(heirs = listOf(wife.copy(day = day), child)).spouses)
        }
    }

    private data class Case(val evidence: Evidence, val day: String, val want: Status, val electionNeeded: Boolean)
}
