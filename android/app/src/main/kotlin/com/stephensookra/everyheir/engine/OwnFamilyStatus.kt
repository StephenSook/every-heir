package com.stephensookra.everyheir.engine

/**
 * Who outlived a first holder and whether the form asks the widow's election, as the web's
 * own-family-status.ts decides it (b3da83e on lane/web). It mirrors cypher/spouses.cypher and
 * cypher/descendants.cypher, so the form asks the election only when the engine will read the
 * answer.
 *
 * Each heir is predeceased when they died before the first day of the death, survives when they
 * died or were known alive after its last day, and is otherwise unclear. The queries also handle
 * birth dates and deaths at the same moment; this form takes neither. Child links are followed
 * only through predeceased people, up to 30 generations. The election is asked in an era that
 * needs it, when exactly one spouse survives and she is female, no spouse or reached descendant
 * is unclear, no descendant is reached by two lines, and a reached descendant survives.
 */
internal object OwnFamilyStatus {
    enum class Status { Predeceased, Survives, Unclear }

    data class Spouse(val id: String, val sex: String, val status: Status)
    data class Descendant(val id: String, val parent: String, val depth: Int, val status: Status)
    data class Result(val spouses: List<Spouse>, val descendants: List<Descendant>, val electionNeeded: Boolean)

    /** The page's evidence date is a date input, empty until it holds a whole date: a typed date counts once it is whole. */
    private val wholeDay = Regex("""\d{4}-\d{2}-\d{2}""")
    private const val generations = 30

    fun of(
        decedent: String,
        death: Pair<String, String>,
        eraNeedsElection: Boolean,
        heirs: List<OwnFamilyEntry.Heir>,
        marriages: List<OwnFamilyEntry.Marriage>,
        children: List<OwnFamilyEntry.ChildLink>,
    ): Result {
        val (diedFrom, diedTo) = death
        fun classify(heir: OwnFamilyEntry.Heir): Status {
            val day = heir.day.takeIf { wholeDay.matches(it) }
            val diedOn = day?.takeIf { heir.evidence == OwnFamilyEntry.Evidence.Died }
            val aliveOn = day?.takeIf { heir.evidence == OwnFamilyEntry.Evidence.Alive }
            // A single death date supplies both ends of the heir's death range.
            return when {
                diedOn != null && diedOn < diedFrom -> Status.Predeceased
                diedOn != null && diedOn > diedTo -> Status.Survives
                aliveOn != null && aliveOn > diedTo -> Status.Survives
                else -> Status.Unclear
            }
        }

        val statuses = heirs.associate { it.id to classify(it) }
        val spouses = marriages.mapNotNull { m -> statuses[m.spouse]?.let { Spouse(m.spouse, m.sex, it) } }
        val childrenByParent = LinkedHashMap<String, MutableList<String>>()
        for (link in children) childrenByParent.getOrPut(link.parent) { mutableListOf() } += link.child

        val descendants = mutableListOf<Descendant>()
        val path = mutableSetOf(decedent)
        fun visit(parent: String, depth: Int) {
            for (id in childrenByParent[parent].orEmpty()) {
                val status = statuses[id] ?: continue
                if (id in path) continue
                descendants += Descendant(id, parent, depth, status)
                if (depth < generations && status == Status.Predeceased) {
                    path += id
                    visit(id, depth + 1)
                    path -= id
                }
            }
        }
        visit(decedent, 1)

        val survivors = spouses.filter { it.status == Status.Survives }
        val unclear = (spouses.map { it.status } + descendants.map { it.status }).any { it == Status.Unclear }
        val multipleDescentLines = descendants.map { it.id }.toSet().size < descendants.size
        // Every surviving descendant reached through predeceased people makes its line live.
        val liveLine = descendants.any { it.status == Status.Survives }
        val electionNeeded = eraNeedsElection && survivors.size == 1 && survivors[0].sex == "F" &&
            !unclear && !multipleDescentLines && liveLine
        return Result(spouses, descendants, electionNeeded)
    }
}
