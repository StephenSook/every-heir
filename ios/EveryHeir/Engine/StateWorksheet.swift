import EveryHeirCore
import Foundation
import Relate
import os

/// A family's land in each state the worksheet covers, worked out the way the page's
/// `readStateWorksheet` (web/src/engine/state-worksheet.ts) works it out. Each state's tracts get
/// their own Relate store: Georgia land a copy of the shipped rules-only store, which the Georgia
/// settle reads, and land in another state a new store with the same ontology and that state's
/// rule eras from the bundled `state-checks.json`, the file the page's worker reads. Every person,
/// child link and marriage is entered into each store, but only that state's holdings. Each death
/// then settles in its own write transaction, in the record's order: Georgia land with
/// ``StoreSettle``, other land with the core's ``StateSettle`` on the bundled state statements. A
/// refused death rolls its transaction back, so it writes nothing, where the page instead rebuilds
/// a trial copy (WASM has no transactions).
enum StateWorksheet {
    /// The worksheet's states, in the page's order (state-names.ts `stateNames`).
    static let states: [(code: String, name: String)] = [
        ("GA", "Georgia"), ("FL", "Florida"), ("NY", "New York"), ("NC", "North Carolina"),
        ("SC", "South Carolina"), ("TX", "Texas"), ("VA", "Virginia"), ("AL", "Alabama"),
    ]

    static func name(of state: String) -> String { states.first { $0.code == state }?.name ?? state }

    /// The states the worksheet offers: Georgia, then each state whose rules pass the release gate
    /// (state-names.ts `worksheetStates`).
    static func offered(_ rules: StateRules) -> [String] {
        let released = Set(rules.released)
        return states.map(\.code).filter { $0 == "GA" || released.contains($0) }
    }

    enum Failure: Error, Equatable {
        /// The bundle lacks a file the worksheet reads.
        case missing(String)
        /// A one-row read returned no row.
        case noRow(String)
        /// A share or method line names a rule era and quote the store does not hold (the page's
        /// "Missing rule or quote", paths.ts). Never shown as an original holding.
        case missingQuote(String)
    }

    /// The temporary stores live under the app's work folder, which launch clears whole, so a
    /// store left by a forced quit is gone at the next launch.
    static var workRoot: URL { FamilySession.defaultWorkRoot.appendingPathComponent("states", isDirectory: true) }

    private static let log = Logger(subsystem: "com.stephensookra.everyheir", category: "state-worksheet")

    /// Removes a temporary store's folder and logs a failure, which launch cleanup retries.
    static func remove(_ directory: URL) {
        do {
            try FileManager.default.removeItem(at: directory)
        } catch {
            log.error("A state worksheet store could not be removed: \(String(describing: error), privacy: .public)")
        }
    }

    /// The statute lines of these steps, each once, in order. A step whose rule era and quote the
    /// store does not hold stops the read, as the page's path reader does.
    static func statuteLines(
        _ refs: [(era: String, quote: String)], lookup: (String, String) throws -> Statute?
    ) throws -> [Statute] {
        var lines: [Statute] = []
        for ref in refs {
            guard let found = try lookup(ref.era, ref.quote) else { throw Failure.missingQuote("\(ref.era)/\(ref.quote)") }
            if !lines.contains(found) { lines.append(found) }
        }
        return lines
    }

    // MARK: - The family

    /// The facts the worksheet takes, as the page's `StateFamily` names them.
    struct Family: Equatable, Sendable {
        struct Person: Equatable, Sendable {
            var id: String
            var name: String
            var born: Edit.DateRange?
            var died: Edit.DateRange?
            var aliveOn: CivilDate?
            var sex: String?
            var spouseElection: String?
            var descendantsComplete: Bool?
            var specialRightsResolved: Bool?
            /// Read only on Alabama land, as the page sets them only there.
            var alabamaParentsComplete: Bool?
            var alabamaSurvivalConfirmed: Bool?
        }

        struct Holding: Equatable, Sendable {
            var person: String
            var tract: String
            var tractName: String
            var num: String
            var den: String
            var state: String
            /// Each person's answer to "was this tract their homestead at death", in entry order.
            var homestead: [Homestead] = []
        }

        struct Homestead: Equatable, Sendable {
            var person: String
            var answer: Bool
        }

