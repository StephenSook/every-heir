package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.clearLaunchItem
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Opening
import com.stephensookra.everyheir.core.Outcome
import com.stephensookra.everyheir.core.PathArithmetic
import com.stephensookra.everyheir.core.Plan
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.core.Reason
import com.stephensookra.everyheir.core.Settle
import com.stephensookra.everyheir.core.civilDate
import java.io.File
import java.nio.file.Files
import java.nio.file.LinkOption
import kotlin.io.path.ExperimentalPathApi
import kotlin.io.path.deleteRecursively

internal data class FamilyPerson(val id: String, val name: String, val aliveOn: CivilDate?)

internal enum class OwnerStatus(val label: String, val missing: String?) {
    EstateUnsettled("Estate unsettled", "Confirm the estate record and heirs."),
    LivingOnRecord("Living on record", null),
    LivingStatusUnknown(
        "Living status unknown",
        "Confirm whether the owner is living. If deceased, find the death and estate records.",
    );

    companion object {
        fun read(owner: StoreRunner.Owner, aliveOn: CivilDate?, bornTo: CivilDate?, asOf: CivilDate?): OwnerStatus = when {
            owner.diedUnsettled -> EstateUnsettled
            Opening.livingOnRecord(aliveOn, bornTo, asOf) -> LivingOnRecord
            else -> LivingStatusUnknown
        }
    }
}

internal data class DeathMoment(
    val id: String,
    val name: String,
    val from: CivilDate?,
    val day: CivilDate,
    val refusals: List<FamilyStore.Stop> = emptyList(),
) {
    val settled: Boolean get() = refusals.isEmpty()
    val died: String get() = deathYears(from, day)

    fun refusalLines(): List<String> = refusals.distinctBy { it.code }.map { "$name's death is not worked out: ${it.reason}" }
}

private fun deathYears(from: CivilDate?, to: CivilDate): String =
    if (from == null || from.year == to.year) "${to.year}" else "${from.year} to ${to.year}"

internal data class PathEra(val id: String, val title: String)
internal data class StatuteQuote(val readingText: String, val cite: String, val text: String, val url: String)
internal data class Transfer(
    val from: String,
    val to: String,
    val fromName: String,
    val toName: String,
    val share: Rational,
    val quote: StatuteQuote,
    val death: Edit.DateRange,
    val era: PathEra,
    val effectiveOn: CivilDate,
) {
    fun passage(shareText: String) =
        "$fromName (died ${deathYears(death.from, death.to)}) passed $shareText to $toName under ${era.title}."

    fun deathText() = pathDeathText(fromName, death.from, death.to, era.title)
}

/** One line of descent: the first holder's [initial] share, each transfer on the way, and the [share] it ends on. */
internal data class SharePath(val initial: Rational, val share: Rational, val transfers: List<Transfer>) {
    /** The line written out step by step, as the page writes it. */
    val arithmetic: PathArithmetic get() = PathArithmetic(initial, transfers.map { it.fromName to it.share })
}
internal data class Holding(
    val owner: StoreRunner.Owner,
    val share: Rational,
    val paths: List<SharePath>,
    val status: OwnerStatus = OwnerStatus.read(owner, null, null, null),
    val refusalLines: List<String> = emptyList(),
) {
    val missing: List<String> get() = refusalLines + listOfNotNull(status.missing)
}
internal sealed interface OwnerReadFailure {
    data class OutOfRange(val stop: FamilyStore.Stop) : OwnerReadFailure
    data class Other(val error: Exception) : OwnerReadFailure
}

internal data class AsOfRefusal(val ranges: List<String>, val stop: FamilyStore.Stop)

internal data class Land(
    val moment: DeathMoment,
    val holdings: List<Holding> = emptyList(),
    val readFailure: OwnerReadFailure? = null,
    val asOfRefusal: AsOfRefusal? = null,
) {
    val day: CivilDate get() = moment.day
}

