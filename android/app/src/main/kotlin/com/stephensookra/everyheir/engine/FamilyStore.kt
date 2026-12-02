package com.stephensookra.everyheir.engine

import ai.relatedb.Database
import android.content.res.AssetManager
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.Edit
import com.stephensookra.everyheir.core.Outcome
import com.stephensookra.everyheir.core.Plan
import com.stephensookra.everyheir.core.Rational
import com.stephensookra.everyheir.core.Reason
import com.stephensookra.everyheir.core.Settle
import com.stephensookra.everyheir.core.civilDate
import java.io.File
import java.nio.file.Files

internal data class FamilyPerson(val id: String, val name: String, val aliveOn: CivilDate?)
internal data class FamilyLink(val child: String, val parent: String)
internal data class DeathMoment(val id: String, val name: String, val day: CivilDate)
internal data class Statute(val title: String, val line: String, val source: String)
internal data class Transfer(
    val from: String, val to: String, val day: CivilDate, val share: Rational, val statute: Statute,
)
internal data class SharePath(val holder: String, val share: Rational, val transfers: List<Transfer>)
internal data class Holding(val owner: StoreRunner.Owner, val share: Rational, val paths: List<SharePath>)
internal data class Land(val day: CivilDate, val holdings: List<Holding>, val missing: List<String>)
internal data class FamilySnapshot(
    val tract: String,
    val version: String,
    val storeHash: String,
    val days: List<Land>,
    val people: List<FamilyPerson>,
    val links: List<FamilyLink>,
    val deaths: List<DeathMoment>,
    val whatIf: Boolean,
) {
    val today: Land get() = days.last()
    val recordDate: CivilDate? get() = people.mapNotNull { it.aliveOn }.maxOrNull()
}