        var people: [Person]
        var children: [(child: String, parent: String)]
        var marriages: [(a: String, b: String)]
        var simultaneousDeaths: [[String]] = []
        var holdings: [Holding]
        /// The deaths in the record's order. Nil reads them from each store in date order.
        var deaths: [String]?

        static func == (a: Family, b: Family) -> Bool {
            a.people == b.people && a.children.map { [$0.child, $0.parent] } == b.children.map { [$0.child, $0.parent] }
                && a.marriages.map { [$0.a, $0.b] } == b.marriages.map { [$0.a, $0.b] }
                && a.simultaneousDeaths == b.simultaneousDeaths && a.holdings == b.holdings && a.deaths == b.deaths
        }
    }

    // MARK: - The worksheet

    /// The codes that stopped a state's shares, the person they are about, and their sentences.
    struct Stop: Equatable, Sendable {
        let codes: [String]
        var about: String?
        var messages: [String] = []
    }

    /// One statute line a share or a method rests on, as the store holds it.
    struct Statute: Equatable, Hashable, Sendable {
        /// `<era>/<quote id>`.
        let key: String
        let cite: String
        let text: String
        let url: String
    }

    /// One PASSED_TO step on a path to an owner.
    struct Step: Equatable, Sendable {
        let from: String
        let to: String
        let era: String
        let quote: String
    }

    struct Owner: Equatable, Sendable, Identifiable {
        let id: String
        let name: String
        let num: String
        let den: String
        /// Every step on every path to this owner on the date.
        let steps: [Step]
        /// The statute lines those steps rest on, each once, in path order.
        let statutes: [Statute]

        var share: String { "\(num)/\(den)" }
    }

    struct Tract: Equatable, Sendable, Identifiable {
        enum Result: Equatable, Sendable {
            /// The owners on the date, the method lines of the deaths on their paths, and the first
            /// death after the date that could not be worked out.
            case owners([Owner], methods: [Statute], later: Stop?)
            /// No owners: a fact could not be entered (`entry`), or a death on or before the date
            /// was stopped, or the date is unclear.
            case stopped(Stop, entry: Bool)
        }

        let id: String
        let name: String
        let state: String
        let result: Result
    }

    struct Sheet: Equatable, Sendable {
        let asOf: String
        let tracts: [Tract]
        let people: [(id: String, name: String)]
        /// The people whose deaths were worked out, in any state.
        let settled: [String]

        static func == (a: Sheet, b: Sheet) -> Bool {
            a.asOf == b.asOf && a.tracts == b.tracts && a.settled == b.settled
                && a.people.map { [$0.id, $0.name] } == b.people.map { [$0.id, $0.name] }
        }

        func name(_ id: String) -> String { people.first { $0.id == id }?.name ?? id }
    }

    /// A refusal for the whole worksheet, shown by its sentence, as the page shows a state read
    /// it refuses: a bad date, a date before the record, or tracts whose holdings give different
    /// states.
    struct Refused: Error, Equatable {
        enum Kind: Equatable, Sendable {
            case badDate
            case beforeRecord
            case tractStates
        }

        let kind: Kind
        let message: String
    }

    // MARK: - Reading it

    /// The bundled state rules, read once.
    static func rules(in bundle: Bundle = .main) throws -> StateRules {
        guard let url = bundle.url(forResource: "state-checks", withExtension: "json") else {
            throw Failure.missing("state-checks.json")
        }
        return try StateRules(json: Data(contentsOf: url))
    }