internal data class FamilySnapshot(
    val tract: String,
    val version: String,
    val storeHash: String,
    val days: List<Land>,
    val people: List<FamilyPerson>,
    val verificationFailure: String?,
    val canUndo: Boolean,
    val own: Boolean = false,
    private val assumptionsByDeath: Map<String, List<String>> = emptyMap(),
    private val noSpouseByDeath: Map<String, String> = emptyMap(),
    val courtTitle: String? = null,
    val courtStops: List<DeathMoment> = emptyList(),
    /** The tract's first holders, for the opening when no death is settled. */
    val holderIds: Set<String> = emptySet(),
) {
    val worksheetTitle: String get() = courtTitle ?: tract
    /** Edits are for Reed, the court family the app opens on: Undo rebuilds from its shipped store. */
    val editable: Boolean get() = !own && courtTitle == CourtFamilies.reedTitle && courtStops.isEmpty()
    val recordDate: CivilDate? get() = people.mapNotNull { it.aliveOn }.maxOrNull()

    /**
     * The day the family opens on, as the page opens it (Opening.index): the settled death with the
     * latest last day, so an overlapping range never opens on a date it leaves unclear. -1 for no days.
     */
    val openingIndex: Int get() =
        Opening.index(days.map { Opening.Death(it.moment.id, it.day, it.moment.settled) }, holderIds) ?: -1

    /** What the engine assumed for this death, in the engine's order. */
    fun assumptions(transfer: Transfer): List<String> = assumptionsByDeath[transfer.from].orEmpty()

    /**
     * The page's line for an entered family's heir who died in no marriage: the death settles as if
     * no spouse survived. Shown before the engine's assumptions.
     */
    fun noSpouse(transfer: Transfer): String? = noSpouseByDeath[transfer.from]
}

internal enum class ChildEligibility { Yes, No, Unknown }

internal interface FamilySession : AutoCloseable {
    val factsClearedOnOpen: Boolean get() = true
    val factsCleanupFailed: Boolean get() = false
    fun open(): FamilySnapshot
    fun addChild(
        name: String, parent: String, bornYear: String, aliveOn: String, eligibility: ChildEligibility?,
    ): FamilyStore.Attempt
    fun undo(): FamilySnapshot

    /**
     * Enters the facts into a verified copy of the rules-only store. Settles each death that holds
     * a share. If a later death is refused, the family shown keeps the shares already worked out.
     * Returns null when the form is incomplete.
     */
    fun startOwn(entry: OwnFamilyEntry, eras: List<OwnFamilyEntry.ElectionEra>): FamilyStore.OwnAttempt?

    /** Shows the court family again, checked from the shipped store as at launch. */
    fun backToCourt(): FamilySnapshot
    fun courtFamilies(): List<CourtFamily>
    fun openCourt(id: String): FamilySnapshot
    fun searchLaw(text: String): LawSearchResult

    /** The rule eras whose spouse share waits on a widow's election, read from the rules-only store. */
    fun electionEras(): List<OwnFamilyEntry.ElectionEra>
}

