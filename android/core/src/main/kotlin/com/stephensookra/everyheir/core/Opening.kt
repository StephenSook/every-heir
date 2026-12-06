package com.stephensookra.everyheir.core

/**
 * Two rules the land screen shares with the web page, checked against
 * vectors/opening-and-status.json on the web and both phones.
 */
object Opening {
    /** A death on the timeline, in cypher/deaths.cypher order. [diedTo] is the date the land is read on after it. */
    data class Death(val person: String, val diedTo: CivilDate, val settled: Boolean)

    /** The date the original holdings are read on, before any death. */
    val originalHoldingsDate: CivilDate = CivilDate.of(1, 1, 1)

    /**
     * The death the land opens on (web/src/ui/own-family-steps.ts, `openingAsOf`): the settled death
     * with the latest last day, the later one in the list on a tie. With no death settled, a first
     * holder's death; with no holder among the deaths either, the first death. Null for no deaths.
     */
    fun index(deaths: List<Death>, holders: Set<String>): Int? {
        if (deaths.isEmpty()) return null
        val candidates = deaths.indices.filter { deaths[it].settled }
            .ifEmpty { deaths.indices.filter { deaths[it].person in holders } }
        // The later index wins a tie, so `>=` keeps moving to it.
        return candidates.fold(null as Int?) { best, index ->
            if (best == null || deaths[index].diedTo >= deaths[best].diedTo) index else best
        } ?: 0
    }

    /**
     * Whether an owner whose estate is settled is living on record on [asOf]
     * (web/src/ui/SignatureList.tsx, `ownerStatus`): alive on that date or later and, when a birth
     * range is recorded, born by that date at the latest, unless the record has them alive on the
     * date itself. Never on the original holdings date.
     */
    fun livingOnRecord(aliveOn: CivilDate?, bornTo: CivilDate?, asOf: CivilDate?): Boolean {
        if (asOf == null || asOf == originalHoldingsDate || aliveOn == null || aliveOn < asOf) return false
        return bornTo == null || bornTo <= asOf || aliveOn == asOf
    }
}
