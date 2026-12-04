import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

/// vectors/from-empty.json, run by the phone as a person starts their own family: a copy of the
/// shipped rules-only store opened for writing, then the engine's calls one at a time in the
/// vector's order (`StoreEntry` for the entry calls, `StoreSettle` and `StoreHoldings` for the
/// rest). Every step's result equals the Python engine's. The refused step leaves every node and
/// relationship as it was, and every accepted entry call changes them, so the unchanged check
/// can fail.
final class FromEmptyTests: XCTestCase {
    private struct Vector: Decodable {
        let note: String
        let label: String
        let store: String
        let mode: String
        let relate_version: String
        let steps: [Step]
    }

    private struct OwnFamilyVectors: Decodable {
        struct Cases: Decodable {
            let child_range_starts_first: Scenario
            let spouse_born_after: Scenario
        }

        struct Scenario: Decodable {
            struct Entry: Decodable {
                let call: String
                let args: Args
            }

            /// A settled death has an era and shares; a refused one has its codes.
            struct Settlement: Decodable {
                let person: String
                let era: String?
                let shares: [String: String]?
                let refused_codes: [String]?
            }

            let entries: [Entry]
            let settled: [Settlement]
            let owners: [String: [String: String]]
            let unclear: [String: [String]]?
        }

        let cases: Cases
    }

    private struct Step: Decodable {
        let call: String
        let args: Args
        let expect: Expect
    }

    private struct Args: Decodable {
        var id: String?
        var name: String?
        var born: [String]?
        var died: [String]?
        var alive_on: String?
        var sex: String?
        var spouse_election: String?
        var person: String?
        var tract: String?
        var tract_name: String?
        /// As text: one denominator is past Int64, so `vector()` quotes both parts first.
        var num: String?
        var den: String?
        var a: String?
        var b: String?
        var child: String?
        var parent: String?
        var as_of: String?
        var decedent: String?
    }

    private struct Expect: Decodable {
        /// One death settle_all settled.
        struct Settled: Decodable, Equatable {
            let person: String
            let era: String
            let shares: [String: String]
        }

        var ok: Bool?
        var refused: String?
        var unchanged: Bool?
        var owners: [String: String]?
        var era: String?
        var shares: [String: String]?
        /// settle_all: what it settled, and the death and codes it stopped at.
        var settled: [Settled]?
        var death: String?
        var refused_codes: [String]?
    }

    private final class Marker {}

    private func vector() throws -> Vector {
        let url = try XCTUnwrap(
            Bundle(for: Marker.self).url(forResource: "vectors", withExtension: nil), "no vectors folder"
        ).appendingPathComponent("from-empty.json")
        return try decodeVector(Vector.self, at: url)
    }