/** Owns the reference and working copy for one app session. Only its worker calls it. */
@OptIn(ExperimentalPathApi::class)
internal class FamilyStore(
    private val assets: AssetManager,
    private val cache: File,
    private val removeWorkingStore: (File) -> Boolean = { directory ->
        directory.toPath().deleteRecursively()
        true
    },
) : FamilySession {
    private val runner = StoreRunner(assets)
    private val queries = StoreQueries(assets)
    private val courts = CourtFamilies(assets)
    private val lawSearch = LawSearch(assets, cache)
    private val catalog by lazy { RefusalCopy.load(assets) }
    private val courtAssumptions by lazy {
        runCatching { CourtExample.read(assets)?.assumptions }.getOrNull().orEmpty()
    }
    private val edits = mutableListOf<List<Edit.Change>>()
    private var added = 0
    private var opened: Opened? = null
    override var factsClearedOnOpen = true
        private set
    override var factsCleanupFailed = false
        private set

    data class Stop(val code: String, val reason: String, val fix: String, val detail: String)
    sealed interface Attempt {
        data class Added(val snapshot: FamilySnapshot) : Attempt
        data class Refused(val stop: Stop) : Attempt
    }

    /** What "Work out shares" did. */
    sealed interface OwnAttempt {
        /** The entered family is shown with each settlement and any later refusal. */
        data class Shown(val snapshot: FamilySnapshot, val deaths: List<StoreRunner.Death>) : OwnAttempt
        /** The form stays open. A settlement refusal includes the death and all its reasons. */
        data class Refused(val stop: Stop, val death: StoreRunner.Death? = null) : OwnAttempt
        /** A field is wrong. The form keeps the entered facts. */
        data class Message(val text: String) : OwnAttempt
    }

    private data class Tract(val id: String, val name: String)
    private data class Reference(val version: String, val deaths: List<DeathMoment>, val owners: OwnerReads)
    private data class Opened(
        val directory: File, val snapshot: FamilySnapshot, val working: File = directory.resolve("working.rl"),
        val courtId: String? = null,
    )

    override fun open(): FamilySnapshot {
        factsClearedOnOpen = clearStaleStores()
        return rebuild(emptyList()).also { opened = it }.snapshot
    }

    private fun clearStaleStores(): Boolean {
        val directories = try {
            cache.listFiles { file ->
                file.name.startsWith("every-heir-") && Files.isDirectory(file.toPath(), LinkOption.NOFOLLOW_LINKS)
            }
        } catch (_: SecurityException) {
            return false
        } ?: return false
        var cleared = true
        for (directory in directories) {
            if (!clearLaunchItem(directory, removeWorkingStore)) cleared = false
        }
        return cleared
    }

    override fun addChild(
        name: String, parent: String, bornYear: String, aliveOn: String, eligibility: ChildEligibility?,
    ): Attempt {
        if (eligibility != ChildEligibility.Yes) {
            val code = if (eligibility == ChildEligibility.No) OwnFamilyEntry.childNotEligible
                else OwnFamilyEntry.inheritanceUnconfirmed
            return refuse(Reason(code, catalog[code]?.reason ?: code))
        }
        val trimmedName = name.trim()
        if (trimmedName.isEmpty()) return refuse(Reason("bad_value", "the new relative needs a name or a role"))
        val birth = bornYear.trim().takeIf { it.isNotEmpty() }?.let { year ->
            val from = civilDate("$year-01-01")
                ?: return refuse(Reason("bad_value", "born must be a year, such as 1905"))
            Edit.DateRange(from, from.withMonth(12).withDayOfMonth(31))
        }
        val alive = aliveOn.trim().takeIf { it.isNotEmpty() }?.let {
            civilDate(it) ?: return refuse(Reason("bad_value", "alive on must be a date, such as 1923-01-27"))
        }
        val id = "added-${added + 1}"
        return apply(listOf(
            Edit.Change.AddPerson(Edit.Person(id, trimmedName, born = birth, aliveOn = alive)),
            Edit.Change.AddChild(id, parent),
        ))
    }

    override fun undo(): FamilySnapshot {
        check(edits.isNotEmpty())
        val history = edits.dropLast(1)
        val courtId = checkNotNull(opened).courtId
        val next = if (courtId == null) rebuild(history, requireVerified = true) else rebuildCourt(courtId, history)
        close()
        opened = next
        edits.removeAt(edits.lastIndex)
        return next.snapshot
    }

    override fun startOwn(entry: OwnFamilyEntry, eras: List<OwnFamilyEntry.ElectionEra>): OwnAttempt? {
        val calls = when (val checked = entry.check(eras)) {
            OwnFamilyEntry.Checked.Incomplete -> return null
            is OwnFamilyEntry.Checked.Message -> return OwnAttempt.Message(checked.text)
            is OwnFamilyEntry.Checked.Refused ->
                return OwnAttempt.Refused(stop(Reason(checked.code, catalog[checked.code]?.reason ?: checked.code)))
            is OwnFamilyEntry.Checked.Ready -> checked.calls
        }
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-own-").toFile()
        var adopted = false
        try {
            val working = dir.resolve("own-family.rl")
            val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
            val digest = BundledStore.pinnedDigest(manifest, BundledStore.Store.RulesOnly)
            val attempt = BundledStore.openVerified(assets, working, store = BundledStore.Store.RulesOnly).use { db ->
                enterOwn(db, calls, digest)
            }
            if (attempt !is OwnAttempt.Shown) return attempt
            close()
            opened = Opened(dir, attempt.snapshot, working)
            adopted = true
            edits.clear()
            added = 0
            return attempt
        } finally {
            if (!adopted) discardWorkingStore(dir)
        }
    }

    /** Enter all facts before the first settlement freezes them. */
    private fun enterOwn(db: Database, calls: OwnFamilyEntry.Calls, digest: String): OwnAttempt {
        for (entry in calls.entries) {
            runner.enter(db, entry)?.let { return OwnAttempt.Refused(stop(it)) }
        }
        calls.stop?.let { code -> return OwnAttempt.Refused(stop(Reason(code, "an heir's evidence date is not a real day"))) }
        val deaths = runner.settleAll(db, OwnFamilyEntry.tractId)
        val last = deaths.last()
        val refusal = last.outcome as? Outcome.Refused
        val stops = refusal?.reasons.orEmpty().map { stop(it, own = true) }
        if (refusal != null && deaths.size == 1) {
            return OwnAttempt.Refused(stops.first(), last)
        }
        val refused = if (refusal == null) emptyMap() else mapOf(last.person to stops)
        val snapshot = db.connect().use { conn ->
            val moments = deathMoments(conn, refused)
            read(
                conn, EngineVersion.read(conn, assets), digest, canUndo = false, deaths = moments, own = true,
                assumptionsByDeath = deaths.settledPlans().assumptionsByDeath(),
            )
        }
        // Verify the opening date before replacing the family shown.
        val land = snapshot.days[snapshot.openingIndex]
        when (val failure = land.readFailure) {
            is OwnerReadFailure.OutOfRange -> return OwnAttempt.Refused(
                stop(Reason(Settle.outOfRange, "a share of ${OwnFamilyEntry.tractId} on ${land.day} does not fit in 64 bits")),
            )
            is OwnerReadFailure.Other -> throw failure.error
            null -> Unit
        }
        return OwnAttempt.Shown(snapshot, deaths)
    }

    override fun electionEras(): List<OwnFamilyEntry.ElectionEra> {
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-eras-").toFile()
        try {
            return BundledStore.openVerified(assets, dir.resolve("rules-only.rl"), readOnly = true, store = BundledStore.Store.RulesOnly)
                .use { db ->
                    db.connect().use { conn ->
                        queries.run(conn, "election_eras").map {
                            OwnFamilyEntry.ElectionEra(it.text("start"), it.optionalText("end"))
                        }
                    }
                }
        } finally {
            dir.deleteRecursively()
        }
    }

    override fun backToCourt(): FamilySnapshot {
        return replaceCourt(rebuild(emptyList()))
    }

    override fun courtFamilies(): List<CourtFamily> = courts.list()

    /** Reed opens from the shipped court store as at launch; any other family from its pinned export. */
    override fun openCourt(id: String): FamilySnapshot =
        if (id == CourtFamilies.reedId) backToCourt() else replaceCourt(rebuildCourt(id, emptyList()))

    override fun searchLaw(text: String): LawSearchResult = lawSearch.search(text)

    private fun replaceCourt(next: Opened): FamilySnapshot {
        close()
        opened = next
        edits.clear()
        added = 0
        return next.snapshot
    }

    override fun close() {
        val old = opened
        opened = null
        old?.let { discardWorkingStore(it.directory) }
    }

    private fun discardWorkingStore(directory: File) {
        if (!clearLaunchItem(directory, removeWorkingStore)) factsCleanupFailed = true
    }

    private fun apply(changes: List<Edit.Change>): Attempt {
        val current = checkNotNull(opened)
        val previous = current.snapshot
        check(previous.verificationFailure == null && previous.courtStops.isEmpty())
        val result = Database.open(current.working.path).use { db ->
            val outcome = try {
                runner.edit(db, changes) { conn, _ ->
                    // A prospective holdings failure must roll back the whole edit.
                    read(conn, previous.version, previous.storeHash, canUndo = true)
                        .days.forEach { land ->
                            when (val failure = land.readFailure) {
                                is OwnerReadFailure.OutOfRange -> throw UnreadableShare(failure.stop)
                                is OwnerReadFailure.Other -> throw failure.error
                                null -> Unit
                            }
                        }
                }
            } catch (error: UnreadableShare) {
                return Attempt.Refused(error.stop)
            }
            if (!outcome.result.committed) {
                return refuse(Reason(outcome.result.codes.first(), outcome.result.message))
            }
            edits += changes
            added++
            // Read committed holdings from the store before publishing the new screen state.
            db.connect().use { conn ->
                read(
                    conn, previous.version, previous.storeHash, canUndo = true,
                    assumptionsByDeath = outcome.settled.assumptionsByDeath(),
                ).copy(courtTitle = previous.courtTitle)
            }
        }
        opened = current.copy(snapshot = result)
        return Attempt.Added(result)
    }

    private class UnreadableShare(val stop: Stop) : IllegalStateException(stop.detail)

    private fun refuse(reason: Reason): Attempt.Refused = Attempt.Refused(stop(reason))

    private fun stop(reason: Reason, own: Boolean = false): Stop {
        if (own && reason.code == "no_heirs_in_scope") {
            val enteredHere = "No spouse or descendant of this person is entered here. Add them to work out this death."
            return Stop(reason.code, enteredHere, "", enteredHere)
        }
        val copy = catalog[reason.code]
        val text = copy?.reason ?: if (own) reason.code else reason.message
        return Stop(reason.code, text, copy?.fix.orEmpty(), reason.message)
    }

    private fun rebuildCourt(id: String, history: List<List<Edit.Change>>): Opened {
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-court-").toFile()
        val target = dir.resolve("working.rl")
        try {
            val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
            val digest = BundledStore.pinnedDigest(manifest, BundledStore.Store.RulesOnly)
            val snapshot = courts.open(id, target) { db, family, replay ->
                val verdict = courts.verdict(courts.exportOf(id), db, replay)
                val refused = replay.mapNotNull { death ->
                    val outcome = death.outcome as? Outcome.Refused ?: return@mapNotNull null
                    death.person to outcome.reasons.map { stop(it) }
                }.toMap()
                var plans = replay.settledPlans()
                for (batch in history) {
                    val outcome = runner.edit(db, batch)
                    check(outcome.result.committed) { outcome.result.message }
                    plans = outcome.settled
                }
                db.connect().use { conn ->
                    val moments = deathMoments(conn, refused)
                    read(
                        conn, EngineVersion.read(conn, assets), digest, canUndo = history.isNotEmpty(),
                        verificationFailure = verdict, deaths = moments.filter { it.settled },
                        assumptionsByDeath = plans.assumptionsByDeath(),
                    ).copy(courtTitle = family.title, courtStops = moments.filterNot { it.settled })
                }
            }
            return Opened(dir, snapshot, target, id)
        } catch (error: Exception) {
            discardWorkingStore(dir)
            throw error
        }
    }

    private fun rebuild(history: List<List<Edit.Change>>, requireVerified: Boolean = false): Opened {
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-").toFile()
        try {
            val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
            val digest = BundledStore.pinnedDigest(manifest)
            val reference = BundledStore.openVerified(assets, dir.resolve("reference.rl"), true).use { db ->
                db.connect().use { conn ->
                    val deaths = deathMoments(conn)
                    Reference(EngineVersion.read(conn, assets), deaths, readOwnerRows(conn, deaths))
                }
            }
            val snapshot = BundledStore.openVerified(assets, dir.resolve("working.rl")).use { db ->
                db.connect().use { conn -> transact(conn, { true }) { queries.run(conn, "clear_derived") } }
                val replay = runner.replay(db, reference.deaths.map { it.id })
                val refused = replay.firstNotNullOfOrNull { death ->
                    val outcome = death.outcome as? Outcome.Refused
                    outcome?.let { "${death.person}: ${it.reasons.first().code}" }
                }
                val actual = db.connect().use { readOwnerRows(it, reference.deaths) }
                val verdict = when {
                    refused != null -> "a death did not settle again ($refused)"
                    reference.owners.isEmpty() -> "the store holds no settled death to check"
                    actual.values.any { it.isFailure } || reference.owners.values.any { it.isFailure } ->
                        "the owners could not be read back at every settled death"
                    actual != reference.owners -> "the owners read back differ from the shipped store's"
                    else -> null
                }
                check(!requireVerified || verdict == null) { "The fresh copy did not verify: $verdict" }
                var plans = replay.settledPlans()
                for (batch in history) {
                    val outcome = runner.edit(db, batch)
                    check(outcome.result.committed) { outcome.result.message }
                    plans = outcome.settled
                }
                val assumptions = plans.assumptionsByDeath()
                db.connect().use { conn ->
                    read(
                        conn, reference.version, digest, history.isNotEmpty(), verdict, reference.deaths,
                        assumptionsByDeath = if (history.isEmpty()) assumptions + courtAssumptions else assumptions,
                    ).copy(courtTitle = CourtFamilies.reedTitle)
                }
            }
            return Opened(dir, snapshot)
        } catch (error: Exception) {
            discardWorkingStore(dir)
            throw error
        }
    }

    private fun tract(conn: Database.Connection): Tract {
        val row = queries.run(conn, "store_nodes").filter { "Tract" in it.strings("labels") }
            .map { it.map("props") }.minBy { it.text("id") }
        return Tract(row.text("id"), row.optionalText("name") ?: row.text("id"))
    }

    private fun deathMoments(conn: Database.Connection, refused: Map<String, List<Stop>> = emptyMap()): List<DeathMoment> {
        val people = queries.run(conn, "family").single().nested("people").associateBy { it.text("id") }
        return queries.run(conn, "deaths").map { it.deathRow() }.filter { it.settled || it.id in refused }.map {
            val person = people.getValue(it.id)
            DeathMoment(it.id, it.name, person.day("died_from"), requireNotNull(person.day("died_to")), refused[it.id].orEmpty())
        }
    }

    private fun readOwnerRows(conn: Database.Connection, deaths: List<DeathMoment>): OwnerReads {
        val tract = tract(conn)
        return deaths.associate { it.day to readOwners(conn, tract.id, it.day) }
    }

    private fun readOwners(conn: Database.Connection, tract: String, day: CivilDate): Result<List<StoreRunner.Owner>> =
        try {
            Result.success(runner.owners(conn, tract, day))
        } catch (error: Exception) {
            Result.failure(error)
        }

    internal fun readTransfers(conn: Database.Connection): List<Transfer> =
        buildTransfers(readTransferRows(conn))

    internal fun readTransferRows(conn: Database.Connection): TransferRows {
        val edges = queries.run(conn, "store_relationships").filter { it["type"] == "PASSED_TO" }
        val nodes = queries.run(conn, "store_nodes")
        val cited = edges.map { edge ->
            val props = edge.map("props")
            mapOf("era" to props.text("rule"), "quote" to props.text("quote"))
        }.distinct()
        val quotes = queries.run(conn, "quotes_cited", mapOf("cited" to cited)).associate { row ->
            (row.text("era") to row.text("id")) to
                StatuteQuote(row.text("reading_text"), row.text("cite"), row.text("text"), row.text("url"))
        }
        check(quotes.size == cited.size) { "A share's quote is missing from the store." }
        return TransferRows(edges, nodes, quotes)
    }

    internal fun read(
        conn: Database.Connection,
        version: String,
        digest: String,
        canUndo: Boolean,
        verificationFailure: String? = null,
        deaths: List<DeathMoment> = deathMoments(conn),
        own: Boolean = false,
        assumptionsByDeath: Map<String, List<String>> = emptyMap(),
    ): FamilySnapshot {
        val tract = tract(conn)
        val family = queries.run(conn, "family").single()
        val personRows = family.nested("people")
        val peopleById = personRows.associateBy { it.text("id") }
        val people = personRows.map { FamilyPerson(it.text("id"), it.text("name"), it.day("alive_on")) }
        val holders = queries.run(conn, "tract_holders", mapOf("tract" to tract.id))
        val transfers = readTransfers(conn).groupBy { it.from }
        val refusalLines = deaths.filterNot { it.settled }.associate { it.id to it.refusalLines() }
        val days = deaths.map { moment ->
            val day = moment.day
            val refusal = readAsOfRefusal(conn, tract.id, day, peopleById)
            if (refusal != null) return@map Land(moment, asOfRefusal = refusal)
            val owners = readOwners(conn, tract.id, day).getOrElse { error ->
                val failure = when (error) {
                    is StoreRunner.HoldingsOutOfRange -> OwnerReadFailure.OutOfRange(
                        stop(Reason(Settle.outOfRange, "a share on this date does not fit 64 bits")),
                    )
                    is Exception -> OwnerReadFailure.Other(error)
                    else -> throw error
                }
                return@map Land(moment, readFailure = failure)
            }
            val paths = mutableMapOf<String, MutableList<SharePath>>()
            fun walk(person: String, path: SharePath) {
                val outgoing = transfers[person].orEmpty().filter { it.effectiveOn <= day }
                if (outgoing.isEmpty()) {
                    paths.getOrPut(person) { mutableListOf() }.add(path)
                    return
                }
                check(path.transfers.size < Settle.chainBound)
                for (transfer in outgoing) {
                    walk(transfer.to, SharePath(path.initial, path.share * transfer.share, path.transfers + transfer))
                }
            }
            for (holder in holders) {
                val initial = Rational.fromWire(holder.text("num"), holder.text("den"))
                walk(holder.text("person"), SharePath(initial, initial, emptyList()))
            }
            check(owners.map { it.id }.toSet() == paths.keys) { "The paths and holdings differ on $day." }
            val holdings = owners.map { owner ->
                val share = Rational.fromWire(owner.num, owner.den)
                // Shortest line first, as the page orders them (web/src/engine/paths.ts); ties keep the walk's order.
                val lines = paths.getValue(owner.id).sortedBy { it.transfers.size }
                check(lines.size.toLong() == owner.paths && lines.fold(Rational.zero) { sum, line -> sum + line.share } == share) {
                    "The paths and holding differ for ${owner.id} on $day."
                }
                val person = peopleById[owner.id]
                val status = OwnerStatus.read(owner, person?.day("alive_on"), person?.day("born_to"), day)
                val notes = if (owner.diedUnsettled) refusalLines[owner.id].orEmpty() else emptyList()
                Holding(owner, share, lines, status, notes)
            }
            Land(moment, holdings)
        }
        // The page's line for each settled death of an entered family's heir who is in no marriage
        // (web/src/ui/marriages.ts, noSpouseLines): the engine settles it as if no spouse survived.
        // A first holder's death never gets it.
        val holderIds = holders.map { it.text("person") }.toSet()
        val noSpouse = if (!own) emptyMap() else transfers.keys.filter { it !in holderIds }.filter { id ->
            queries.run(conn, "spouses", mapOf("x" to id)).isEmpty()
        }.associateWith { id ->
            "No surviving spouse was entered for ${peopleById[id]?.text("name") ?: id}. This assumes none survived."
        }
        return FamilySnapshot(
            tract.name, version, digest, days, people, verificationFailure, canUndo, own, assumptionsByDeath, noSpouse,
            holderIds = holderIds,
        )
    }

    private fun readAsOfRefusal(
        conn: Database.Connection, tract: String, day: CivilDate, peopleById: Map<String, Row>,
    ): AsOfRefusal? {
        val unclear = queries.run(conn, "holdings_unclear", mapOf("tract" to tract, "as_of" to day.toString()))
        if (unclear.isEmpty()) return null
        val ranges = unclear.map { row ->
            val person = peopleById.getValue(row.text("id"))
            deathSentence(row.text("name"), requireNotNull(person.day("died_from")), requireNotNull(person.day("died_to")))
        }
        // The words come only from the bundled catalogue. A missing row shows the code alone,
        // and StoreParityTest fails before a build ships without it.
        val code = "as_of_unclear"
        val copy = catalog[code]
        val reason = copy?.reason.orEmpty()
        return AsOfRefusal(ranges, Stop(code, reason, copy?.fix.orEmpty(), reason))
    }
}

