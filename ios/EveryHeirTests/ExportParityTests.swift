import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

/// The phone's settle and holdings against the engine's own exports, on the store the app ships.
///
/// Each family runs on a fresh working copy of `data/every-heir.rl`, opened only after its
/// SHA-256 matches the manifest. The family already in the store has its settled shares cleared
/// with `clear_derived`, the first-launch check; any other family's facts are entered with the
/// bundled `add_*` statements. Then the deaths are settled again in the export's order, each in
/// its own write transaction (`StoreSettle.replay`), and every tract's owners are read at the
/// end of each settled death's date range. Every figure compared comes from the export file.
final class ExportParityTests: XCTestCase {
    // MARK: - Running one family

    struct Run {
        let deaths: [Export.Death]
        let expected: [String: [Export.Row]]
    }

    private func run(_ export: Export) async throws -> Run {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("parity-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let copy = dir.appendingPathComponent("every-heir.rl")
        try FileManager.default.copyItem(at: try BundledStore.verifiedURL(), to: copy)

        let db = try Database(path: copy.path)
        let ids = export.facts.people.map(\.id)
        let present = try await db.read { tx in
            try tx.run(BundledCypher.statement(named: "count_people", ["ids": .list(ids.map { .string($0) })]))
                .scalar(as: Int.self)
        }
        if present == ids.count {
            try await db.write { tx in try tx.run(BundledCypher.statement(named: "clear_derived")) }
        } else {
            XCTAssertEqual(present, 0, "\(export.family_id): some of its people are already in the store")
            let facts = export.facts
            try await db.write { tx in try Self.enter(facts, tx) }
        }

        let deaths = try await StoreSettle.replay(export.deaths.map(\.person), on: db).map(Self.death)
        return Run(deaths: deaths, expected: try await expected(export, deaths, db))
    }

    /// The family's facts, entered as `build_graph` enters them, with the bundled statements.
    private static func enter(_ facts: Export.Facts, _ tx: Relate.Transaction) throws {
        func text(_ value: String?) -> CypherValue { value.map { .string($0) } ?? .null }
        for p in facts.people {
            try tx.run(
                BundledCypher.statement(
                    named: "add_person",
                    [
                        "id": .string(p.id), "name": .string(p.name), "born_from": text(p.born_from),
                        "born_to": text(p.born_to), "died_from": text(p.died_from), "died_to": text(p.died_to),
                        "alive_on": text(p.alive_on), "sex": text(p.sex),
                        "spouse_election": text(p.spouse_election),
                    ]))
        }
        for link in facts.child_of {
            try tx.run(
                BundledCypher.statement(
                    named: "add_child", ["child": .string(link.child), "parent": .string(link.parent)]))
        }
        for pair in facts.married {
            try tx.run(BundledCypher.statement(named: "add_marriage", ["a": .string(pair.a), "b": .string(pair.b)]))
        }
        for pair in facts.died_with {
            try tx.run(
                BundledCypher.statement(named: "add_simultaneous_death", ["a": .string(pair.a), "b": .string(pair.b)]))
        }
        let names = Dictionary(uniqueKeysWithValues: facts.tracts.map { ($0.id, $0.name) })
        for held in facts.held {
            guard let name = names[held.tract], let num = Int64(held.num), let den = Int64(held.den) else {
                throw CocoaError(.coderInvalidValue)
            }
            try tx.run(
                BundledCypher.statement(
                    named: "add_holding",
                    [
                        "person": .string(held.person), "tract": .string(held.tract), "tract_name": .string(name),
                        "num": .int(num), "den": .int(den),
                    ]))
        }
    }

    /// A replayed death as the export writes it.
    private static func death(_ death: StoreSettle.Death) -> Export.Death {
        switch death.outcome {
        case .ok(let plan):
            return Export.Death(
                person: death.person, settled: true, era: plan.eraID, person_checked: plan.personChecked,
                codes: [],
                shares: plan.shares.map {
                    Export.Share(
                        heir: $0.heir, num: $0.share.numText, den: $0.share.denText,
                        quote_id: $0.quote)
                }, assumptions: plan.assumptions)
        case .refused(let reasons):
            return Export.Death(
                person: death.person, settled: false, era: nil, person_checked: false, codes: reasons.map(\.code),
                shares: [], assumptions: nil)
        }
    }

    /// Each tract's owners at the end of each settled death's date range, in replay order, until
    /// the first death that did not settle (the export's `expected`).
    private func expected(_ export: Export, _ deaths: [Export.Death], _ db: Database) async throws
        -> [String: [Export.Row]]
    {
        var diedTo: [String: String] = [:]
        for p in export.facts.people { diedTo[p.id] = p.died_to }
        let tracts = export.facts.tracts.map(\.id)
        var out: [String: [Export.Row]] = [:]
        for death in deaths {
            guard death.settled else { break }
            let asOf = try XCTUnwrap(diedTo[death.person], "\(death.person) settled with no date of death")
            out[asOf] = try await db.read { tx in
                try tracts.flatMap { tract in
                    try StoreHoldings.owners(of: tract, asOf: asOf, in: tx).map {
                        Export.Row(
                            tract: tract, owner: $0.owner, num: try Rational.wireText($0.num),
                            den: try Rational.wireText($0.den), paths: $0.paths,
                            died_unsettled: $0.died_unsettled)
                    }
                }
            }
        }
        return out
    }

    /// Every place the run differs from the export, as readable lines.
    static func differences(_ got: Run, _ want: Export) -> [String] {
        let id = want.family_id
        var out: [String] = []
        if got.deaths.count != want.deaths.count {
            out.append("\(id): \(got.deaths.count) deaths replayed, the export has \(want.deaths.count)")
        }
        for (g, w) in zip(got.deaths, want.deaths) where g != w {
            out.append("\(id): death \(w.person): got \(g), want \(w)")
        }
        for key in Set(got.expected.keys).union(want.expected.keys).sorted() where got.expected[key] != want.expected[key] {
            out.append("\(id): owners as of \(key): got \(got.expected[key] ?? []), want \(want.expected[key] ?? [])")
        }
        return out
    }

    // MARK: - The committed families

    func testEveryCommittedFamilyMatchesItsExport() async throws {
        let exports = try Export.all()
        XCTAssertEqual(exports.count, 9, "data/export holds nine families")
        var settled = 0
        var dated = 0
        for export in exports {
            let got = try await run(export)
            XCTAssertEqual(Self.differences(got, export), [], export.family_id)
            settled += got.deaths.filter(\.settled).count
            dated += got.expected.count
        }
        XCTAssertEqual(settled, exports.flatMap(\.deaths).filter(\.settled).count)
        XCTAssertGreaterThan(settled, 0, "no death settled: the comparison would be empty")
        XCTAssertGreaterThan(dated, 0, "no owners were compared")
    }

    // MARK: - The seeded vectors

    func testEverySeededVectorMatches() async throws {
        let seeded = try Export.seeded()
        XCTAssertEqual(seeded.seed, 20_261_204)
        XCTAssertEqual(seeded.vectors.count, seeded.count)
        XCTAssertEqual(seeded.count, 500)
        var failed: [String] = []
        var settled = 0
        var refusals: [String: Int] = [:]
        for vector in seeded.vectors {
            XCTAssertEqual(vector.set, "test-vector", vector.family_id)
            let got = try await run(vector)
            failed += Self.differences(got, vector)
            settled += got.deaths.filter(\.settled).count
            for death in got.deaths { for code in death.codes { refusals[code, default: 0] += 1 } }
        }
        XCTAssertEqual(failed.count, 0, "\(failed.count) differences; first: \(failed.prefix(5))")
        var want: [String: Int] = [:]
        for death in seeded.vectors.flatMap(\.deaths) { for code in death.codes { want[code, default: 0] += 1 } }
        XCTAssertEqual(settled, seeded.vectors.flatMap(\.deaths).filter(\.settled).count)
        XCTAssertGreaterThan(settled, 0)
        XCTAssertEqual(refusals, want)
        XCTAssertGreaterThan(refusals.count, 1, "the vectors reach more than one refusal code")
    }

    // MARK: - The remote-heirs vectors

    /// The nearest-degree and after-born families: shares, codes, assumption lines and owners.
    func testEveryRemoteHeirsVectorMatches() async throws {
        let remote = try Export.remoteHeirs()
        XCTAssertEqual(remote.vectors.count, remote.count)
        // The file's own count, read above, and never fewer than the 35 families of #108, so an
        // added family cannot leave this test stale and an empty read cannot pass.
        XCTAssertGreaterThanOrEqual(remote.count, 35)
        var failed: [String] = []
        var settled = 0
        var refusals: [String: Int] = [:]
        var quotes: Set<String> = []
        for vector in remote.vectors {
            XCTAssertEqual(vector.set, "test-vector", vector.family_id)
            let got = try await run(vector)
            failed += Self.differences(got, vector)
            settled += got.deaths.filter(\.settled).count
            for death in got.deaths {
                for code in death.codes { refusals[code, default: 0] += 1 }
                quotes.formUnion(death.shares.map(\.quote_id))
            }
        }
        XCTAssertEqual(failed.count, 0, "\(failed.count) differences; first: \(failed.prefix(5))")
        var want: [String: Int] = [:]
        for death in remote.vectors.flatMap(\.deaths) { for code in death.codes { want[code, default: 0] += 1 } }
        XCTAssertEqual(settled, remote.vectors.flatMap(\.deaths).filter(\.settled).count)
        XCTAssertGreaterThan(settled, 0)
        XCTAssertEqual(refusals, want)
        XCTAssertGreaterThan(refusals.count, 1, "the vectors reach more than one refusal code")
        // Every class of the nearest-degree rule settles at least one family.
        for quote in [
            Settle.parentsQuote, Settle.siblingsQuote, Settle.niecesAndNephewsQuote, Settle.grandparentsQuote,
            Settle.unclesAndAuntsQuote, Settle.firstCousinsQuote, Settle.remoteDegreesQuote,
        ] {
            XCTAssertTrue(quotes.contains(quote), "no family settled under \(quote)")
        }
    }

    // MARK: - The comparison can fail

    /// A planted change to each kind of figure is reported, so an empty difference list means
    /// the figures matched, not that nothing was compared.
    func testAChangedFigureIsReported() async throws {
        let export = try Export.load("reed-v-norman")
        let got = try await run(export)
        XCTAssertEqual(Self.differences(got, export), [])

        func with(deaths: [Export.Death]? = nil, expected: [String: [Export.Row]]? = nil) -> Export {
            Export(
                family_id: export.family_id, set: export.set, mode: export.mode, facts: export.facts,
                deaths: deaths ?? export.deaths, expected: expected ?? export.expected)
        }
        let first = try XCTUnwrap(export.deaths.first { $0.settled && !$0.shares.isEmpty })
        let at = try XCTUnwrap(export.deaths.firstIndex { $0.person == first.person })
        var share = first.shares
        share[0] = Export.Share(heir: share[0].heir, num: share[0].num + "0", den: share[0].den, quote_id: share[0].quote_id)
        var deaths = export.deaths
        deaths[at] = Export.Death(
            person: first.person, settled: true, era: first.era, person_checked: first.person_checked,
            codes: first.codes, shares: share, assumptions: first.assumptions)
        XCTAssertEqual(Self.differences(got, with(deaths: deaths)).count, 1, "a changed share")

        deaths = export.deaths
        deaths[at] = Export.Death(
            person: first.person, settled: false, era: nil, person_checked: false, codes: ["no_era"], shares: [],
            assumptions: nil)
        XCTAssertEqual(Self.differences(got, with(deaths: deaths)).count, 1, "a settled death shown as refused")

        deaths = export.deaths
        deaths[at] = Export.Death(
            person: first.person, settled: true, era: first.era, person_checked: first.person_checked,
            codes: first.codes, shares: first.shares, assumptions: (first.assumptions ?? []) + ["a planted line"])
        XCTAssertEqual(Self.differences(got, with(deaths: deaths)).count, 1, "a changed assumption")

        let key = try XCTUnwrap(export.expected.keys.sorted().first)
        var rows = try XCTUnwrap(export.expected[key])
        rows[0] = Export.Row(
            tract: rows[0].tract, owner: rows[0].owner, num: rows[0].num, den: rows[0].den,
            paths: rows[0].paths + 1, died_unsettled: rows[0].died_unsettled)
        var expected = export.expected
        expected[key] = rows
        XCTAssertEqual(Self.differences(got, with(expected: expected)).count, 1, "a changed owner row")

        expected = export.expected
        expected[key] = nil
        XCTAssertEqual(Self.differences(got, with(expected: expected)).count, 1, "a missing date")
        XCTAssertEqual(Self.differences(got, with(deaths: Array(export.deaths.dropLast()))).count, 1, "a missing death")
    }
}
