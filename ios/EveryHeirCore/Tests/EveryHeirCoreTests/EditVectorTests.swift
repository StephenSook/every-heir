import Foundation
import XCTest

@testable import EveryHeirCore

/// The edit core against the Python engine's own Graph.edit (Tests/Vectors/edit-vectors.json,
/// written by make_edit_vectors.py). Each case feeds the core the reads the engine made, in the
/// order it made them, and checks the core asks for exactly those reads and decides as the
/// engine did. No expected value here is computed by hand.
final class EditVectorTests: XCTestCase {
    /// Any JSON value. The vectors hold the engine's rows and changes as they were.
    enum JSON: Decodable, Equatable {
        case null
        case bool(Bool)
        case number(Double)
        case string(String)
        case array([JSON])
        case object([String: JSON])

        init(from decoder: Decoder) throws {
            let c = try decoder.singleValueContainer()
            if c.decodeNil() {
                self = .null
            } else if let b = try? c.decode(Bool.self) {
                self = .bool(b)
            } else if let n = try? c.decode(Double.self) {
                self = .number(n)
            } else if let s = try? c.decode(String.self) {
                self = .string(s)
            } else if let a = try? c.decode([JSON].self) {
                self = .array(a)
            } else {
                self = .object(try c.decode([String: JSON].self))
            }
        }

        subscript(_ key: String) -> JSON? {
            if case .object(let o) = self { return o[key] }
            return nil
        }

        var string: String? { if case .string(let s) = self { return s } else { return nil } }
        var bool: Bool? { if case .bool(let b) = self { return b } else { return nil } }
        var int: Int? { if case .number(let n) = self { return Int(exactly: n) } else { return nil } }
        var array: [JSON]? { if case .array(let a) = self { return a } else { return nil } }
        var isNull: Bool { self == .null }
    }

    struct Vectors: Decodable {
        let edits: [JSON]
        let holdings: [JSON]
        let deaths_ordered: [JSON]
        let repr: [JSON]
    }

    private static let vectorsURL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent()
        .deletingLastPathComponent()
        .appendingPathComponent("Vectors/edit-vectors.json")

    private func vectors() throws -> Vectors {
        try JSONDecoder().decode(Vectors.self, from: Data(contentsOf: Self.vectorsURL))
    }

    struct Bad: Error, CustomStringConvertible { let description: String }

    // MARK: - JSON to core types

    private func day(_ v: JSON?) throws -> CivilDate? {
        guard let v, !v.isNull else { return nil }
        guard let s = v.string, let d = CivilDate(iso: s) else { throw Bad(description: "not a date: \(v)") }
        return d
    }

    private func range(_ v: JSON?) throws -> Edit.DateRange? {
        guard let v, !v.isNull else { return nil }
        guard let a = v.array, a.count == 2, let from = try day(a[0]), let to = try day(a[1]) else {
            throw Bad(description: "not a date range: \(v)")
        }
        return Edit.DateRange(from: from, to: to)
    }

    private func change(_ v: JSON) throws -> Edit.Change {
        func text(_ key: String) throws -> String {
            guard let s = v[key]?.string else { throw Bad(description: "\(key) missing in \(v)") }
            return s
        }
        switch try text("kind") {
        case "add_person":
            return .addPerson(
                Edit.Person(
                    id: try text("id"), name: try text("name"), born: try range(v["born"]),
                    died: try range(v["died"]), aliveOn: try day(v["alive_on"]), sex: v["sex"]?.string,
                    spouseElection: v["spouse_election"]?.string))
        case "add_child": return .addChild(child: try text("child"), parent: try text("parent"))
        case "add_marriage": return .addMarriage(a: try text("a"), b: try text("b"))
        case "move_dates":
            return .moveDates(
                Edit.MoveDates(
                    id: try text("id"),
                    born: v["born"] == nil ? .keep : .set(try range(v["born"])),
                    died: v["died"] == nil ? .keep : .set(try range(v["died"])),
                    aliveOn: v["alive_on"] == nil ? .keep : .set(try day(v["alive_on"]))))
        case let other: return .unknown(other)
        }
    }