    private func decodeVector<T: Decodable>(_ type: T.Type, at url: URL) throws -> T {
        // A JSON number past Int64 does not decode as an integer, so quote every holding's parts
        // and read them as the text the engine wrote.
        let raw = try String(contentsOf: url, encoding: .utf8)
        let quoted = raw.replacingOccurrences(
            of: #""(num|den)": (-?[0-9]+)"#, with: #""$1": "$2""#, options: .regularExpression)
        XCTAssertNotEqual(quoted, raw, "the vector has no holding parts to read as text")
        return try JSONDecoder().decode(type, from: Data(quoted.utf8))
    }

    /// The entry steps the vector accepts before its first read: the family as entered.
    private func acceptedEntries(_ vector: Vector) -> [Step] {
        vector.steps.prefix { $0.call.hasPrefix("add_") }.filter { $0.expect.refused == nil }
    }

    /// A copy of the shipped rules-only store, opened for writing.
    private func rulesOnlyCopy() throws -> Database {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("from-empty-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: dir) }
        let copy = dir.appendingPathComponent("own-family.rl")
        try FileManager.default.copyItem(at: try BundledStore.verifiedURL(.rulesOnly), to: copy)
        return try Database(path: copy.path)
    }

    /// Every node and relationship the store holds, read with the store-comparison statements.
    private func state(_ db: Database) async throws -> [Record] {
        try await db.read { tx in
            try tx.run(BundledCypher.statement(named: "store_nodes")).records
                + tx.run(BundledCypher.statement(named: "store_relationships")).records
        }
    }

    private static func day(_ text: String?) throws -> CivilDate? {
        guard let text else { return nil }
        guard let day = CivilDate(iso: text) else { throw CocoaError(.coderInvalidValue) }
        return day
    }

    private static func range(_ pair: [String]?) throws -> Edit.DateRange? {
        guard let pair else { return nil }
        guard pair.count == 2, let from = try day(pair[0]), let to = try day(pair[1]) else {
            throw CocoaError(.coderInvalidValue)
        }
        return Edit.DateRange(from: from, to: to)
    }

    private func call(_ name: String, args a: Args) throws -> StoreEntry.Call? {
        switch name {
        case "add_person":
            return .person(
                Edit.Person(
                    id: try XCTUnwrap(a.id), name: try XCTUnwrap(a.name), born: try Self.range(a.born),
                    died: try Self.range(a.died), aliveOn: try Self.day(a.alive_on), sex: a.sex,
                    spouseElection: a.spouse_election))
        case "add_holding":
            return .holding(
                Edit.Holding(
                    person: try XCTUnwrap(a.person), tract: try XCTUnwrap(a.tract),
                    tractName: try XCTUnwrap(a.tract_name), num: try XCTUnwrap(a.num), den: try XCTUnwrap(a.den)))
        case "add_marriage":
            return .marriage(a: try XCTUnwrap(a.a), b: try XCTUnwrap(a.b))
        case "add_child":
            return .child(child: try XCTUnwrap(a.child), parent: try XCTUnwrap(a.parent))
        default:
            return nil
        }
    }

    func testTheRulesOnlyStoreIsShippedAndVerified() throws {
        let url = try BundledStore.verifiedURL(.rulesOnly)
        XCTAssertEqual(url.lastPathComponent, "rules-only.rl")
        XCTAssertNotEqual(url, try BundledStore.verifiedURL(.court))
    }

    func testAnOverlappingDeathDateStopsTheLandRead() async throws {
        // Test fixture. Three siblings inherited before their death ranges began.
        let db = try rulesOnlyCopy()
        let tract = "tract"
        let branches = [
            ("early", "Early child", "2005-02-01", "2005-06-01"),
            ("late", "Late child", "2005-04-01", "2005-12-31"),
            ("later", "Later child", "2005-05-01", "2006-01-31"),
        ]
        var calls: [StoreEntry.Call] = [
            .person(Edit.Person(id: "first", name: "First holder", died: try Self.range(["2001-03-01", "2001-03-01"]))),
            .holding(Edit.Holding(person: "first", tract: tract, tractName: "Test tract", num: "1", den: "1")),
        ]
        for (id, name, from, to) in branches {
            let heir = "\(id)-heir"
            calls += [
                .person(Edit.Person(id: id, name: name, died: try Self.range([from, to]))),
                .person(Edit.Person(id: heir, name: "Child of \(name)", aliveOn: try Self.day("2010-01-01"))),
                .child(child: id, parent: "first"),
                .child(child: heir, parent: id),
            ]
        }
        for call in calls {
            let reason = try await StoreEntry.enter(call, on: db)
            XCTAssertNil(reason)
        }
        let (plans, stopped) = try await StoreSettle.settleAll(of: tract, on: db)
        XCTAssertNil(stopped)
        XCTAssertEqual(plans.count, 4)
        let snapshot = try await FamilySession.read(db, plans: plans, stopped: stopped)
        let overlap = try XCTUnwrap(snapshot.moments.first { $0.id == "early" })
        XCTAssertEqual(overlap.asOf.description, "2005-06-01")
        XCTAssertEqual(overlap.unclearRanges, [
            "Late child died between April 1, 2005 and December 31, 2005.",
            "Later child died between May 1, 2005 and January 31, 2006.",
        ])
        let last = try XCTUnwrap(snapshot.moments.last)
        XCTAssertEqual(last.asOf.description, "2006-01-31")
        XCTAssertTrue(last.unclearRanges.isEmpty)
        let owners = try await db.read { tx in
            try StoreHoldings.owners(of: tract, asOf: last.asOf.description, in: tx)
        }
        XCTAssertEqual(Set(owners.map(\.owner)), ["early-heir", "late-heir", "later-heir"])
    }

    func testChildWhoseDeathRangeStartsFirstSettlesAfterInheriting() async throws {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "own-family-vectors", withExtension: "json"))
        let vector = try decodeVector(OwnFamilyVectors.self, at: url).cases.child_range_starts_first
        let tract = try XCTUnwrap(vector.entries.first { $0.call == "add_holding" }?.args.tract)
        let db = try rulesOnlyCopy()
        for step in vector.entries {
            let entry = try XCTUnwrap(try call(step.call, args: step.args))
            let reason = try await StoreEntry.enter(entry, on: db)
            XCTAssertNil(reason, "\(step.call): \(reason?.message ?? "")")
        }

        // The child's death waits until the parent passes on a share. Skipping it leaves only the parent's plan.
        let (plans, stopped) = try await StoreSettle.settleAll(of: tract, on: db)
        XCTAssertNil(stopped)
        XCTAssertEqual(plans.map(\.decedent), vector.settled.map(\.person))
        for (plan, expected) in zip(plans, vector.settled) {
            XCTAssertEqual(plan.eraID, expected.era, expected.person)
            XCTAssertEqual(
                Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) }),
                expected.shares, expected.person)
        }

        for (date, expected) in vector.owners {
            let owners = try await db.read { tx in try StoreHoldings.owners(of: tract, asOf: date, in: tx) }
            XCTAssertEqual(
                Dictionary(uniqueKeysWithValues: owners.map { ($0.owner, "\($0.num)/\($0.den)") }), expected, date)
        }

        // Use the same query as FamilySession. Its timeline has no moment for this vector's unclear date.
        for (date, expected) in try XCTUnwrap(vector.unclear) {
            let ids = try await db.read { tx in
                try tx.run(BundledCypher.statement(named: "holdings_unclear", [
                    "tract": .string(tract), "as_of": .string(date),
                ])).decode(UnclearRow.self).map(\.id)
            }
            XCTAssertEqual(ids, expected, date)
        }
    }

    func testSpouseBornAfterTheDeathIsRefusedByNameAndDate() async throws {
        // No phone screen takes a spouse's birth date, so the vector's calls are entered below the form.
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "own-family-vectors", withExtension: "json"))
        let vector = try decodeVector(OwnFamilyVectors.self, at: url).cases.spouse_born_after
        let tract = try XCTUnwrap(vector.entries.first { $0.call == "add_holding" }?.args.tract)
        let db = try rulesOnlyCopy()
        for step in vector.entries {
            let entry = try XCTUnwrap(try call(step.call, args: step.args))
            let reason = try await StoreEntry.enter(entry, on: db)
            XCTAssertNil(reason, "\(step.call): \(reason?.message ?? "")")
        }

        let (plans, stopped) = try await StoreSettle.settleAll(of: tract, on: db)
        let settled = vector.settled.filter { $0.refused_codes == nil }
        XCTAssertEqual(plans.map(\.decedent), settled.map(\.person))
        for (plan, expected) in zip(plans, settled) {
            XCTAssertEqual(plan.eraID, expected.era, expected.person)
            XCTAssertEqual(
                Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) }),
                expected.shares, expected.person)
        }
        let refused = try XCTUnwrap(vector.settled.first { $0.refused_codes != nil })
        let stop = try XCTUnwrap(stopped, "the spouse born after the death must stop the settle")
        XCTAssertEqual(stop.person, refused.person)
        XCTAssertEqual(stop.reasons.map(\.code), refused.refused_codes)
        // The engine's sentence for this vector (Graph.settle on the same calls). The date comes
        // from the spouses read's born_from, so a row that drops it would say "on None".
        XCTAssertEqual(stop.reasons.map(\.message), ["spouse of a was born on 2011-01-01, after child a died"])

        for (date, expected) in vector.owners {
            let owners = try await db.read { tx in try StoreHoldings.owners(of: tract, asOf: date, in: tx) }
            XCTAssertEqual(
                Dictionary(uniqueKeysWithValues: owners.map { ($0.owner, "\($0.num)/\($0.den)") }), expected, date)
        }
    }

    func testEveryFromEmptyStepMatchesTheEngine() async throws {
        let vector = try vector()
        XCTAssertEqual(vector.label, "test fixture, not evidence")
        XCTAssertEqual(vector.store, StoreCheck.rulesOnlyPath)
        XCTAssertEqual(vector.mode, "release")
        XCTAssertEqual(vector.relate_version, "1.5.0")
        XCTAssertTrue(
            vector.steps.contains { $0.args.den == "9223372036854775808" }, "the part past Int64 was not read exactly")

        let db = try rulesOnlyCopy()
        let empty = try await state(db)
        XCTAssertFalse(empty.isEmpty, "the rules-only store holds the rules")
        XCTAssertFalse(
            empty.contains { ($0["labels"]?.listValue ?? []).contains(.string("Person")) }, "it holds no person")

        var counts: [String: Int] = [:]
        for (index, step) in vector.steps.enumerated() {
            let label = "step \(index) \(step.call)"
            counts[step.call, default: 0] += 1
            if let entry = try call(step.call, args: step.args) {
                let before = try await state(db)
                let reason = try await StoreEntry.enter(entry, on: db)
                let after = try await state(db)
                if let code = step.expect.refused {
                    XCTAssertEqual(reason?.code, code, label)
                    XCTAssertEqual(step.expect.unchanged, true, label)
                    XCTAssertEqual(after, before, "\(label): a refused call changed the store")
                } else {
                    XCTAssertEqual(step.expect.ok, true, label)
                    XCTAssertNil(reason, "\(label): \(reason?.message ?? "")")
                    XCTAssertNotEqual(after, before, "\(label): an accepted call wrote nothing")
                }
                continue
            }
            switch step.call {
            case "settle":
                let outcome = try await StoreSettle.settle(try XCTUnwrap(step.args.decedent), on: db)
                guard case .ok(let plan) = outcome else { return XCTFail("\(label): \(outcome)") }
                XCTAssertEqual(plan.eraID, step.expect.era, label)
                XCTAssertEqual(
                    Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) }),
                    step.expect.shares, label)
            case "settle_all":
                // The engine settles every death holding a share in cypher/deaths.cypher's order;
                // the phone's settleAll does it for one tract, so it runs for each tract entered.
                let tracts = vector.steps.filter { $0.call == "add_holding" && $0.expect.refused == nil }
                    .compactMap(\.args.tract)
                var settled: [Expect.Settled] = []
                var stopped: StoreSettle.StoppedDeath?
                for tract in tracts where stopped == nil {
                    let result = try await StoreSettle.settleAll(of: tract, on: db)
                    settled += result.plans.map { plan in
                        Expect.Settled(
                            person: plan.decedent, era: plan.eraID,
                            shares: Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) }))
                    }
                    stopped = result.stopped
                }
                XCTAssertEqual(settled, try XCTUnwrap(step.expect.settled), label)
                XCTAssertEqual(stopped?.person, step.expect.death, label)
                XCTAssertEqual(stopped?.reasons.map(\.code), step.expect.refused_codes, label)
            case "holdings":
                let tract = try XCTUnwrap(step.args.tract)
                let asOf = try XCTUnwrap(step.args.as_of)
                let owners = try await db.read { tx in try StoreHoldings.owners(of: tract, asOf: asOf, in: tx) }
                XCTAssertEqual(
                    Dictionary(uniqueKeysWithValues: owners.map { ($0.owner, "\($0.num)/\($0.den)") }),
                    step.expect.owners, label)
            default:
                XCTFail("\(label): a call the test does not know")
            }
        }
        XCTAssertEqual(vector.steps.count, 26)
        XCTAssertEqual(
            counts,
            [
                "add_person": 9, "add_holding": 4, "add_marriage": 2, "add_child": 6, "holdings": 3, "settle": 1,
                "settle_all": 1,
            ])
        XCTAssertEqual(vector.steps.compactMap(\.expect.refused), ["bad_value", "unknown_person", "married_in_line"])
    }

    /// After a death settles, the store's facts are frozen: every entry call is refused with
    /// facts_frozen and writes nothing.
    func testEntryAfterASettledDeathIsRefused() async throws {
        let vector = try vector()
        let db = try rulesOnlyCopy()
        let entries = acceptedEntries(vector)
        XCTAssertEqual(entries.count, 18)
        for step in entries {
            let entry = try XCTUnwrap(try call(step.call, args: step.args))
            let reason = try await StoreEntry.enter(entry, on: db)
            XCTAssertNil(reason, "\(step.call): \(reason?.message ?? "")")
        }
        guard case .ok = try await StoreSettle.settle("x", on: db) else { return XCTFail("x did not settle") }
        let before = try await state(db)
        let late: [StoreEntry.Call] = [
            .person(Edit.Person(id: "c5", name: "child 5", aliveOn: CivilDate(iso: "2015-01-01"))),
            .child(child: "g1", parent: "c1"),
            .marriage(a: "c1", b: "g1"),
            .holding(Edit.Holding(person: "s", tract: "other", tractName: "the other place", num: "1", den: "2")),
        ]
        for entry in late {
            let reason = try await StoreEntry.enter(entry, on: db)
            XCTAssertEqual(reason?.code, "facts_frozen", "\(entry)")
            XCTAssertEqual(
                reason?.message, "a death is already settled; enter the change in a new graph and replay")
        }
        let after = try await state(db)
        XCTAssertEqual(after, before)
    }
}