    /// Every tract's owners on `asOf`, or why a tract shows none.
    static func read(_ family: Family, asOf: String, in bundle: Bundle = .main) async throws -> Sheet {
        guard let day = OwnFamilyEntry.day(asOf) else {
            throw Refused(kind: .badDate, message: "Enter the date as YYYY-MM-DD.")
        }
        let first = family.people.flatMap { [$0.born?.from, $0.died?.from, $0.aliveOn].compactMap { $0 } }.min()
        if let first, day < first {
            throw Refused(kind: .beforeRecord, message: "Use \(first) or a later date.")
        }
        var order: [String] = []
        var byState: [String: [Family.Holding]] = [:]
        var tractState: [String: String] = [:]
        var tractOrder: [String] = []
        for holding in family.holdings {
            if let known = tractState[holding.tract], known != holding.state {
                throw Refused(kind: .tractStates, message: "All holdings of a tract need the same state.")
            }
            if tractState[holding.tract] == nil { tractOrder.append(holding.tract) }
            tractState[holding.tract] = holding.state
            if byState[holding.state] == nil { order.append(holding.state) }
            byState[holding.state, default: []].append(holding)
        }
        let rules = try rules(in: bundle)
        let names = Dictionary(family.people.map { ($0.id, $0.name) }, uniquingKeysWith: { a, _ in a })
        var settled: [String] = []
        var tracts: [String: Tract] = [:]
        for state in order {
            let holdings = byState[state]!
            do {
                let partition = try await readPartition(family, state: state, holdings: holdings, asOf: asOf, rules: rules)
                settled += partition.settled
                for tract in partition.tracts { tracts[tract.id] = tract }
            } catch let stop as EntryStop {
                // A fact one state's store refuses stops only that state's tracts.
                for (id, name) in tractNames(holdings) {
                    tracts[id] = Tract(
                        id: id, name: name, state: state,
                        result: .stopped(
                            Stop(codes: stop.reasons.map(\.code), about: stop.person.flatMap { names[$0] },
                                messages: stop.reasons.map(\.message)), entry: true))
                }
            }
        }
        return Sheet(
            asOf: asOf, tracts: tractOrder.compactMap { tracts[$0] },
            people: family.people.map { ($0.id, $0.name) }, settled: settled)
    }

    /// Each tract once, with its name from its first holding, in holding order.
    private static func tractNames(_ holdings: [Family.Holding]) -> [(String, String)] {
        var seen: [String] = []
        var out: [(String, String)] = []
        for h in holdings where !seen.contains(h.tract) {
            seen.append(h.tract)
            out.append((h.tract, h.tractName))
        }
        return out
    }

    /// A fact the store refused while the family was entered.
    struct EntryStop: Error {
        let reasons: [Reason]
        let person: String?
    }

    private struct Rollback: Error {
        let reasons: [Reason]
    }

    /// One death of the replay: its shares' heirs and method lines, or its codes.
    struct Replayed: Sendable {
        let person: String
        let settled: Bool
        let codes: [String]
        let messages: [String]
        let heirs: [String]
        let methods: [String]
        let era: String?
    }

