import EveryHeirCore
import Foundation
import Relate
import SwiftUI

/// A death on the timeline. Owners are read at the end of its date range.
struct Moment: Equatable, Sendable, Identifiable {
    let id: String
    let name: String
    let diedFrom: CivilDate?
    let asOf: CivilDate
    /// The rule eras the death's dates fall in, with their quotes. The plan names the one used.
    let eras: [EraInfo]
    /// The codes of a stopped death. A settled death has none.
    var refusalCodes: [String]? = nil
    var unclearRanges: [String] = []

    var settled: Bool { refusalCodes == nil }

    /// The death's year, or its range of years: "1920", "1898 to 1899".
    var died: String {
        guard let from = diedFrom, from.year != asOf.year else { return String(asOf.year) }
        return "\(from.year) to \(asOf.year)"
    }

    func refusalNotes(refusals: Refusals?, typedIn: Bool) -> [String] {
        var seen: Set<String> = []
        return (refusalCodes ?? []).filter { seen.insert($0).inserted }.map { code in
            let enteredReason = typedIn ? Refusals.enteredReason(for: code) : nil
            let reason = enteredReason ?? refusals?.entry(code)?.reason ?? code
            return "\(name)'s death is not worked out: \(reason)"
        }
    }
}

struct EraInfo: Equatable, Sendable {
    let id: String
    let title: String
    let quotes: [QuoteRow]
}

/// What the screens read from the working copy after the last commit.
struct Snapshot: Equatable, Sendable {
    let tract: String
    let tractName: String
    let holders: [TractHolderRow]
    /// The settled deaths in order, followed by the stopped death if there is one.
    let moments: [Moment]
    let people: [FamilyRow.PersonRow]
    let children: [FamilyRow.LinkRow]
    /// The engine's plan for each settled death, from the last replay.
    let plans: [Plan]
    /// Every quote a planned share cites, from `quotes_cited`.
    let quotes: [CitedQuoteRow]

    /// The quote a share cites: its plan's era and the share's quote id, as the export joins them.
    func quote(era: String, id: String) -> CitedQuoteRow? { quotes.first { $0.era == era && $0.id == id } }

    /// The date of the record: the latest day anyone is known to be alive.
    var recordDate: CivilDate? { people.compactMap { $0.alive_on?.civil }.max() }

    func name(_ id: String) -> String { people.first { $0.id == id }?.name ?? id }
}

/// The result of the first-launch check: the working copy, settled again on this phone, reads
/// the same owners as the shipped store at every settled death's date, or it does not.
enum Verdict: Equatable, Sendable {
    case verified
    case notVerified(String)
}

/// One relative to add from the short form: a child of someone already in the family.
struct Relative: Equatable, Sendable {
    enum Eligibility: String, CaseIterable, Sendable {
        case yes = "Yes"
        case no = "No"
        case unknown = "Unknown"
    }

    var name: String
    var parent: String {
        didSet {
            if parent != oldValue { eligibility = nil }
        }
    }
    /// A year such as "1905", or empty when the birth is not known.
    var bornYear: String
    /// A date such as "1923-01-27", or empty.
    var aliveOn: String
    var eligibility: Eligibility? = nil
}

/// What the last edit did, for the sheet.
enum EditReport: Equatable, Sendable {
    case added(Change)
    case refused(StopCard)

    struct Change: Equatable, Sendable {
        let name: String
        let before: [OwnerRow]
        let after: [OwnerRow]
    }
}

/// A refusal as the stop card shows it: the code, the reason, the fix.
struct StopCard: Equatable, Sendable {
    let code: String
    let reason: String
    let fix: String
    /// Extra detail when it differs from the reason.
    let detail: String

    /// A card whose words come only from the bundled catalogue's row for `code`. A missing row
    /// shows the code alone, and FamilySessionTests fails before a build ships without it.
    init(catalogued code: String, refusals: Refusals?) {
        let entry = refusals?.entry(code)
        self.code = code
        reason = entry?.reason ?? ""
        fix = entry?.fix ?? ""
        detail = reason
    }

    init(code: String, detail: String, refusals: Refusals?, typedIn: Bool = false) {
        let entry = refusals?.entry(code)
        self.code = code
        if typedIn, let reason = Refusals.enteredReason(for: code) {
            self.reason = reason
            self.fix = ""
            self.detail = reason
        } else {
            self.reason = entry?.reason ?? detail
            self.fix = entry?.fix ?? ""
            self.detail = detail
        }
    }
}

struct AsOfRefusal: Equatable, Sendable {
    let ranges: [String]
    let card: StopCard

    init?(ranges: [String], refusals: Refusals?) {
        guard !ranges.isEmpty else { return nil }
        self.ranges = ranges
        card = StopCard(catalogued: "as_of_unclear", refusals: refusals)
    }
}