    /// The engine's reads for one case, handed out in order. Asking for a read the engine did
    /// not make next, or leaving one unasked, fails the case.
    final class Reads {
        private var entries: [JSON]
        private let label: String

        init(_ entries: [JSON], _ label: String) {
            self.entries = entries
            self.label = label
        }

        func next(_ name: String) throws -> JSON {
            guard let first = entries.first, first["read"]?.string == name else {
                throw Bad(description: "\(label): the core read \(name), the engine's next was \(entries.first.map { "\($0)" } ?? "nothing")")
            }
            entries.removeFirst()
            return first
        }

        func path(_ name: String) throws -> [String] {
            guard let ids = try next(name)["rows"]?.array?.first?["ids"]?.array else {
                throw Bad(description: "missing path in \(name)")
            }
            return try ids.map {
                guard let id = $0.string else { throw Bad(description: "invalid id in \(name)") }
                return id
            }
        }

        func nextSettle(_ id: String) throws -> [Reason]? {
            guard let first = entries.first, first["settle"]?.string == id else {
                throw Bad(description: "\(label): the core settled \(id), the engine's next was \(entries.first.map { "\($0)" } ?? "nothing")")
            }
            entries.removeFirst()
            guard let refused = first["refused"]?.array else { return nil }
            return refused.map { Reason($0["code"]?.string ?? "", $0["message"]?.string ?? "") }
        }

        var left: Int { entries.count }
    }

    private func deaths(_ entry: JSON) throws -> [Edit.DeathRow] {
        try (entry["rows"]?.array ?? []).map { row in
            guard let id = row["id"]?.string, let name = row["name"]?.string, let settled = row["settled"]?.bool else {
                throw Bad(description: "bad deaths row \(row)")
            }
            return Edit.DeathRow(id: id, name: name, settled: settled)
        }
    }

    /// Apply one change through the core, with the engine's guard reads; nil when it passes.
    private func apply(_ change: Edit.Change, _ reads: Reads, engineCodes: [String]) throws -> Reason? {
        switch change {
        case .addPerson(let p):
            if let reason = Edit.checkPerson(p) { return reason }
            // The write itself: the store's uniqueness constraint is the only thing that can
            // refuse it, and only the store knows whether the id is taken.
            return engineCodes == ["duplicate_person"] ? Edit.duplicatePerson(p.id) : nil
        case .addChild(let child, let parent):
            let rows = try reads.next("guard_add_child")["rows"]?.array ?? []
            let guardRow = try rows.first.map { row -> Edit.ChildGuard in
                guard let cycle = row["cycle"]?.bool, let born = row["born_before_parent"]?.bool,
                    let linked = row["already_linked"]?.bool, let inLine = row["married_in_line"]?.bool
                else { throw Bad(description: "bad guard_add_child row \(row)") }
                return Edit.ChildGuard(cycle: cycle, bornBeforeParent: born, alreadyLinked: linked, marriedInLine: inLine)
            }
            return try Edit.checkChild(
                child: child, parent: parent, guard: guardRow,
                cyclePath: { try reads.path("loop_path") },
                marriedLinkPath: { try reads.path("married_link_path") })
        case .addMarriage(let a, let b):
            return try Edit.checkMarriage(
                a: a, b: b,
                countPeople: {
                    let entry = try reads.next("count_people")
                    guard let n = entry["rows"]?.array?.first?["n"]?.int else {
                        throw Bad(description: "bad count_people \(entry)")
                    }
                    return n
                },
                inLine: {
                    let entry = try reads.next("guard_add_marriage")
                    guard let inLine = entry["rows"]?.array?.first?["married_in_line"]?.bool else {
                        throw Bad(description: "bad guard_add_marriage \(entry)")
                    }
                    return inLine
                }, path: { try reads.path("loop_path") })
        case .moveDates(let m):
            let outcome = try Edit.moveDates(
                m,
                read: {
                    guard let row = try reads.next("person_dates")["rows"]?.array?.first else { return nil }
                    return Edit.PersonDates(
                        name: row["name"]?.string ?? "", bornFrom: try day(row["born_from"]),
                        bornTo: try day(row["born_to"]), diedFrom: try day(row["died_from"]),
                        diedTo: try day(row["died_to"]), aliveOn: try day(row["alive_on"]))
                },
                guardDates: { bornFrom, bornTo in
                    let entry = try reads.next("guard_dates")
                    XCTAssertEqual(try day(entry["params"]?["born_from"]), bornFrom, "guard_dates born_from")
                    XCTAssertEqual(try day(entry["params"]?["born_to"]), bornTo, "guard_dates born_to")
                    guard let row = entry["rows"]?.array?.first, let born = row["born_before_parent"]?.bool else {
                        throw Bad(description: "bad guard_dates \(entry)")
                    }
                    let together = try (row["together"]?.array ?? []).map { o -> Edit.Together in
                        guard let id = o["id"]?.string, let from = try day(o["died_from"]), let to = try day(o["died_to"]) else {
                            throw Bad(description: "bad together \(o)")
                        }
                        return Edit.Together(id: id, diedFrom: from, diedTo: to, aliveOn: try day(o["alive_on"]))
                    }
                    return Edit.DatesGuard(bornBeforeParent: born, together: together)
                })
            if case .refused(let reasons) = outcome { return reasons.first }
            return nil
        case .unknown(let kind):
            return Edit.unknownKind(kind)
        }
    }

