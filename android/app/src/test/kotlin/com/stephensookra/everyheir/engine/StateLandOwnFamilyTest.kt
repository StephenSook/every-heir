package com.stephensookra.everyheir.engine

import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.core.StateRuleBook
import com.stephensookra.everyheir.core.StateTract
import com.stephensookra.everyheir.core.StateWorksheets
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The worked example's family (web/src/engine/state-worked-example.json, a family made for the
 * calculation) entered on "Start your own family", then worked out on the state land screen. It
 * must give the worked example's shares: Georgia spouse and child 1/2 each, Florida spouse 1/1.
 */
class StateLandOwnFamilyTest {
    private val repo = File(System.getProperty("user.dir")).resolve("../..").canonicalFile
    private val book = StateRuleBook.parse(
        repo.resolve("web/src/engine/state-checks.json").readText(),
        repo.resolve("data/export/rules-only.json").readText(),
    )

    private val entry = OwnFamilyEntry(
        holder = "Owner", tract = "parcel", share = "1/1", death = "2024-06-01",
        heirs = listOf(
            OwnFamilyEntry.Heir("heir-1", "Spouse", OwnFamilyEntry.Evidence.Alive, "2025-01-01"),
            OwnFamilyEntry.Heir("heir-2", "Child", OwnFamilyEntry.Evidence.Alive, "2025-01-01"),
        ),
        marriages = listOf(OwnFamilyEntry.Marriage("marriage-1", spouse = "heir-1", sex = "F")),
        children = listOf(
            OwnFamilyEntry.ChildLink("link-1", "heir-2", OwnFamilyEntry.holderId, eligible = true),
            OwnFamilyEntry.ChildLink("link-2", "heir-2", "heir-1", eligible = true),
        ),
    )

    // As the worked example records them: births, and a complete list of descendants for the owner
    // and for the living spouse, whose list Florida's section 732.102 reads.
    private val answers = StateLand.Facts(
        born = mapOf(OwnFamilyEntry.holderId to "1950", "heir-1" to "1951", "heir-2" to "1980"),
        complete = mapOf(OwnFamilyEntry.holderId to true, "heir-1" to true),
        homestead = mapOf(OwnFamilyEntry.holderId to false),
    )

    private fun owners(state: String): Map<String, Rational> {
        val calls = (entry.check(emptyList()) as OwnFamilyEntry.Checked.Ready).calls
        val family = answers.copy(state = state).family(calls)
        val tract = StateWorksheets(book).read(family, "2024-12-31").tracts.single()
        check(tract is StateTract.Shares) { "the $state tract stopped: $tract" }
        return tract.owners.associate { it.owner to it.share }
    }

    @Test
    fun theWorkedExampleEnteredAsYourFamilyGivesItsFloridaShares() {
        assertEquals(mapOf("heir-1" to Rational.one), owners("FL"))
    }

    @Test
    fun theWorkedExampleEnteredAsYourFamilyGivesItsGeorgiaShares() {
        assertEquals(mapOf("heir-1" to Rational.of(1, 2), "heir-2" to Rational.of(1, 2)), owners("GA"))
    }
}
