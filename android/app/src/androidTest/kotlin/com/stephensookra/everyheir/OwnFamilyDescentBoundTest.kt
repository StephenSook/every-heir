package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.stephensookra.everyheir.engine.OwnFamilyEntry.ChildLink
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Evidence
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Heir
import com.stephensookra.everyheir.engine.OwnFamilyEntry.Marriage
import com.stephensookra.everyheir.engine.OwnFamilyStatus
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OwnFamilyDescentBoundTest {
    @Test
    fun thirtyLinksBelowASurvivingChildSkipElection() {
        assertFalse(electionNeeded(linksBelowChild = 30))
    }

    @Test
    fun twentyNineLinksBelowASurvivingChildStillNeedElection() {
        assertTrue(electionNeeded(linksBelowChild = 29))
    }

    // Test fixture with a surviving wife and child and surviving descendants below the child.
    private fun electionNeeded(linksBelowChild: Int): Boolean {
        val wife = Heir("wife", evidence = Evidence.Alive, day = "1960-01-01")
        val child = Heir("child", evidence = Evidence.Died, day = "1951-01-01")
        val descendants = List(linksBelowChild) {
            Heir("descendant-${it + 1}", evidence = Evidence.Alive, day = "1960-01-01")
        }
        val links = descendants.mapIndexed { index, heir ->
            ChildLink("link-${heir.id}", heir.id, descendants.getOrNull(index - 1)?.id ?: child.id)
        }
        return OwnFamilyStatus.of(
            decedent = "holder",
            death = "1950-01-01" to "1950-12-31",
            eraNeedsElection = true,
            heirs = listOf(wife, child) + descendants,
            marriages = listOf(Marriage("marriage-wife", wife.id, "F")),
            children = listOf(ChildLink("link-child", child.id, "holder")) + links,
        ).electionNeeded
    }
}
