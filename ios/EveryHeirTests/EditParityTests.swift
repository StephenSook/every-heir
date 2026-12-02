import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

/// Every edit in vectors/edits.json, run by the phone on a working copy of the shipped store, as
/// tests/test_edits.py runs it on the engine: build the family, settle its deaths, then apply
/// each edit and compare the outcome. A refused edit must leave the store's facts and settled
/// deaths exactly as they were.
///
/// The engine's test starts from an empty graph; the shipped store also holds the court family.
/// An edit replays every settled death in the store, so the court family's two settled deaths
/// replay inside each edit's transaction too. The test family's deaths and people are compared
/// with the vector file; the court family's replayed shares are compared with its export, and
/// its people may only appear among the unsettled deaths it already had.
final class EditParityTests: XCTestCase {
    // MARK: - vectors/edits.json

    struct Vectors: Decodable {
        let note: String
        let change_kinds: [String]
        let vectors: [Family]
    }

    struct Family: Decodable {
        struct Person: Decodable {
            let id: String
            let name: String
            let born: [String]?
            let died: [String]?
            let alive_on: String?
            let sex: String?
            let spouse_election: String?
        }
        struct Step: Decodable {
            let death: String
            let settles: Bool
        }
        struct Expect: Decodable {
            let committed: Bool
            let settled: [String: [String: String]]?
            let unsettled: [String]?
            let codes: [String]?
            let death: String?
        }
        struct EditCase: Decodable {
            let change: ChangeJSON
            let expect: Expect
        }
        let id: String
        let people: [Person]
        let children: [[String]]
        let marriages: [[String]]
        let settle: [Step]
        let edits: [EditCase]
    }

    /// A change as the engine's `edit` takes it: a kind, then fields. For move_dates a field
    /// that is absent keeps the date and a null removes it.
    struct ChangeJSON: Decodable {
        let kind: String
        let change: Edit.Change

        private struct Key: CodingKey {
            var stringValue: String
            var intValue: Int? { nil }
            init(stringValue: String) { self.stringValue = stringValue }
            init?(intValue: Int) { nil }
        }

        init(from decoder: any Decoder) throws {
            let c = try decoder.container(keyedBy: Key.self)
            func key(_ name: String) -> Key { Key(stringValue: name) }
            func string(_ name: String) throws -> String { try c.decode(String.self, forKey: key(name)) }
            func optional(_ name: String) throws -> String? { try c.decodeIfPresent(String.self, forKey: key(name)) }
            func range(_ name: String) throws -> Edit.DateRange? {
                try c.decodeIfPresent([String].self, forKey: key(name)).map(Self.range)
            }
            func day(_ name: String) throws -> CivilDate? { try optional(name).map(Self.day) }
            func field<V>(_ name: String, _ read: (String) throws -> V?) throws -> Edit.Field<V> {
                c.contains(key(name)) ? .set(try read(name)) : .keep
            }
            kind = try string("kind")
            switch kind {
            case "add_person":
                change = .addPerson(
                    Edit.Person(
                        id: try string("id"), name: try string("name"), born: try range("born"), died: try range("died"),
                        aliveOn: try day("alive_on"), sex: try optional("sex"),
                        spouseElection: try optional("spouse_election")))
            case "add_child":
                change = .addChild(child: try string("child"), parent: try string("parent"))
            case "add_marriage":
                change = .addMarriage(a: try string("a"), b: try string("b"))
            case "move_dates":
                change = .moveDates(
                    Edit.MoveDates(
                        id: try string("id"), born: try field("born", range), died: try field("died", range),
                        aliveOn: try field("alive_on", day)))
            default:
                change = .unknown(kind)
            }
        }

        static func day(_ text: String) throws -> CivilDate {
            guard let day = CivilDate(iso: text) else { throw CocoaError(.coderInvalidValue) }
            return day
        }

        static func range(_ pair: [String]) throws -> Edit.DateRange {
            guard pair.count == 2 else { throw CocoaError(.coderInvalidValue) }
            return Edit.DateRange(from: try day(pair[0]), to: try day(pair[1]))
        }
    }

    private final class Marker {}

    private func vectors() throws -> Vectors {
        let url = try XCTUnwrap(
            Bundle(for: Marker.self).url(forResource: "vectors", withExtension: nil), "no vectors folder"
        ).appendingPathComponent("edits.json")
        return try JSONDecoder().decode(Vectors.self, from: Data(contentsOf: url))
    }