    private static func readPartition(
        _ family: Family, state: String, holdings: [Family.Holding], asOf: String, rules: StateRules
    ) async throws -> (tracts: [Tract], settled: [String]) {
        let directory = workRoot.appendingPathComponent("\(state)-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        defer { remove(directory) }
        let eras = rules.eras(state)
        let db = try await open(state, eras: eras, directory: directory)
        try await db.write { tx in try enter(family, state: state, holdings: holdings, tx) }

        let listed: [String]
        if let deaths = family.deaths {
            listed = deaths
        } else {
            listed = try await db.read { tx in try tx.run(cypher("deaths")).decode(DeathListRow.self).map(\.id) }
        }
        var holders = Set(holdings.map(\.person))
        var out: [Replayed] = []
        var waiting: [String] = []
        var blocked = false
        func next(_ id: String) async throws {
            let outcome = try await settle(id, state: state, eras: eras, on: db)
            out.append(outcome)
            if outcome.settled { holders.formUnion(outcome.heirs) } else { blocked = true }
        }
        for id in listed {
            if blocked {
                out.append(
                    Replayed(
                        person: id, settled: false, codes: ["earlier_death_refused"], messages: [], heirs: [], methods: [],
                        era: nil))
                continue
            }
            if !holders.contains(id) {
                waiting.append(id)
                continue
            }
            try await next(id)
            // A death that waited settles once it holds a share, in the record's order.
            while !blocked, let index = waiting.firstIndex(where: { holders.contains($0) }) {
                try await next(waiting.remove(at: index))
            }
        }

        let people = Dictionary(family.people.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        let stopped = out.first { outcome in
            guard !outcome.settled else { return false }
            guard let from = people[outcome.person]?.died?.from else { return true }
            return from.description <= asOf
        }
        let refused = out.first { !$0.settled }
        func stop(_ o: Replayed) -> Stop { Stop(codes: o.codes, about: people[o.person]?.name, messages: o.messages) }
        let written = out.filter(\.settled)
        let stoppedStop = stopped.map(stop)
        let laterStop = stopped == nil ? refused.map(stop) : nil
        let tracts = try await db.read { tx in
            try results(
                tx, state: state, holdings: holdings, asOf: asOf, written: written, stopped: stoppedStop, later: laterStop)
        }
        return (tracts, written.map(\.person))
    }

    // MARK: - The store

    /// The store a state's tracts are worked out in.
    private static func open(_ state: String, eras: [StateEra], directory: URL) async throws -> Database {
        let reference = try BundledStore.verifiedURL(.rulesOnly)
        if state == "GA" {
            let copy = directory.appendingPathComponent("georgia.rl")
            try FileManager.default.copyItem(at: reference, to: copy)
            return try Database(path: copy.path)
        }
        // The ontology is a Relate preview. A new store reads its opt-in from the relate.yaml in its
        // folder and keeps it, as the engine's `_open_bundle` makes a store (src/everyheir/engine.py).
        try Data("version: 1\npreview: [ontology]\n".utf8).write(to: directory.appendingPathComponent("relate.yaml"))
        let ontology = try await Database(readOnlyPath: reference.path).read { tx in
            guard let row = try tx.run(cypher("store_ontology")).decode(OntologyRow.self).first else {
                throw Failure.noRow("store_ontology")
            }
            return row.ontology
        }
        let db = try Database(path: directory.appendingPathComponent("\(state).rl").path)
        try await db.write { tx in
            try tx.run(cypher("ontology_set", ["ontology": .string(ontology)]))
            try tx.run(cypher("ontology_apply"))
        }
        try await db.write { tx in
            for era in eras {
                try tx.run(cypher("load_rule", ruleParameters(era)))
                try tx.run(stateCypher("set_rule_state", ["id": .string(era.id), "state": .string(state)]))
            }
        }
        return db
    }

    /// state-rules.ts `stateRuleParameters`: the era with the Georgia spouse fields the shared
    /// `load_rule` statement takes, set to values no state settle reads.
    private static func ruleParameters(_ era: StateEra) -> [String: CypherValue] {
        func text(_ value: String?) -> CypherValue { value.map { .string($0) } ?? .null }
        return [
            "id": .string(era.id), "title": .string(era.title), "start": .string(era.start),
            "end_before": text(era.endBefore), "verified": .bool(era.verified),
            "problems": .list(era.problems.map { .string($0) }), "person_checked": .bool(era.personChecked),
            "person_problems": .list(era.personProblems.map { .string($0) }), "spouse_mode": .string(era.spouseMode),
            "floor_num": .int(0), "floor_den": .int(1), "requires_election": .bool(false),
            "applies_to": .string("either"), "unsettled_line_counts": .list([]), "gap_code": text(era.gapCode),
            "gap_reason": .string(era.gapReason), "descendants": .string(era.descendants),
            "quotes": .list(
                era.quotes.map { q in
                    .map([
                        "id": .string(q.id), "key": .string(q.key), "text": .string(q.text), "url": .string(q.url),
                        "sha256": .string(q.sha256), "file": .string(q.file), "cite": .string(q.cite),
                        "reading_text": .string(q.readingText),
                    ])
                }),
        ]
    }

    /// The family's facts, in the page's order: people (with their state facts on land outside
    /// Georgia), child links, marriages, simultaneous deaths, then this state's holdings and their
    /// homestead answers.
    private static func enter(_ family: Family, state: String, holdings: [Family.Holding], _ tx: Relate.Transaction)
        throws
    {
        func refuse(_ reason: Reason?, person: String? = nil) throws {
            if let reason { throw EntryStop(reasons: [reason], person: person) }
        }
        for p in family.people {
            try refuse(
                StoreEntry.enter(
                    .person(
                        Edit.Person(
                            id: p.id, name: p.name, born: p.born, died: p.died, aliveOn: p.aliveOn, sex: p.sex,
                            spouseElection: p.spouseElection)), in: tx))
            // The Georgia settle reads none of the state facts, so the Georgia store, the shipped
            // rules-only store, is left without them.
            guard state != "GA" else { continue }
            let person: CypherValue = .string(p.id)
            if let complete = p.descendantsComplete {
                try tx.run(stateCypher("set_descendants_complete", ["person": person, "complete": .bool(complete)]))
            }
            if let resolved = p.specialRightsResolved {
                try tx.run(stateCypher("set_special_rights_resolved", ["person": person, "resolved": .bool(resolved)]))
            }
            if state == "AL" && (p.alabamaParentsComplete != nil || p.alabamaSurvivalConfirmed != nil) {
                try tx.run(
                    stateCypher(
                        "set_alabama_person_evidence",
                        [
                            "person": person, "parents_complete": p.alabamaParentsComplete.map { .bool($0) } ?? .null,
                            "survival_confirmed": p.alabamaSurvivalConfirmed.map { .bool($0) } ?? .null,
                        ]))
            }
        }
        for link in family.children {
            try refuse(StoreEntry.enter(.child(child: link.child, parent: link.parent), in: tx))
        }
        for marriage in family.marriages {
            try refuse(StoreEntry.enter(.marriage(a: marriage.a, b: marriage.b), in: tx))
        }
        // engine.py add_simultaneous_death: two people, both entered, both with a death date, and
        // dates that do not already show who died first.
        for pair in family.simultaneousDeaths {
            guard pair.count == 2 else { throw EntryStop(reasons: [Reason("bad_value", "two people")], person: nil) }
            let (a, b) = (pair[0], pair[1])
            if a == b { try refuse(Reason("bad_value", "a death cannot be simultaneous with itself"), person: a) }
            let dates = try tx.run(cypher("death_dates", ["ids": .list([.string(a), .string(b)])]))
                .decode(DeathDatesRow.self)
            if dates.count != 2 { try refuse(Reason("unknown_person", "\(a) or \(b) has not been entered"), person: a) }
            let ranges = dates.compactMap { row in
                row.died_from.flatMap { from in row.died_to.map { (from.civil, $0.civil, row.alive_on?.civil) } }
            }
            if ranges.count != 2 {
                try refuse(Reason("bad_value", "\(a) and \(b) both need a recorded date of death"), person: a)
            }
            if Edit.deathsOrdered(ranges[0], ranges[1]) {
                try refuse(Reason("deaths_ordered", "the dates show which of \(a) and \(b) died first"), person: a)
            }
            try tx.run(cypher("add_simultaneous_death", ["a": .string(a), "b": .string(b)]))
        }
        let people = Set(family.people.map(\.id))
        var answers: [(tract: String, rows: [Family.Homestead])] = []
        for h in holdings {
            try refuse(
                StoreEntry.enter(
                    .holding(Edit.Holding(person: h.person, tract: h.tract, tractName: h.tractName, num: h.num, den: h.den)),
                    in: tx))
            if !answers.contains(where: { $0.tract == h.tract }) { answers.append((h.tract, [])) }
            let index = answers.firstIndex { $0.tract == h.tract }!
            for row in h.homestead {
                if !people.contains(row.person) {
                    try refuse(Reason("unknown_person", "homestead evidence names an unknown person"), person: row.person)
                }
                let known = answers[index].rows.first { $0.person == row.person }
                if state != "FL" || (known != nil && known?.answer != row.answer) {
                    try refuse(Reason("bad_value", "the homestead answers are not valid for this tract"), person: row.person)
                }
                if known == nil { answers[index].rows.append(row) }
            }
        }
        guard state != "GA" else { return }
        for (tract, rows) in answers {
            let yes = rows.filter(\.answer).map { CypherValue.string($0.person) }
            let no = rows.filter { !$0.answer }.map { CypherValue.string($0.person) }
            try tx.run(
                stateCypher(
                    "set_tract_facts",
                    ["tract": .string(tract), "state": .string(state), "yes": .list(yes), "no": .list(no)]))
        }
    }

    // MARK: - One death

    /// Settle one death in its own write transaction: committed when it settles, rolled back when
    /// it is refused.
    private static func settle(_ x: String, state: String, eras: [StateEra], on db: Database) async throws -> Replayed {
        do {
            return try await db.write { (tx: Relate.Transaction) throws -> Replayed in
                if state == "GA" {
                    switch try StoreSettle.settle(x, in: tx) {
                    case .refused(let reasons): throw Rollback(reasons: reasons)
                    case .ok(let plan):
                        return Replayed(
                            person: x, settled: true, codes: [], messages: [], heirs: plan.shares.map(\.heir), methods: [],
                            era: plan.eraID)
                    }
                }
                let death: StateSettle.Death
                switch try StateSettle.settle(state: state, x: x, eras: eras, reads: reads(tx, x)) {
                case .refused(let reasons): throw Rollback(reasons: reasons)
                case .ok(let found): death = found
                }
                try write(death, state: state, tx)
                return Replayed(
                    person: x, settled: true, codes: [], messages: [], heirs: death.shares.map(\.heir),
                    methods: death.methodQuotes, era: death.era)
            }
        } catch let rollback as Rollback {
            return Replayed(
                person: x, settled: false, codes: rollback.reasons.map(\.code), messages: rollback.reasons.map(\.message),
                heirs: [], methods: [], era: nil)
        }
    }

    /// The page's `writeStateDeath` and `writeDeath`: the shares, their sum, the chain bound, the
    /// state on each share, and on Florida land the homesteads the new shares reach.
    private static func write(_ death: StateSettle.Death, state: String, _ tx: Relate.Transaction) throws {
        let x = death.person
        let name = { (try? tx.run(cypher("death_context", ["x": .string(x)])).decode(NameRow.self).first?.name) ?? x }
        // StateSettle refused any share that does not fit 64 bits, so every share has parts.
        let shares: [CypherValue] = death.shares.compactMap { share in
            share.share.int64Parts.map { parts in
                .map([
                    "heir": .string(share.heir), "num": .int(parts.num), "den": .int(parts.den),
                    "quote": .string(share.quote),
                ])
            }
        }
        guard shares.count == death.shares.count else { throw Rollback(reasons: [Settle.outOfRangeReason(name())]) }
        let total: [SumRow]
        do {
            try tx.run(cypher("write_shares", ["x": .string(x), "rule": .string(death.era), "shares": .list(shares)]))
            total = try tx.run(cypher("sum_shares", ["x": .string(x)])).decode(SumRow.self)
        } catch let error as RelateError where StoreSettle.isOutOfRange(error) {
            throw Rollback(reasons: [Settle.outOfRangeReason(name())])
        }
        guard let sum = total.first, try Settle.sumIsOne(num: sum.num, den: sum.den) else {
            throw Rollback(reasons: [Settle.notOne(name())])
        }
        guard let chain = try tx.run(cypher("chain_over_bound")).decode(OverRow.self).first else {
            throw Failure.noRow("chain_over_bound")
        }
        if chain.over { throw Rollback(reasons: [Settle.chainTooDeep(name())]) }
        try tx.run(stateCypher("set_share_state", ["person": .string(x), "state": .string(state)]))
        if state == "FL" {
            let rows = try tx.run(stateCypher("fl_settled_homesteads", ["person": .string(x)]))
                .decode(HomesteadRow.self).map(\.facts)
            if let reason = StateSettle.checkFloridaTransfers(rows) { throw Rollback(reasons: [reason]) }
        }
    }

    /// The state settle's reads, run in this transaction.
    private static func reads(_ tx: Relate.Transaction, _ x: String) -> StateSettle.Reads {
        let who: CypherValue = .string(x)
        func date(_ d: StoreDate?) -> CivilDate? { d?.civil }
        return StateSettle.Reads(
            deathContext: {
                try tx.run(cypher("death_context", ["x": who])).decode(StateContextRow.self).first.map {
                    StateSettle.Context(
                        name: $0.name, diedFrom: date($0.died_from), diedTo: date($0.died_to), settled: $0.settled,
                        election: $0.election, eraCount: $0.eras.count)
                }
            },
            heldTracts: {
                try tx.run(stateCypher("held_tracts", ["person": who])).decode(HeldTractRow.self).map {
                    StateSettle.TractFacts(tract: $0.tract, yes: $0.yes, no: $0.no)
                }
            },
            evidence: {
                guard let row = try tx.run(stateCypher("person_evidence", ["person": who])).decode(EvidenceRow.self).first
                else { throw Failure.noRow("person_evidence") }
                let alabama = try tx.run(stateCypher("alabama_person_evidence", ["person": who]))
                    .decode(AlabamaEvidenceRow.self).first
                return StateSettle.Evidence(
                    complete: row.complete, specialRightsResolved: row.special_rights_resolved,
                    alabamaParentsComplete: alabama?.alabama_parents_complete,
                    alabamaSurvivalConfirmed: alabama?.alabama_survival_confirmed)
            },
            descentOverBound: { id in
                guard let row = try tx.run(cypher("descent_over_bound", ["x": .string(id)])).decode(OverRow.self).first
                else { throw Failure.noRow("descent_over_bound") }
                return row.over
            },
            spouses: { try tx.run(cypher("spouses", ["x": who])).decode(SpouseRow.self).map(\.kin) },
            descendants: { try tx.run(cypher("descendants", ["x": who])).decode(DescendantRow.self).map(\.kin) },
            personDates: { id in
                guard let row = try tx.run(cypher("person_dates", ["id": .string(id)])).decode(PersonDatesRow.self).first
                else { throw Failure.noRow("person_dates") }
                return StateSettle.Dates(bornTo: date(row.born_to), diedFrom: date(row.died_from), aliveOn: date(row.alive_on))
            },
            floridaDescendants: { spouse in
                try tx.run(stateCypher("fl_descendants", ["decedent": who, "spouse": .string(spouse)]))
                    .decode(FloridaDescendantRow.self).map {
                        StateSettle.FloridaDescendant(
                            ofSpouse: $0.of_spouse, ofDecedent: $0.of_decedent, spouseComplete: $0.spouse_complete,
                            bornTo: date($0.born_to), diedTo: date($0.died_to), diedFrom: date($0.died_from),
                            aliveOn: date($0.alive_on))
                    }
            },
            outsideDescendants: { spouse in
                try tx.run(stateCypher("va_nonshared_descendants", ["decedent": who, "spouse": .string(spouse)]))
                    .decode(OutsideDescendantRow.self).map {
                        StateSettle.OutsideDescendant(
                            spouseComplete: $0.spouse_complete, bornTo: date($0.born_to), diedFrom: date($0.died_from),
                            aliveOn: date($0.alive_on))
                    }
            },
            alabamaParents: {
                try tx.run(stateCypher("alabama_parents", ["person": who])).decode(ParentRow.self).map {
                    StateSettle.Parent(
                        name: $0.name, diedTo: date($0.died_to), diedFrom: date($0.died_from), aliveOn: date($0.alive_on))
                }
            })
    }

    // MARK: - The owners on the date

    /// Each tract's owners on the date, or the reason the state shows none: a death on or before
    /// the date that was stopped, owners that overflow 64 bits, or a death date that leaves the
    /// date unclear. As the Python state report reads them, the tracts are read in id order, each
    /// one's owners and then its unclear deaths, and the first problem withholds every tract.
    private static func results(
        _ tx: Relate.Transaction, state: String, holdings: [Family.Holding], asOf: String, written: [Replayed],
        stopped: Stop?, later: Stop?
    ) throws -> [Tract] {
        let tracts = tractNames(holdings)
        func all(_ stop: Stop) -> [Tract] {
            tracts.map { Tract(id: $0.0, name: $0.1, state: state, result: .stopped(stop, entry: false)) }
        }
        if let stopped { return all(stopped) }
        var owners: [String: [OwnerRow]] = [:]
        for (id, _) in tracts.sorted(by: { codePointLess($0.0, $1.0) }) {
            do {
                owners[id] = try StoreHoldings.owners(of: id, asOf: asOf, in: tx)
            } catch is StoreHoldings.Failure {
                return all(Stop(codes: [Settle.outOfRange]))
            }
            let unclear = try tx.run(cypher("holdings_unclear", ["tract": .string(id), "as_of": .string(asOf)]))
                .decode(UnclearRow.self)
            if let first = unclear.first { return all(Stop(codes: ["as_of_unclear"], about: first.name)) }
        }
        var statutes: [String: Statute] = [:]
        func statute(_ era: String, _ quote: String) throws -> Statute? {
            let key = "\(era)/\(quote)"
            if let known = statutes[key] { return known }
            let cited: CypherValue = .list([.map(["era": .string(era), "quote": .string(quote)])])
            guard let row = try tx.run(cypher("quotes_cited", ["cited": cited])).decode(CitedQuoteRow.self).first
            else { return nil }
            let found = Statute(key: key, cite: row.cite, text: row.reading_text, url: row.url)
            statutes[key] = found
            return found
        }
        return try tracts.map { id, name in
            let rows = try tx.run(
                cypher("owner_path_steps", ["tract": .string(id), "as_of": .string(asOf), "owner": .null])
            ).decode(PathStepsRow.self)
            var deaths: Set<String> = []
            var shown: [Owner] = []
            for row in owners[id] ?? [] {
                var steps: [Step] = []
                for path in rows where path.owner == row.owner {
                    for (i, step) in path.steps.enumerated() where i + 1 < path.ids.count {
                        steps.append(Step(from: path.ids[i], to: path.ids[i + 1], era: step.rule, quote: step.quote))
                    }
                }
                deaths.formUnion(steps.map(\.from))
                let lines = try statuteLines(steps.map { ($0.era, $0.quote) }, lookup: statute)
                shown.append(Owner(id: row.owner, name: row.name, num: row.num, den: row.den, steps: steps, statutes: lines))
            }
            // A tract shows the method lines only of deaths on its owners' paths on the date.
            let methodRefs = written.filter { deaths.contains($0.person) }.flatMap { death in
                death.methods.map { (era: death.era ?? "", quote: $0) }
            }
            let methods = try statuteLines(methodRefs, lookup: statute)
            return Tract(id: id, name: name, state: state, result: .owners(shown, methods: methods, later: later))
        }
    }

    private static func codePointLess(_ a: String, _ b: String) -> Bool {
        a.unicodeScalars.map(\.value).lexicographicallyPrecedes(b.unicodeScalars.map(\.value))
    }

    // MARK: - Statements

    private static func cypher(_ name: String, _ parameters: [String: CypherValue] = [:]) throws -> Statement {
        try BundledCypher.statement(named: name, parameters)
    }

    /// One of the state statements, src/everyheir/states/cypher/*.cypher, which the build copies
    /// into the app bundle's top level byte for byte, as the page bundles the same folder.
    static func stateCypher(_ name: String, _ parameters: [String: CypherValue] = [:], in bundle: Bundle = .main)
        throws -> Statement
    {
        guard let url = bundle.url(forResource: name, withExtension: "cypher"),
            let text = String(data: try Data(contentsOf: url), encoding: .utf8)
        else { throw BundledCypher.Failure.missing(name) }
        return Statement(text, parameters)
    }
}

// MARK: - The rows the state reads return

private struct OntologyRow: Decodable { let ontology: String }

private struct NameRow: Decodable { let name: String }

private struct StateContextRow: Decodable {
    struct EraID: Decodable { let id: String }
    let name: String
    let died_from: StoreDate?
    let died_to: StoreDate?
    let election: String?
    let settled: Bool
    let eras: [EraID]
}

private struct HeldTractRow: Decodable {
    let tract: String
    let yes: [String]?
    let no: [String]?
}

private struct HomesteadRow: Decodable {
    let person: String
    let tract: String
    let yes: [String]?
    let no: [String]?

    var facts: StateSettle.TractFacts { StateSettle.TractFacts(tract: tract, yes: yes, no: no, person: person) }
}

private struct EvidenceRow: Decodable {
    let complete: Bool?
    let special_rights_resolved: Bool?
}

private struct AlabamaEvidenceRow: Decodable {
    let alabama_parents_complete: Bool?
    let alabama_survival_confirmed: Bool?
}

private struct FloridaDescendantRow: Decodable {
    let of_decedent: Bool
    let of_spouse: Bool
    let spouse_complete: Bool?
    let born_to: StoreDate?
    let died_to: StoreDate?
    let died_from: StoreDate?
    let alive_on: StoreDate?
}

private struct OutsideDescendantRow: Decodable {
    let spouse_complete: Bool?
    let born_to: StoreDate?
    let alive_on: StoreDate?
    let died_from: StoreDate?
}

private struct ParentRow: Decodable {
    let name: String
    let died_to: StoreDate?
    let died_from: StoreDate?
    let alive_on: StoreDate?
}

private struct DeathDatesRow: Decodable {
    let id: String
    let died_from: StoreDate?
    let died_to: StoreDate?
    let alive_on: StoreDate?
}

private struct PathStepsRow: Decodable {
    struct StepRow: Decodable {
        let rule: String
        let quote: String
    }
    let owner: String
    let ids: [String]
    let steps: [StepRow]
}