    // MARK: - Edits

    func testEveryEditDecidesAsTheEngine() throws {
        let cases = try vectors().edits
        XCTAssertFalse(cases.isEmpty)
        var codes = Set<String>()
        var committed = 0
        for (i, c) in cases.enumerated() {
            let label = "\(c["family"]?.string ?? "?") #\(i) \(c["change"]?["kind"]?.string ?? "?")"
            let want = try XCTUnwrap(c["result"], label)
            let engineCodes = (want["codes"]?.array ?? []).compactMap(\.string)
            let reads = Reads(c["reads"]?.array ?? [], label)

            let before = try deaths(reads.next("deaths"))
            let got: Edit.Result
            if let reason = try apply(change(try XCTUnwrap(c["change"], label)), reads, engineCodes: engineCodes) {
                got = .refused(reason)
            } else {
                let after = try deaths(reads.next("deaths"))
                got = try Edit.replay(before: before, after: after) { death in try reads.nextSettle(death.id) }
            }
            XCTAssertEqual(reads.left, 0, "\(label): the engine made reads the core did not ask for")
            XCTAssertEqual(got.committed, want["committed"]?.bool, "\(label): committed")
            XCTAssertEqual(got.codes, engineCodes, "\(label): codes")
            XCTAssertEqual(got.message, want["message"]?.string, "\(label): message")
            XCTAssertEqual(got.death, want["death"]?.string, "\(label): death")
            XCTAssertEqual(got.replayed, (want["replayed"]?.array ?? []).compactMap(\.string), "\(label): replayed")
            XCTAssertEqual(got.unsettled, (want["unsettled"]?.array ?? []).compactMap(\.string), "\(label): unsettled")
            codes.formUnion(engineCodes)
            if got.committed { committed += 1 }
        }
        XCTAssertGreaterThan(committed, 0, "no edit committed")
        XCTAssertGreaterThan(codes.count, 5, "the vectors reach few refusal codes: \(codes)")
    }

    // MARK: - Holdings, as a client enters its own family