    // MARK: - The family on the shipped store

    private func store(for family: Family) async throws -> Database {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("edit-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: dir) }
        let copy = dir.appendingPathComponent("every-heir.rl")
        try FileManager.default.copyItem(at: try BundledStore.verifiedURL(), to: copy)
        let db = try Database(path: copy.path)

        try await db.write { tx in
            func text(_ value: String?) -> CypherValue { value.map { .string($0) } ?? .null }
            for p in family.people {
                try tx.run(
                    BundledCypher.statement(
                        named: "add_person",
                        [
                            "id": .string(p.id), "name": .string(p.name), "born_from": text(p.born?.first),
                            "born_to": text(p.born?.last), "died_from": text(p.died?.first),
                            "died_to": text(p.died?.last), "alive_on": text(p.alive_on), "sex": text(p.sex),
                            "spouse_election": text(p.spouse_election),
                        ]))
            }
            for link in family.children {
                try tx.run(
                    BundledCypher.statement(named: "add_child", ["child": .string(link[0]), "parent": .string(link[1])]))
            }
            for pair in family.marriages {
                try tx.run(BundledCypher.statement(named: "add_marriage", ["a": .string(pair[0]), "b": .string(pair[1])]))
            }
        }
        for step in family.settle {
            let outcome = try await StoreSettle.settle(step.death, on: db)
            if case .ok = outcome {
                XCTAssertTrue(step.settles, "\(family.id): \(step.death) settled, the engine refused it")
            } else {
                XCTAssertFalse(step.settles, "\(family.id): \(step.death) was refused: \(outcome)")
            }
        }
        return db
    }

    /// What a refused edit must not change: the family's facts, which deaths are settled, and
    /// each settled death's share total, all read with the bundled statements.
    private struct Snapshot: Equatable {
        let family: [Record]
        let deaths: [Record]
        let sums: [[Record]]
    }

    private func snapshot(_ db: Database) async throws -> Snapshot {
        try await db.read { tx in
            let deaths = try tx.run(BundledCypher.statement(named: "deaths")).records
            let ids = try tx.run(BundledCypher.statement(named: "deaths")).decode(DeathListRow.self).map(\.id)
            return Snapshot(
                family: try tx.run(BundledCypher.statement(named: "family")).records,
                deaths: deaths,
                sums: try ids.map { try tx.run(BundledCypher.statement(named: "sum_shares", ["x": .string($0)])).records })
        }
    }

    // MARK: - Tests

    /// The court family already in the store: its settled shares, from its export, and its people.
    private func court() throws -> (shares: [String: [String: String]], people: Set<String>) {
        let export = try Export.load("reed-v-norman")
        var shares: [String: [String: String]] = [:]
        for death in export.deaths where death.settled {
            shares[death.person] = Dictionary(uniqueKeysWithValues: death.shares.map { ($0.heir, "\($0.num)/\($0.den)") })
        }
        return (shares, Set(export.facts.people.map(\.id)))
    }

    private func shares(_ plans: [Plan]) -> [String: [String: String]] {
        var out: [String: [String: String]] = [:]
        for plan in plans {
            out[plan.decedent] = Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) })
        }
        return out
    }

    func testEveryEditVectorMatchesTheEngine() async throws {
        let all = try vectors()
        let court = try court()
        XCTAssertFalse(court.shares.isEmpty)
        XCTAssertTrue(all.note.hasPrefix("Test fixtures, not evidence."))
        var committed = 0
        var refused = 0
        var kinds: Set<String> = []
        for family in all.vectors {
            let mine = Set(family.people.map(\.id))
            XCTAssertTrue(mine.isDisjoint(with: court.people), family.id)
            let db = try await store(for: family)
            for (n, step) in family.edits.enumerated() {
                let label = "\(family.id) edit \(n + 1) (\(step.change.kind))"
                kinds.insert(step.change.kind)
                let before = try await snapshot(db)
                let got = try await StoreEdit.edit(step.change.change, on: db)
                let want = step.expect
                XCTAssertEqual(got.result.committed, want.committed, "\(label): \(got.result)")
                if want.committed {
                    committed += 1
                    XCTAssertEqual(shares(got.settled.filter { mine.contains($0.decedent) }), want.settled, label)
                    XCTAssertEqual(
                        shares(got.settled.filter { !mine.contains($0.decedent) }), court.shares,
                        "\(label): the court family's replayed shares")
                    XCTAssertEqual(got.result.unsettled.filter(mine.contains), want.unsettled, label)
                    for other in got.result.unsettled where !mine.contains(other) {
                        XCTAssertTrue(court.people.contains(other), "\(label): \(other) unsettled")
                        XCTAssertNil(court.shares[other], "\(label): \(other) was settled before")
                    }
                    XCTAssertEqual(got.settled.map(\.decedent), got.result.replayed, label)
                } else {
                    refused += 1
                    XCTAssertEqual(got.result.codes, want.codes, label)
                    XCTAssertEqual(got.result.death, want.death, label)
                    XCTAssertEqual(got.settled, [], label)
                    let after = try await snapshot(db)
                    XCTAssertEqual(after, before, "\(label): a refused edit changed the store")
                }
            }
        }
        XCTAssertEqual(committed + refused, all.vectors.map(\.edits.count).reduce(0, +))
        XCTAssertGreaterThan(committed, 0)
        XCTAssertGreaterThan(refused, 0)
        XCTAssertEqual(kinds, Set(all.change_kinds).intersection(kinds))
        XCTAssertTrue(kinds.isSuperset(of: ["add_person", "add_child", "move_dates"]))
    }

    /// A family whose edits all commit, run as one transaction carrying every change, ends where
    /// the engine's last edit ends: the same replayed shares and the same unsettled deaths.
    func testSeveralChangesInOneTransactionEndWhereTheLastEditEnds() async throws {
        let court = try court()
        let families = try vectors().vectors.filter { $0.edits.count > 1 && $0.edits.allSatisfy(\.expect.committed) }
        XCTAssertFalse(families.isEmpty)
        for family in families {
            let mine = Set(family.people.map(\.id))
            let db = try await store(for: family)
            let got = try await StoreEdit.edit(family.edits.map(\.change.change), on: db)
            let last = try XCTUnwrap(family.edits.last).expect
            XCTAssertTrue(got.result.committed, family.id)
            XCTAssertEqual(shares(got.settled.filter { mine.contains($0.decedent) }), last.settled, family.id)
            XCTAssertEqual(shares(got.settled.filter { !mine.contains($0.decedent) }), court.shares, family.id)
            XCTAssertEqual(got.result.unsettled.filter(mine.contains), last.unsettled, family.id)
        }
    }

    /// A refused change in the middle stops the edit: nothing of the changes before it stays.
    func testARefusedChangeInsideAnEditKeepsNoneOfIt() async throws {
        let family = try XCTUnwrap(try vectors().vectors.first)
        let db = try await store(for: family)
        let before = try await snapshot(db)
        let first = try XCTUnwrap(family.edits.first { $0.expect.committed }).change.change
        let got = try await StoreEdit.edit([first, .unknown("rename")], on: db)
        XCTAssertFalse(got.result.committed)
        XCTAssertEqual(got.result.codes, ["bad_value"])
        let after = try await snapshot(db)
        XCTAssertEqual(after, before)
    }

    /// tests/test_edits.py's unknown-kind case: refused as bad_value, and nothing changes.
    func testAnUnknownChangeKindChangesNothing() async throws {
        let family = try XCTUnwrap(try vectors().vectors.first)
        let db = try await store(for: family)
        let before = try await snapshot(db)
        let got = try await StoreEdit.edit(.unknown("rename"), on: db)
        XCTAssertFalse(got.result.committed)
        XCTAssertEqual(got.result.codes, ["bad_value"])
        XCTAssertEqual(got.result.message, "unknown change kind 'rename'")
        let after = try await snapshot(db)
        XCTAssertEqual(after, before)
    }

    /// The snapshot sees a committed edit, so an equal snapshot after a refusal means something.
    func testTheSnapshotSeesACommittedEdit() async throws {
        let family = try XCTUnwrap(try vectors().vectors.first)
        let db = try await store(for: family)
        let before = try await snapshot(db)
        let step = try XCTUnwrap(family.edits.first { $0.expect.committed })
        let got = try await StoreEdit.edit(step.change.change, on: db)
        XCTAssertTrue(got.result.committed)
        let after = try await snapshot(db)
        XCTAssertNotEqual(after, before)
    }
}