/// The app's one family: the bundled store, checked by hash, opened read-only for reference,
/// copied, cleared of its derived edges and settled again on this phone, then compared. Edits
/// run on the working copy, each in one write transaction (StoreEdit). Undo rebuilds the
/// working copy from the shipped store and replays every committed edit but the last.
@MainActor
final class FamilySession: ObservableObject {
    enum Stage: Equatable {
        case opening
        case ready(Verdict)
        case failed(String)
    }

    enum Failure: Error, Equatable {
        case noTract
        case noDeathDate(String)
        case replayRefused([String])
        /// An edit or Undo was settling while the worksheet read the store, so its owners and
        /// its plans could come from two different states. Nothing was shown.
        case settling
    }

    @Published private(set) var stage: Stage = .opening
    @Published private(set) var version = ""
    @Published private(set) var storeHash = ""
    @Published private(set) var database: Database?
    @Published private(set) var snapshot: Snapshot?
    /// Which death's date the land screen shows.
    @Published var selected = 0
    @Published private(set) var report: EditReport?
    @Published private(set) var busy = false
    @Published private(set) var cleanupNotice: String?
    /// The child links of the entered family currently shown. Nil for the court family.
    @Published private(set) var ownLinks: [Settle.ChildLink]?
    /// The court family shown, by its export's id. Nil while an entered family is shown.
    @Published private(set) var courtID: String? = CourtFamilies.reed
    private static let courtAssumptions = CourtExample.read()?.assumptions ?? [:]
    /// The shown court family's assumptions for its settled deaths, from its export.
    private var shownAssumptions: [String: [String]] = FamilySession.courtAssumptions
    /// Each court family's title, from its pinned export, in the web page's order. A family whose
    /// bundled export is not the pinned one is left out.
    static let courtFamilies: [(id: String, title: String)] = CourtFamilies.ids.compactMap { id in
        CourtFamilies.load(id).map { (id, $0.title) }
    }
    /// The rule eras that need the widow's election, which the own-family form asks about, read
    /// with the shared election_eras statement from the rules-only store when the form opens. Nil
    /// until read: as on the web, shares are not worked out before.
    @Published private(set) var electionEras: [OwnFamilyEntry.ElectionEra]?
    @Published private(set) var electionErasFailed = false
    /// Raised when an edit or Undo starts, so a read that overlapped one can tell.
    private var generation = 0
    private(set) var committed: [[Edit.Change]] = []
    private var added = 0
    private var directory: URL?
    private var workRoot: URL
    private let fallbackWorkRoot: URL
    private let removeItem: (URL) throws -> Void
    /// Where the app writes worksheet PDFs.
    let pdfRoot: URL
    /// Where builds before 5 wrote the worksheet PDF, straight into the temporary directory.
    /// Launch removes those files too.
    let legacyPDFRoot: URL
    let refusals: Refusals?
    #if DEBUG
        /// Tests only: make the next read after a committed edit fail, as a store error would.
        var failNextRefreshForTests = false
        /// Tests only: make the next Undo fail, as a store error during its replay would.
        var failNextUndoForTests = false
        /// Tests only: runs when the launch replay is done and before its family is shown, as a
        /// person's tap during a slow launch would.
        var afterOpenReplayForTests: (() async -> Void)?
    #endif

    init(
        workRoot: URL? = nil, pdfRoot: URL? = nil, legacyPDFRoot: URL? = nil,
        removeItem: @escaping (URL) throws -> Void = { try FileManager.default.removeItem(at: $0) }
    ) {
        self.workRoot = workRoot ?? Self.defaultWorkRoot
        fallbackWorkRoot = workRoot.map { root in
            root.deletingLastPathComponent().appendingPathComponent("\(root.lastPathComponent)-fallback", isDirectory: true)
        } ?? FileManager.default.temporaryDirectory.appendingPathComponent("every-heir-working", isDirectory: true)
        self.pdfRoot =
            pdfRoot ?? FileManager.default.temporaryDirectory.appendingPathComponent("worksheets", isDirectory: true)
        self.legacyPDFRoot = legacyPDFRoot ?? FileManager.default.temporaryDirectory
        self.removeItem = removeItem
        refusals = try? Refusals.load()
    }