/** Owns the verified reference and working copy for one app session. Only its worker calls it. */
internal class FamilyStore(
    private val assets: AssetManager,
    private val cache: File,
    private val today: CivilDate = CivilDate.now(),
) : AutoCloseable {
    private val runner = StoreRunner(assets)
    private val queries = StoreQueries(assets)
    private val catalog by lazy { RefusalCopy.load(assets) }
    private val edits = mutableListOf<List<Edit.Change>>()
    private var opened: Opened? = null

    data class Stop(val code: String, val reason: String, val fix: String)
    sealed interface Attempt {
        data class Added(val snapshot: FamilySnapshot) : Attempt
        data class Refused(val stop: Stop) : Attempt
    }

    private data class Tract(val id: String, val name: String)
    private data class Opened(val directory: File, val snapshot: FamilySnapshot) {
        val working: File get() = directory.resolve("working.rl")
    }

    fun open(): FamilySnapshot = rebuild(emptyList()).also { opened = it }.snapshot

    fun addChild(name: String, parent: String, bornYear: String, aliveOn: String): Attempt {
        val birth = bornYear.trim().takeIf { it.isNotEmpty() }?.let { year ->
            val from = civilDate("$year-01-01") ?: return badFormat("Enter a four-digit birth year.")
            Edit.DateRange(from, from.withMonth(12).withDayOfMonth(31))
        }
        val alive = aliveOn.trim().takeIf { it.isNotEmpty() }?.let {
            civilDate(it) ?: return badFormat("Use YYYY-MM-DD for the date last known alive.")
        }
        if (name.isBlank()) return badFormat("Enter a name or role.")
        val id = "android-added-${edits.size + 1}"
        return apply(listOf(
            Edit.Change.AddPerson(Edit.Person(id, name.trim(), born = birth, aliveOn = alive)),
            Edit.Change.AddChild(id, parent),
        ))
    }

    fun breakIt(parent: String): Attempt = apply(listOf(Edit.Change.AddChild(parent, parent)))

    fun undo(): FamilySnapshot {
        val keep = edits.dropLast(1)
        val next = rebuild(keep)
        close()
        opened = next
        edits.removeAt(edits.lastIndex)
        return next.snapshot
    }

    override fun close() {
        opened?.directory?.deleteRecursively()
        opened = null
    }

    private fun apply(changes: List<Edit.Change>): Attempt {
        val current = checkNotNull(opened)
        val previous = current.snapshot
        val result = Database.open(current.working.path).use { db ->
            val outcome = try {
                runner.edit(db, changes) { conn, plans ->
                    // Validate prospective paths and totals while a failure can still roll back.
                    read(conn, previous.version, previous.storeHash, plans, whatIf = true)
                }
            } catch (_: StoreRunner.HoldingsOutOfRange) {
                return refuse(Reason(Settle.outOfRange, "The share is too large to verify."))
            }
            if (!outcome.result.committed) {
                return refuse(Reason(outcome.result.codes.first(), outcome.result.message))
            }
            edits += changes
            db.connect().use { conn ->
                read(conn, previous.version, previous.storeHash, outcome.settled, whatIf = true)
            }
        }
        opened = current.copy(snapshot = result)
        return Attempt.Added(result)
    }

    private fun badFormat(fix: String): Attempt.Refused = refuse(Reason("bad_value", fix), fix)

    private fun refuse(reason: Reason, fix: String? = null): Attempt.Refused {
        val copy = catalog[reason.code]
        return Attempt.Refused(Stop(reason.code, copy?.reason ?: reason.message, fix ?: copy?.fix.orEmpty()))
    }

    private fun rebuild(history: List<List<Edit.Change>>): Opened {
        val dir = Files.createTempDirectory(cache.toPath(), "every-heir-").toFile()
        try {
            val manifest = assets.open("data/MANIFEST.sha256").bufferedReader().use { it.readText() }
            val digest = BundledStore.pinnedDigest(manifest)
            val (version, deaths, expected) = BundledStore.openVerified(assets, dir.resolve("reference.rl"), true).use { db ->
                db.connect().use { conn ->
                    val people = deathMoments(conn)
                    check(people.isNotEmpty()) { "The store contains no settled death to verify." }
                    val tract = tract(conn)
                    val holdings = dates(people).map { runner.owners(conn, tract.id, it) }
                    check(holdings.all { it.isNotEmpty() }) { "The store contains an empty holding result." }
                    Triple(EngineVersion.read(conn, assets), people, holdings)
                }
            }
            val working = dir.resolve("working.rl")
            val snapshot = BundledStore.openVerified(assets, working).use { db ->
                db.connect().use { conn -> transact(conn, { true }) { queries.run(conn, "clear_derived") } }
                var plans = runner.replay(db, deaths.map { it.id }).map { death ->
                    when (val outcome = death.outcome) {
                        is Outcome.Ok -> outcome.value
                        is Outcome.Refused -> error("${death.person}: ${outcome.reasons.first().code}")
                    }
                }
                db.connect().use { conn ->
                    val tract = tract(conn)
                    check(dates(deaths).map { runner.owners(conn, tract.id, it) } == expected) {
                        "The replayed holdings differ from the verified store."
                    }
                }
                for (batch in history) {
                    val outcome = runner.edit(db, batch)
                    check(outcome.result.committed) { outcome.result.message }
                    plans = outcome.settled
                }
                db.connect().use { conn -> read(conn, version, digest, plans, history.isNotEmpty()) }
            }
            return Opened(dir, snapshot)
        } catch (error: Exception) {
            dir.deleteRecursively()
            throw error
        }
    }

    private fun tract(conn: Database.Connection): Tract {
        val row = queries.run(conn, "store_nodes").single { "Tract" in it.strings("labels") }
        val props = row.map("props")
        return Tract(props.text("id"), props.text("name"))
    }

    private fun deathMoments(conn: Database.Connection): List<DeathMoment> {
        val people = queries.run(conn, "family").single().nested("people").associateBy { it.text("id") }
        return queries.run(conn, "deaths").map { it.deathRow() }.filter { it.settled }.map {
            DeathMoment(it.id, it.name, requireNotNull(people.getValue(it.id).day("died_to")))
        }
    }

    private fun dates(deaths: List<DeathMoment>): List<CivilDate> =
        (deaths.map { it.day }.filter { it < today } + today).distinct().sorted()

    private fun read(
        conn: Database.Connection, version: String, digest: String, plans: List<Plan>, whatIf: Boolean,
    ): FamilySnapshot {
        val tract = tract(conn)
        val family = queries.run(conn, "family").single()
        val people = family.nested("people").map { FamilyPerson(it.text("id"), it.text("name"), it.day("alive_on")) }
        val names = people.associate { it.id to it.name }
        val links = family.nested("children").map { FamilyLink(it.text("child"), it.text("parent")) }
        val deaths = deathMoments(conn)
        val moments = deaths.associateBy { it.id }
        val holders = queries.run(conn, "tract_holders", mapOf("tract" to tract.id))
        val transfers = plans.associate { plan ->
            val death = moments.getValue(plan.decedent)
            val context = queries.run(conn, "death_context", mapOf("x" to death.id)).single()
            val era = context.nested("eras").single { it.text("id") == plan.eraId }
            val quotes = era.nested("quotes").associateBy { it.text("id") }
            death.id to plan.shares.map { share ->
                val quote = quotes.getValue(share.quote)
                Transfer(
                    death.name, names.getValue(share.heir), death.day, share.share,
                    Statute(era.text("title"), quote.text("text"), quote.text("url")),
                ) to share.heir
            }
        }
        val days = dates(deaths).map { day ->
            val paths = mutableMapOf<String, MutableList<SharePath>>()
            fun walk(person: String, path: SharePath) {
                val outgoing = transfers[person].orEmpty().filter { it.first.day <= day }
                if (outgoing.isEmpty()) {
                    paths.getOrPut(person) { mutableListOf() }.add(path)
                    return
                }
                check(path.transfers.size < Settle.chainBound)
                for ((transfer, heir) in outgoing) {
                    walk(heir, path.copy(share = path.share * transfer.share, transfers = path.transfers + transfer))
                }
            }
            for (holder in holders) {
                val id = holder.text("person")
                walk(id, SharePath(names.getValue(id), Rational.fromWire(holder.text("num"), holder.text("den")), emptyList()))
            }
            val owners = runner.owners(conn, tract.id, day)
            check(owners.map { it.id }.toSet() == paths.keys) { "The paths and holdings differ on $day." }
            val holdings = owners.map { owner ->
                val share = Rational.fromWire(owner.num, owner.den)
                val lines = paths.getValue(owner.id)
                check(lines.size.toLong() == owner.paths && lines.fold(Rational.zero) { sum, line -> sum + line.share } == share) {
                    "The paths and holding differ for ${owner.id} on $day."
                }
                Holding(owner, share, lines)
            }
            val missing = holdings.filter { it.owner.diedUnsettled }.map { "${it.owner.name}: heirs still unresolved." } +
                queries.run(conn, "holdings_unclear", mapOf("tract" to tract.id, "as_of" to day.toString()))
                    .map { "${it.text("name")}: date of death still unclear." }
            Land(day, holdings.sortedWith(compareByDescending<Holding> { it.share }.thenBy { it.owner.name }), missing)
        }
        return FamilySnapshot(tract.name, version, digest, days, people, links, deaths, whatIf)
    }
}

@Suppress("UNCHECKED_CAST")
private fun Row.map(key: String): Row = getValue(key) as Row