internal data class TransferRows(
    val edges: List<Row>,
    val nodes: List<Row>,
    val quotes: Map<Pair<String, String>, StatuteQuote>,
)

internal fun buildTransfers(rows: TransferRows): List<Transfer> {
    val people = rows.nodes.filter { "Person" in it.strings("labels") }
        .map { it.map("props") }.associateBy { it.text("id") }
    val rules = rows.nodes.filter { "Rule" in it.strings("labels") }
        .map { it.map("props") }.filter { it["verified"] == true }.associateBy { it.text("id") }
    return rows.edges.map { edge ->
        val from = edge.text("start")
        val to = edge.text("end")
        val props = edge.map("props")
        val rule = props.text("rule")
        val title = rules[rule]?.get("title") as? String
        check(!title.isNullOrBlank()) { "Missing rule title for $rule." }
        val person = people[from]
        val diedFrom = person?.get("died_from") as? CivilDate
        val diedTo = person?.get("died_to") as? CivilDate
        check(diedFrom != null && diedTo != null) { "Missing death range for $from." }
        Transfer(
            from = from,
            to = to,
            fromName = person?.get("name") as? String ?: from,
            toName = people[to]?.get("name") as? String ?: to,
            share = Rational.of(props.integer("num"), props.integer("den")),
            quote = rows.quotes.getValue(rule to props.text("quote")),
            death = Edit.DateRange(diedFrom, diedTo),
            era = PathEra(rule, title),
            effectiveOn = requireNotNull(props.day("died_to")),
        )
    }
}

private typealias OwnerReads = Map<CivilDate, Result<List<StoreRunner.Owner>>>

private fun List<StoreRunner.Death>.settledPlans() = mapNotNull { (it.outcome as? Outcome.Ok)?.value }

private fun List<Plan>.assumptionsByDeath() = associate { it.decedent to it.assumptions }

@Suppress("UNCHECKED_CAST")
private fun Row.map(key: String): Row = getValue(key) as Row