    /// Where entered facts are worked on. Launch clears the whole folder (`open()`), so the state
    /// worksheet keeps its temporary stores under it too (StateWorksheet.workRoot).
    nonisolated static var defaultWorkRoot: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("working", isDirectory: true)
    }

    static let pdfPrefix = "Every Heir worksheet "

    /// Each export has its own folder, so a late callback cannot remove another export's PDF.
    func writePDF(_ sheet: Worksheet) throws -> URL {
        let folder = try Self.newWorkingDirectory(in: pdfRoot)
        let url = folder.appendingPathComponent("\(Self.pdfPrefix)\(sheet.asOf).pdf")
        do {
            try sheet.pdf().write(to: url, options: .atomic)
            return url
        } catch {
            _ = removePDF(url)
            throw error
        }
    }

    func removePDF(_ url: URL) -> Bool {
        clearAtLaunch(url.deletingLastPathComponent())
    }

    private func isMissing(_ error: Error) -> Bool {
        let code = (error as? CocoaError)?.code
        return code == .fileNoSuchFile || code == .fileReadNoSuchFile
    }

    /// A path is clear only when the file system says it is gone.
    private func clearAtLaunch(_ url: URL) -> Bool {
        for _ in 0..<2 {
            try? removeItem(url)
            do {
                _ = try FileManager.default.attributesOfItem(atPath: url.path)
            } catch {
                if isMissing(error) { return true }
            }
        }
        return false
    }

    /// Clear the worksheet folder and any PDFs that older builds left in the temporary directory.
    private func clearPDFs() -> Bool {
        var cleared = clearAtLaunch(pdfRoot)
        let left: [URL]
        do {
            left = try FileManager.default.contentsOfDirectory(at: legacyPDFRoot, includingPropertiesForKeys: nil)
        } catch {
            return isMissing(error) && cleared
        }
        for file in left where file.lastPathComponent.hasPrefix(Self.pdfPrefix) && file.pathExtension == "pdf" {
            if !clearAtLaunch(file) { cleared = false }
        }
        return cleared
    }

    /// Clear the state worksheet stores that builds before the review fixes of 1.5 (15) left in
    /// the temporary directory, each named state-<state>-<UUID>. Nothing else there is touched.
    private func clearLegacyStateStores() -> Bool {
        let left: [URL]
        do {
            left = try FileManager.default.contentsOfDirectory(at: legacyPDFRoot, includingPropertiesForKeys: nil)
        } catch {
            return isMissing(error)
        }
        var cleared = true
        let name = #"^state-[A-Z]{2}-[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$"#
        for folder in left where folder.lastPathComponent.range(of: name, options: .regularExpression) != nil {
            if !clearAtLaunch(folder) { cleared = false }
        }
        return cleared
    }

    var verified: Bool { stage == .ready(.verified) }
    var isOwn: Bool { ownLinks != nil }
    /// The shown court family's title, "Reed v. Norman (Ga. 1924)". Nil for an entered family.
    var familyTitle: String? { courtID.flatMap { id in Self.courtFamilies.first { $0.id == id }?.title } }
    /// Edits are for the court family the app opens on: Undo rebuilds from its shipped store. An
    /// entered family is started again instead, as on the web.
    var canEdit: Bool { verified && !busy && !isOwn && courtID == CourtFamilies.reed }
    var canUndo: Bool { canEdit && !committed.isEmpty }

    /// The engine cell's text.
    var engineLine: String {
        switch stage {
        case .opening: "RELATE / CHECKING THIS COPY"
        case .ready(.verified) where isOwn: "RELATE \(version) / RULES VERIFIED ON THIS PHONE"
        case .ready(.verified): "RELATE \(version) / VERIFIED ON THIS PHONE"
        case .ready(.notVerified): "RELATE \(version) / THIS COPY DID NOT VERIFY"
        case .failed: "RELATE / THE STORE DID NOT OPEN"
        }
    }

    var moment: Moment? {
        guard let moments = snapshot?.moments, moments.indices.contains(selected) else { return nil }
        return moments[selected]
    }

    /// Opens the court family at launch. It holds the session busy like every other action, so
    /// nothing else (a family worked out on the form) can be shown and then replaced by it.
    func open() async {
        guard stage == .opening, !busy else { return }
        busy = true
        generation += 1
        defer { busy = false }
        let factsCleared = clearAtLaunch(workRoot)
        let fallbackFactsCleared = clearAtLaunch(fallbackWorkRoot)
        let legacyStatesCleared = clearLegacyStateStores()
        let pdfsCleared = clearPDFs()
        cleanupNotice = switch (factsCleared && fallbackFactsCleared && legacyStatesCleared, pdfsCleared) {
        case (true, true): nil
        case (false, true): "Facts entered last time could not be cleared from this phone."
        case (true, false): "A worksheet PDF saved last time could not be cleared from this phone."
        case (false, false): "Facts entered last time and a worksheet PDF could not be cleared from this phone."
        }
        do {
            let opened = try await Self.open(replaying: [], workRoot: workRoot, fallbackWorkRoot: fallbackWorkRoot)
            #if DEBUG
                await afterOpenReplayForTests?()
            #endif
            workRoot = opened.directory.deletingLastPathComponent()
            adopt(opened)
        } catch {
            stage = .failed(String(describing: error))
        }
    }

    /// Adds one child to the family in one transaction. On a refusal nothing is written and the
    /// last good result stays.
    func add(_ relative: Relative) async {
        guard canEdit, let database, let snapshot, let last = snapshot.moments.last else { return }
        let changes: [Edit.Change]
        switch Self.changes(for: relative, id: "added-\(added + 1)") {
        case .refused(let reasons):
            let reason = reasons[0]
            let card = reason.message.isEmpty
                ? StopCard(catalogued: reason.code, refusals: refusals)
                : StopCard(code: reason.code, detail: reason.message, refusals: refusals)
            report = .refused(card)
            return
        case .ok(let built):
            changes = built
        }
        busy = true
        generation += 1
        defer { busy = false }
        do {
            let tract = snapshot.tract
            let asOf = last.asOf.description
            let before = try await database.read { tx in try StoreHoldings.owners(of: tract, asOf: asOf, in: tx) }
            let outcome = try await StoreEdit.edit(changes, on: database)
            guard outcome.result.committed else {
                let code = outcome.result.codes.first ?? "bad_value"
                report = .refused(StopCard(code: code, detail: outcome.result.message, refusals: refusals))
                return
            }
            added += 1
            committed.append(changes)
            #if DEBUG
                if failNextRefreshForTests {
                    failNextRefreshForTests = false
                    throw Failure.noTract
                }
            #endif
            let next = try await Self.read(database, plans: outcome.settled)
            let newAsOf = (next.moments.last?.asOf ?? last.asOf).description
            let after = try await database.read { tx in try StoreHoldings.owners(of: tract, asOf: newAsOf, in: tx) }
            self.snapshot = next
            selected = max(0, next.moments.count - 1)
            report = .added(EditReport.Change(name: relative.name, before: before, after: after))
        } catch {
            // The store may hold a committed edit the snapshot does not show, so nothing is
            // shown from either: no owners, no worksheet, no change list.
            self.snapshot = nil
            report = nil
            stage = .failed(String(describing: error))
        }
    }

    /// Takes back the last committed edit: a fresh working copy, checked again, with every
    /// committed edit but the last replayed on it.
    func undo() async {
        guard canUndo else { return }
        busy = true
        generation += 1
        defer { busy = false }
        let keep = Array(committed.dropLast())
        do {
            #if DEBUG
                if failNextUndoForTests {
                    failNextUndoForTests = false
                    throw Failure.noTract
                }
            #endif
            adopt(try await Self.open(replaying: keep, workRoot: workRoot))
            committed = keep
            report = nil
        } catch {
            self.snapshot = nil
            report = nil
            stage = .failed(String(describing: error))
        }
    }

    func dismissReport() { report = nil }

    /// What "Work out shares" did.
    enum OwnResult: Equatable {
        /// The entered family is now the family shown.
        case shown
        /// Shares stopped: nothing was entered, and the family shown stays.
        case refused(StopCard)
        /// A field is wrong, or the family could not be worked out; the entered facts stay.
        case message(String)
    }

    /// Enter the facts on a fresh rules-only store. Show the shares if at least one death settles.
    /// Return nil if the form is incomplete or a call is running.
    func startOwn(_ entry: OwnFamilyEntry, eras: [OwnFamilyEntry.ElectionEra]) async -> OwnResult? {
        guard !busy else { return nil }
        let calls: OwnFamilyEntry.Calls
        switch entry.check(electionEras: eras) {
        case .incomplete: return nil
        case .message(let text): return .message(text)
        case .refused(let code):
            return .refused(StopCard(code: code, detail: refusals?.entry(code)?.reason ?? code, refusals: refusals))
        case .ready(let ready): calls = ready
        }
        busy = true
        generation += 1
        let candidate = workRoot.appendingPathComponent(UUID().uuidString, isDirectory: true)
        var adopted = false
        defer {
            if !adopted { discardWorkingStore(candidate) }
            busy = false
        }
        do {
            switch try await Self.openOwn(calls, directory: candidate) {
            case .refused(let reasons):
                let first = reasons[0]
                return .refused(StopCard(code: first.code, detail: first.message, refusals: refusals, typedIn: true))
            case .ok(let opened):
                adopt(opened)
                adopted = true
                ownLinks = calls.links
                courtID = nil
                committed = []
                report = nil
                return .shown
            }
        } catch {
            return .message(OwnFamilyEntry.failedMessage)
        }
    }

    /// Reads the election eras once, for the own-family form.
    func readElectionEras() async {
        guard electionEras == nil else { return }
        electionErasFailed = false
        do {
            electionEras = try await Self.electionEras()
        } catch {
            electionErasFailed = true
        }
    }

    /// The rule eras that need the widow's election, from the shipped rules-only store, checked
    /// by hash and opened read-only.
    nonisolated static func electionEras() async throws -> [OwnFamilyEntry.ElectionEra] {
        let database = try Database(readOnlyPath: try BundledStore.verifiedURL(.rulesOnly).path)
        return try await database.read { tx in
            try tx.run(BundledCypher.statement(named: "election_eras")).decode(ElectionEraRow.self)
                .map { OwnFamilyEntry.ElectionEra(start: $0.start, end: $0.end) }
        }
    }

    /// Shows the court family again, checked from the shipped store as at launch.
    func backToCourt() async {
        guard !busy else { return }
        busy = true
        generation += 1
        defer { busy = false }
        do {
            adopt(try await Self.open(replaying: [], workRoot: workRoot))
            ownLinks = nil
            courtID = CourtFamilies.reed
            shownAssumptions = Self.courtAssumptions
            committed = []
            report = nil
        } catch {
            snapshot = nil
            report = nil
            stage = .failed(String(describing: error))
        }
    }

    /// Shows one of the nine court families. Reed opens from the shipped court store as at launch;
    /// any other from its pinned export, entered into a fresh copy of the rules-only store.
    func openCourt(_ id: String) async {
        if id == CourtFamilies.reed { return await backToCourt() }
        guard !busy else { return }
        guard let family = CourtFamilies.load(id) else {
            snapshot = nil
            report = nil
            stage = .failed("the bundled export for \(id) is not the pinned one")
            return
        }
        busy = true
        generation += 1
        let candidate = workRoot.appendingPathComponent(UUID().uuidString, isDirectory: true)
        var adopted = false
        defer {
            if !adopted { discardWorkingStore(candidate) }
            busy = false
        }
        do {
            adopt(try await Self.openCourtFamily(family, directory: candidate))
            adopted = true
            ownLinks = nil
            courtID = id
            shownAssumptions = family.assumptions
            committed = []
            report = nil
        } catch {
            snapshot = nil
            report = nil
            stage = .failed(String(describing: error))
        }
    }

    /// The worksheet for the selected date. Its owners come from the store and its lines of
    /// descent from the snapshot's plans, so both must be one state: it refuses to start while an
    /// edit or Undo is settling, and throws if one started during the read.
    func worksheet(asOf requestedDate: CivilDate? = nil, made: Date = Date(), afterRead: (() async -> Void)? = nil)
        async throws -> Worksheet?
    {
        guard !busy else { throw Failure.settling }
        guard case .ready = stage, let database, let snapshot, let asOf = requestedDate ?? moment?.asOf else { return nil }
        let started = generation
        let tract = snapshot.tract
        let own = isOwn
        let (owners, ranges, noSpouse): ([OwnerRow], [String], [String: String]) = try await database.read { tx in
            let noSpouse = own ? try Self.noSpouseLines(tx, snapshot: snapshot) : [:]
            let ranges = try Self.unclearRanges(tx, tract: tract, asOf: asOf, people: snapshot.people)
            guard ranges.isEmpty else { return ([], ranges, noSpouse) }
            return (try StoreHoldings.owners(of: tract, asOf: asOf.description, in: tx), ranges, noSpouse)
        }
        #if DEBUG
            // Tests run an edit here, while the read's results wait, to prove the check below.
            await afterRead?()
        #endif
        guard !busy, generation == started else { throw Failure.settling }
        let courtAssumptions = !isOwn && committed.isEmpty ? shownAssumptions : [:]
        return try Worksheet.build(
            snapshot: snapshot, owners: owners, unclearRanges: ranges, asOf: asOf, made: made,
            version: version, storeHash: storeHash, own: isOwn, courtAssumptions: courtAssumptions, refusals: refusals,
            noSpouse: noSpouse)
    }

    /// The page's line for each settled death of an entered family's heir who is in no marriage
    /// (web/src/ui/marriages.ts, `noSpouseLines`): the engine settles that death as if no spouse
    /// survived, so the worksheet says so. A first holder's death never gets it.
    nonisolated private static func noSpouseLines(_ tx: Relate.Transaction, snapshot: Snapshot) throws
        -> [String: String]
    {
        let holders = Set(snapshot.holders.map(\.person))
        var lines: [String: String] = [:]
        for plan in snapshot.plans where !holders.contains(plan.decedent) {
            let spouses = try tx.run(BundledCypher.statement(named: "spouses", ["x": .string(plan.decedent)]))
                .decode(SpouseRow.self)
            if spouses.isEmpty {
                lines[plan.decedent] =
                    "No surviving spouse was entered for \(snapshot.name(plan.decedent)). This assumes none survived."
            }
        }
        return lines
    }

    private func adopt(_ opened: Opened) {
        let old = directory
        database = opened.database
        directory = opened.directory
        snapshot = opened.snapshot
        version = opened.version
        storeHash = opened.storeHash
        selected = Self.openingIndex(opened.snapshot)
        stage = .ready(opened.verdict)
        if let old, old != opened.directory { discardWorkingStore(old) }
    }

    /// The death a family opens on, as the page opens it (Opening.index): the settled death with
    /// the latest last day, so an overlapping range never opens on a date it leaves unclear.
    nonisolated static func openingIndex(_ snapshot: Snapshot) -> Int {
        let deaths = snapshot.moments.map { Opening.Death(person: $0.id, diedTo: $0.asOf, settled: $0.settled) }
        return Opening.index(deaths, holders: Set(snapshot.holders.map(\.person))) ?? 0
    }

    private func discardWorkingStore(_ directory: URL) {
        if !clearAtLaunch(directory) {
            cleanupNotice = "Facts entered last time could not be cleared from this phone."
        }
    }

    // MARK: - The work off the main actor

    struct Opened: Sendable {
        let database: Database
        let directory: URL
        let version: String
        let storeHash: String
        let verdict: Verdict
        let snapshot: Snapshot
    }

    private nonisolated static func newWorkingDirectory(in workRoot: URL) throws -> URL {
        let directory = workRoot.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return directory
    }

    /// The first-launch check, then the given edits replayed in order.
    nonisolated static func open(
        replaying edits: [[Edit.Change]], workRoot: URL, fallbackWorkRoot: URL? = nil
    ) async throws -> Opened {
        let url = try BundledStore.verifiedURL()
        let storeHash = StoreCheck.sha256Hex([UInt8](try Data(contentsOf: url)))

        let reference = try Database(readOnlyPath: url.path)
        let version = try await EngineVersion.read(from: reference)
        let layout = try await reference.read { tx in try Self.shape(tx) }
        let expected = try await reference.read { tx in try Self.owners(tx, tract: layout.tract, on: layout.moments) }

        let directory: URL
        do {
            directory = try newWorkingDirectory(in: workRoot)
        } catch {
            guard let fallbackWorkRoot else { throw error }
            directory = try newWorkingDirectory(in: fallbackWorkRoot)
        }
        let copy = directory.appendingPathComponent("every-heir.rl")
        try FileManager.default.copyItem(at: url, to: copy)
        let database = try Database(path: copy.path)

        try await database.write { tx in _ = try tx.run(BundledCypher.statement(named: "clear_derived")) }
        var plans: [Plan] = []
        var refused: String?
        for death in try await StoreSettle.replay(layout.moments.map(\.id), on: database) {
            switch death.outcome {
            case .ok(let plan): plans.append(plan)
            case .refused(let reasons): refused = refused ?? "\(death.person): \(reasons.first?.code ?? "refused")"
            }
        }
        let got = try await database.read { tx in try Self.owners(tx, tract: layout.tract, on: layout.moments) }
        let verdict = Self.verdict(expected: expected, got: got, refused: refused)

        for changes in edits {
            let outcome = try await StoreEdit.edit(changes, on: database)
            guard outcome.result.committed else { throw Failure.replayRefused(outcome.result.codes) }
            plans = outcome.settled
        }
        let snapshot = try await Self.read(database, plans: plans)
        return Opened(
            database: database, directory: directory, version: version, storeHash: storeHash, verdict: verdict,
            snapshot: snapshot)
    }

    /// A court family other than Reed: its facts entered into a fresh copy of the shipped
    /// rules-only store, its deaths replayed in its export's order, and the result checked against
    /// the export. Verified only when every death settles or stops as the export says, with the
    /// same codes, and the owners read back at each settled death's date are the export's.
    nonisolated static func openCourtFamily(_ family: CourtFamilies.File, directory: URL) async throws -> Opened {
        let url = try BundledStore.verifiedURL(.rulesOnly)
        let storeHash = StoreCheck.sha256Hex([UInt8](try Data(contentsOf: url)))
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let copy = directory.appendingPathComponent("court-family.rl")
        try FileManager.default.copyItem(at: url, to: copy)
        let database = try Database(path: copy.path)
        let version = try await EngineVersion.read(from: database)
        let facts = family.facts
        try await database.write { tx in try CourtFamilies.enter(facts, tx) }

        var plans: [Plan] = []
        var stopped: StoreSettle.StoppedDeath?
        var outcomes: [CourtOutcome] = []
        for death in try await StoreSettle.replay(family.deaths.map(\.person), on: database) {
            switch death.outcome {
            case .ok(let plan):
                plans.append(plan)
                outcomes.append(CourtOutcome(person: death.person, settled: true, codes: []))
            case .refused(let reasons):
                stopped = stopped ?? StoreSettle.StoppedDeath(person: death.person, reasons: reasons)
                outcomes.append(CourtOutcome(person: death.person, settled: false, codes: reasons.map(\.code)))
            }
        }
        let replayed = outcomes
        let owners = try await database.read { tx in try Self.exportOwners(tx, family: family, outcomes: replayed) }
        let snapshot = try await Self.read(database, plans: plans, stopped: stopped)
        return Opened(
            database: database, directory: directory, version: version, storeHash: storeHash,
            verdict: courtVerdict(family, outcomes: outcomes, owners: owners), snapshot: snapshot)
    }

    struct CourtOutcome: Equatable, Sendable {
        let person: String
        let settled: Bool
        let codes: [String]
    }

    /// Each tract's owners at the end of each settled death's date range, in replay order, until
    /// the first death that did not settle: what the export records as `expected`.
    nonisolated private static func exportOwners(
        _ tx: Relate.Transaction, family: CourtFamilies.File, outcomes: [CourtOutcome]
    ) throws -> [String: [CourtFamilies.Row]] {
        let diedTo = Dictionary(family.facts.people.map { ($0.id, $0.died_to) }) { first, _ in first }
        var out: [String: [CourtFamilies.Row]] = [:]
        for outcome in outcomes {
            guard outcome.settled else { break }
            guard let asOf = diedTo[outcome.person] ?? nil else { throw Failure.noDeathDate(outcome.person) }
            out[asOf] = try family.facts.tracts.flatMap { tract in
                try StoreHoldings.owners(of: tract.id, asOf: asOf, in: tx).map {
                    CourtFamilies.Row(
                        tract: tract.id, owner: $0.owner, num: try Rational.wireText($0.num),
                        den: try Rational.wireText($0.den), paths: $0.paths, died_unsettled: $0.died_unsettled)
                }
            }
        }
        return out
    }

    nonisolated static func courtVerdict(
        _ family: CourtFamilies.File, outcomes: [CourtOutcome], owners: [String: [CourtFamilies.Row]]
    ) -> Verdict {
        let want = family.deaths.map { CourtOutcome(person: $0.person, settled: $0.settled, codes: $0.codes) }
        if outcomes != want { return .notVerified("a death did not settle as the court record's export says") }
        if owners != family.expected { return .notVerified("the owners read back differ from the export's") }
        return .verified
    }

    /// The entered family or the reason the form could not show it.
    enum OwnRun: Sendable {
        case ok(Opened)
        case refused([Reason])
    }

    private nonisolated static func openOwn(_ calls: OwnFamilyEntry.Calls, directory: URL) async throws -> OwnRun {
        let url = try BundledStore.verifiedURL(.rulesOnly)
        let storeHash = StoreCheck.sha256Hex([UInt8](try Data(contentsOf: url)))
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        do {
            let copy = directory.appendingPathComponent("own-family.rl")
            try FileManager.default.copyItem(at: url, to: copy)
            let database = try Database(path: copy.path)
            let version = try await EngineVersion.read(from: database)
            for call in calls.entries {
                if let reason = try await StoreEntry.enter(call, on: database) {
                    return .refused([reason])
                }
            }
            if let code = calls.stop {
                return .refused([Reason(code, "an heir's evidence date is not a real day")])
            }
            let (plans, stopped) = try await StoreSettle.settleAll(of: OwnFamilyEntry.tractID, on: database)
            if plans.isEmpty, let stopped {
                return .refused(stopped.reasons)
            }
            let snapshot = try await Self.read(database, plans: plans, stopped: stopped)
            // The date the family opens on, as `adopt` selects it.
            let opening = Self.openingIndex(snapshot)
            guard snapshot.moments.indices.contains(opening) else {
                throw Failure.noDeathDate(OwnFamilyEntry.holderID)
            }
            let moment = snapshot.moments[opening]
            // Check the owners only when the date can be answered.
            if moment.unclearRanges.isEmpty {
                _ = try await database.read { tx in
                    try StoreHoldings.owners(of: snapshot.tract, asOf: moment.asOf.description, in: tx)
                }
            }
            return .ok(
                Opened(
                    database: database, directory: directory, version: version, storeHash: storeHash,
                    verdict: .verified, snapshot: snapshot))
        } catch StoreHoldings.Failure.outOfRange(let tract, let asOf) {
            return .refused([Reason(Settle.outOfRange, "a share of \(tract) on \(asOf) does not fit in 64 bits")])
        }
    }

    /// The first-launch comparison. Verified only when every death settled again and the owners
    /// read back equal the shipped store's at every date, and there was at least one date to
    /// compare: an empty comparison proves nothing.
    nonisolated static func verdict(expected: [String: [OwnerRow]], got: [String: [OwnerRow]], refused: String?)
        -> Verdict
    {
        if let refused { return .notVerified("a death did not settle again (\(refused))") }
        if expected.isEmpty { return .notVerified("the store holds no settled death to check") }
        if got != expected { return .notVerified("the owners read back differ from the shipped store's") }
        return .verified
    }

    /// The owners at every settled death's date, keyed by the date.
    nonisolated static func owners(_ tx: Relate.Transaction, tract: String, on moments: [Moment]) throws
        -> [String: [OwnerRow]]
    {
        var out: [String: [OwnerRow]] = [:]
        for m in moments {
            out[m.asOf.description] = try StoreHoldings.owners(of: tract, asOf: m.asOf.description, in: tx)
        }
        return out
    }

    struct Shape: Sendable {
        let tract: String
        let tractName: String
        let moments: [Moment]
    }

    /// The tract and its timeline in date order.
    nonisolated static func shape(_ tx: Relate.Transaction, stopped: StoreSettle.StoppedDeath? = nil) throws -> Shape {
        var tracts: [(id: String, name: String)] = []
        for record in try tx.run(BundledCypher.statement(named: "store_nodes")).records {
            guard let labels = record["labels"]?.listValue, labels.contains(.string("Tract")),
                let props = record["props"]?.mapValue, let id = props["id"]?.stringValue
            else { continue }
            tracts.append((id, props["name"]?.stringValue ?? id))
        }
        guard let tract = tracts.sorted(by: { $0.id < $1.id }).first else { throw Failure.noTract }

        var moments: [Moment] = []
        let deaths = try tx.run(BundledCypher.statement(named: "deaths")).decode(DeathListRow.self)
        for death in deaths where death.settled || death.id == stopped?.person {
            guard
                let row = try tx.run(BundledCypher.statement(named: "death_context", ["x": .string(death.id)]))
                    .decode(DeathContextRow.self).first,
                let asOf = row.died_to?.civil
            else { throw Failure.noDeathDate(death.id) }
            let codes = death.settled ? nil : stopped?.reasons.map(\.code)
            let eras = death.settled ? row.eras.map { EraInfo(id: $0.id, title: $0.title, quotes: $0.quotes) } : []
            moments.append(
                Moment(
                    id: row.id, name: row.name, diedFrom: row.died_from?.civil, asOf: asOf,
                    eras: eras, refusalCodes: codes))
        }
        return Shape(tract: tract.id, tractName: tract.name, moments: moments)
    }

    /// Everything the screens read, from the working copy as it now stands.
    nonisolated static func read(
        _ database: Database, plans: [Plan], stopped: StoreSettle.StoppedDeath? = nil
    ) async throws -> Snapshot {
        try await database.read { tx in
            let layout = try Self.shape(tx, stopped: stopped)
            let holders = try tx.run(BundledCypher.statement(named: "tract_holders", ["tract": .string(layout.tract)]))
                .decode(TractHolderRow.self)
            guard let family = try tx.run(BundledCypher.statement(named: "family")).decode(FamilyRow.self).first else {
                throw StoreSettle.Failure.noRow("family")
            }
            let pairs = Set(plans.flatMap { plan in plan.shares.map { [plan.eraID, $0.quote] } })
            let cited: [CypherValue] = pairs.sorted { $0.lexicographicallyPrecedes($1) }.map { pair in
                .map(["era": .string(pair[0]), "quote": .string(pair[1])])
            }
            let quotes = try tx.run(BundledCypher.statement(named: "quotes_cited", ["cited": .list(cited)]))
                .decode(CitedQuoteRow.self)
            let moments = try layout.moments.map { moment in
                var checked = moment
                checked.unclearRanges = try Self.unclearRanges(tx, tract: layout.tract, asOf: moment.asOf, people: family.people)
                return checked
            }
            return Snapshot(
                tract: layout.tract, tractName: layout.tractName, holders: holders, moments: moments,
                people: family.people, children: family.children, plans: plans, quotes: quotes)
        }
    }

    nonisolated private static func unclearRanges(
        _ tx: Relate.Transaction, tract: String, asOf: CivilDate, people: [FamilyRow.PersonRow]
    ) throws -> [String] {
        let rows = try tx.run(
            BundledCypher.statement(named: "holdings_unclear", ["tract": .string(tract), "as_of": .string(asOf.description)])
        ).decode(UnclearRow.self)
        return try rows.map { row in
            guard let range = people.first(where: { $0.id == row.id })?.deathRange else {
                throw Failure.noDeathDate(row.id)
            }
            return "\(row.name) died \(Worksheet.deathDateText(range))."
        }
    }

    /// Check the inheritance answer and dates before building the person and child link.
    nonisolated static func changes(for relative: Relative, id: String) -> Outcome<[Edit.Change]> {
        guard relative.eligibility == .yes else {
            let code = relative.eligibility == .no ? OwnFamilyEntry.childNotEligible : OwnFamilyEntry.inheritanceUnconfirmed
            return .refused([Reason(code, "")])
        }
        let name = relative.name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty else {
            return .refused([Reason("bad_value", "the new relative needs a name or a role")])
        }
        var born: Edit.DateRange?
        let year = relative.bornYear.trimmingCharacters(in: .whitespaces)
        if !year.isEmpty {
            guard year.count == 4, let y = Int(year), let from = CivilDate(year: y, month: 1, day: 1),
                let to = CivilDate(year: y, month: 12, day: 31)
            else { return .refused([Reason("bad_value", "born must be a year, such as 1905")]) }
            born = Edit.DateRange(from: from, to: to)
        }
        var aliveOn: CivilDate?
        let alive = relative.aliveOn.trimmingCharacters(in: .whitespaces)
        if !alive.isEmpty {
            guard let day = CivilDate(iso: alive) else {
                return .refused([Reason("bad_value", "alive on must be a date, such as 1923-01-27")])
            }
            aliveOn = day
        }
        return .ok([
            .addPerson(Edit.Person(id: id, name: name, born: born, aliveOn: aliveOn)),
            .addChild(child: id, parent: relative.parent),
        ])
    }
}