    /// Each add_holding case: the open check on `settled_count`, then the fraction and its size,
    /// then `count_people` for the holder and `tract_holders`, each only once the checks before
    /// it pass, deciding as the engine did.
    func testEveryHoldingDecidesAsTheEngine() throws {
        let cases = try vectors().holdings
        XCTAssertGreaterThan(cases.count, 10)
        var codes = Set<String>()
        var accepted = 0
        for (i, c) in cases.enumerated() {
            let h = try XCTUnwrap(c["holding"], "case \(i)")
            let holding = Edit.Holding(
                person: try XCTUnwrap(h["person"]?.string), tract: try XCTUnwrap(h["tract"]?.string),
                tractName: try XCTUnwrap(h["tract_name"]?.string), num: try XCTUnwrap(h["num"]?.string),
                den: try XCTUnwrap(h["den"]?.string))
            let label = "\(c["family"]?.string ?? "?") #\(i) \(holding.person) \(holding.num)/\(holding.den)"
            let reads = Reads(c["reads"]?.array ?? [], label)

            let settled = try reads.next("settled_count")
            let n = try XCTUnwrap(settled["rows"]?.array?.first?["n"]?.int, "\(label): settled_count")
            var got = Edit.checkOpen(settledCount: n)
            if got == nil {
                got = try Edit.checkHolding(
                    holding,
                    entered: {
                        let rows = try reads.next("count_people")["rows"]?.array ?? []
                        guard rows.count == 1, let n = rows[0]["n"]?.int else {
                            throw Bad(description: "bad count_people rows \(rows)")
                        }
                        return n == 1
                    },
                    holders: {
                        let rows = try reads.next("tract_holders")["rows"]?.array ?? []
                        return try rows.map { row in
                            guard let person = row["person"]?.string, let num = row["num"]?.string,
                                let den = row["den"]?.string
                            else { throw Bad(description: "bad tract_holders row \(row)") }
                            return Edit.Holder(person: person, share: try Rational(wireNum: num, wireDen: den))
                        }
                    })
            }
            XCTAssertEqual(reads.left, 0, "\(label): the engine made reads the core did not ask for")
            let want = try XCTUnwrap(c["result"], label)
            if want["ok"]?.bool == true {
                XCTAssertNil(got, "\(label): the engine accepted it")
                accepted += 1
            } else {
                XCTAssertEqual(got?.code, want["code"]?.string, "\(label): code")
                XCTAssertEqual(got?.message, want["message"]?.string, "\(label): message")
                codes.formUnion([want["code"]?.string ?? "?"])
            }
        }
        XCTAssertEqual(codes, ["bad_value", "duplicate_holding", "facts_frozen", "tract_over_one", "unknown_person"])
        XCTAssertGreaterThan(accepted, 3, "few accepted holdings")
    }

    func testDeathsOrderedIsTheEngines() throws {
        let cases = try vectors().deaths_ordered
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            func side(_ v: JSON?) throws -> (CivilDate, CivilDate, CivilDate?) {
                let a = try XCTUnwrap(v?.array)
                return (try XCTUnwrap(try day(a[0])), try XCTUnwrap(try day(a[1])), try day(a[2]))
            }
            XCTAssertEqual(Edit.deathsOrdered(try side(c["a"]), try side(c["b"])), c["ordered"]?.bool, "\(c)")
        }
    }

    func testReprIsPythons() throws {
        let cases = try vectors().repr
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            let text = try XCTUnwrap(c["text"]?.string)
            XCTAssertEqual(Edit.repr(text), c["repr"]?.string, "repr of \(text.debugDescription)")
        }
    }

    /// add_holding writes the numerator and denominator as given, not reduced, as 64-bit
    /// integers. A part that is not a decimal integer or does not fit has no parts.
    func testHoldingPartsAreTheStoresIntegers() {
        func parts(_ num: String, _ den: String) -> [Int64]? {
            Edit.holdingParts(Edit.Holding(person: "p", tract: "t", tractName: "t", num: num, den: den))
                .map { [$0.num, $0.den] }
        }
        XCTAssertEqual(parts("1", "1"), [1, 1])
        XCTAssertEqual(parts("2", "4"), [2, 4])
        XCTAssertEqual(parts("9223372036854775807", "9223372036854775807"), [Int64.max, Int64.max])
        XCTAssertNil(parts("1", "9223372036854775808"))
        XCTAssertNil(parts("9223372036854775808", "9223372036854775808"))
        XCTAssertNil(parts("1.5", "2"))
        XCTAssertNil(parts("1", ""))
    }
}
