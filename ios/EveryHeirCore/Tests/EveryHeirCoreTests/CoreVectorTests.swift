import BigInt
import Foundation
import XCTest

@testable import EveryHeirCore

/// The core against the Python engine's own output (Tests/Vectors/core-vectors.json, written by
/// make_core_vectors.py from a run of the engine). No expected value here is computed by hand.
final class CoreVectorTests: XCTestCase {
    // MARK: - The vectors file

    struct Vectors: Decodable {
        let engineSha256: String
        let rulesSha256: String
        let int64Max: String
        let deaths: [FamilyCase]
        let rationals: Rationals
    }

    struct FamilyCase: Decodable {
        let family: String
        let committed: Bool
        let deaths: [DeathCase]
    }

    struct DeathCase: Decodable {
        let decedent: String
        let development: Bool
        let context: ContextRow
        let eras: [EraRow]
        let survivorship: [SurvivorshipRow]
        /// What descent_over_bound returned, or nil when the engine did not ask it.
        let descentOverBound: Bool?
        /// The quotes_cited rows for the era's after-born and half-blood quotes.
        let quotes: [CitedRow]
        /// What kin_over_bound returned, or nil when the engine did not ask it.
        let kinOverBound: Bool?
        /// The remote_kin rows, or nil when the engine did not read them.
        let remoteKin: [RemoteKinRow]?
        /// Each person_dates call the engine made, in order.
        let personDates: [PersonDatesCall]
        let spouses: [KinRow]?
        let descendants: [KinRow]?
        let written: [ShareRow]?
        let settled: SettledRow?
        let refused: [ReasonRow]?
    }

    struct ContextRow: Decodable {
        let id: String
        let name: String
        let diedFrom: String?
        let diedTo: String?
        let election: String?
        let settled: Bool
        let eraIds: [String]
    }

    /// An era as death_context returns it from the store (contract request R4): the spouse
    /// rule's fields are flat, and null when the era has no spouse rule.
    struct EraRow: Decodable {
        let id: String
        let title: String
        let start: String
        let endBefore: String?
        let verified: Bool
        let problems: [String]
        let personChecked: Bool
        let personProblems: [String]
        let gapCode: String?
        let gapReason: String?
        let descendants: String?
        let spouseMode: String?
        let floorNum: Int?
        let floorDen: Int?
        let requiresElection: Bool?
        let appliesTo: String?
        let unsettledLineCounts: [Int]?
        let quoteIds: [String]
        let floorQuote: String?
    }

    struct QuoteRow: Decodable {
        let id: String
        let text: String
        let url: String
    }

    struct SurvivorshipRow: Decodable {
        let id: String
        let start: String
        let endBefore: String?
        let cite: String
        let verified: Bool
        let problems: [String]
        let personChecked: Bool
        let personProblems: [String]
        let quote: QuoteRow
    }

    struct KinRow: Decodable {
        let id: String
        let name: String
        let status: String
        let parent: String?
        let depth: Int?
        let sex: String?
        let birthUnrecorded: Bool?
        let bornFrom: String?
        let bornTo: String?
    }

    struct CitedRow: Decodable {
        let era: String
        let id: String
        let cite: String
        let text: String
        let url: String
    }

    struct RemoteKinRow: Decodable {
        let id: String
        let name: String
        let status: String
        let upPath: [String]
        let downPath: [String]
        let birthUnrecorded: Bool
    }

    struct PersonDatesRow: Decodable {
        let bornTo: String?
        let diedFrom: String?
        let aliveOn: String?
    }

    struct PersonDatesCall: Decodable {
        let id: String
        let row: PersonDatesRow
    }

    struct ShareRow: Decodable, Equatable {
        let heir: String
        let num: String
        let den: String
        let quote: String
    }

    struct LinkRow: Decodable, Equatable {
        let child: String
        let parent: String
    }

    /// A settled share with its line of child links, from the decedent down: Python's walk up
    /// the descendants' parents, which the generator checked against the engine's own link
    /// sentences before writing it.
    struct SettledShare: Decodable {
        let heir: String
        let num: String
        let den: String
        let quote: String
        let line: [LinkRow]
        var row: ShareRow { ShareRow(heir: heir, num: num, den: den, quote: quote) }
    }

    struct SettledRow: Decodable {
        let eraId: String
        let shares: [SettledShare]
        let assumptions: [String]
        let personChecked: Bool
    }

    struct ReasonRow: Decodable {
        let code: String
        let message: String
    }

    struct Fraction: Decodable {
        let num: String
        let den: String
    }

    struct Operation: Decodable {
        let a: Fraction
        let b: Fraction
        let k: Int
        let sum: Fraction
        let difference: Fraction
        let product: Fraction
        let aOverK: Fraction
        let compare: Int
        let max: Fraction
        let aFits: Bool
        let bFits: Bool
        let sumFits: Bool
        let reciprocalKPlus1: Fraction
    }

    struct Unreduced: Decodable {
        let num: String
        let den: String
        let reduced: Fraction
    }

    struct WireInt: Decodable {
        let text: String
        let value: String?
    }

    struct Rationals: Decodable {
        let operations: [Operation]
        let unreduced: [Unreduced]
        let wireInt: [WireInt]
    }

    private static let vectorsURL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent()  // Tests/EveryHeirCoreTests
        .deletingLastPathComponent()  // Tests
        .appendingPathComponent("Vectors/core-vectors.json")

    private func vectors() throws -> Vectors {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(Vectors.self, from: Data(contentsOf: Self.vectorsURL))
    }

    // MARK: - Rows to core types

    private func date(_ text: String?) throws -> CivilDate? {
        guard let text else { return nil }
        return try XCTUnwrap(CivilDate(iso: text), "not a date: \(text)")
    }

    private func era(_ row: EraRow) throws -> Era {
        var spouse: SpouseRule?
        if let mode = row.spouseMode {
            spouse = SpouseRule(
                mode: mode, floorNum: try XCTUnwrap(row.floorNum), floorDen: try XCTUnwrap(row.floorDen),
                requiresElection: try XCTUnwrap(row.requiresElection),
                appliesTo: try XCTUnwrap(row.appliesTo),
                unsettledLineCounts: row.unsettledLineCounts ?? [], floorQuote: row.floorQuote)
        }
        return Era(
            id: row.id, title: row.title, start: try XCTUnwrap(date(row.start)),
            endBefore: try date(row.endBefore), verified: row.verified, problems: row.problems,
            personChecked: row.personChecked, personProblems: row.personProblems,
            gapCode: row.gapCode, gapReason: row.gapReason ?? "", descendants: row.descendants,
            spouse: spouse, quoteIDs: row.quoteIds)
    }

    private func survivorship(_ row: SurvivorshipRow) throws -> SurvivorshipRule {
        SurvivorshipRule(
            id: row.id, start: try XCTUnwrap(date(row.start)), endBefore: try date(row.endBefore),
            cite: row.cite, verified: row.verified, problems: row.problems,
            personChecked: row.personChecked, personProblems: row.personProblems,
            quoteText: row.quote.text, quoteURL: row.quote.url)
    }

    private func kin(_ row: KinRow) throws -> Kin {
        Kin(
            id: row.id, name: row.name, status: row.status, parent: row.parent,
            depth: row.depth ?? 0, sex: row.sex, birthUnrecorded: row.birthUnrecorded ?? false,
            bornFrom: try date(row.bornFrom), bornTo: try date(row.bornTo))
    }

    private func share(_ planned: PlannedShare) -> ShareRow {
        ShareRow(
            heir: planned.heir, num: planned.share.numText, den: planned.share.denText,
            quote: planned.quote)
    }

    /// Run one death through the core's two steps, then compare with what the engine did.
    /// Returns the codes compared, so the caller can count them.
    @discardableResult
    private func check(_ c: DeathCase, in family: String) throws -> [String] {
        let label = "\(family)/\(c.decedent)"
        let ctx = DeathContext(
            id: c.context.id, name: c.context.name, diedFrom: try date(c.context.diedFrom),
            diedTo: try date(c.context.diedTo), election: c.context.election,
            settled: c.context.settled, eras: try c.eras.map(era))
        XCTAssertEqual(c.eras.map(\.id), c.context.eraIds, label)

        let outcome: Outcome<Plan>
        var asked = false
        let eraOutcome = try Settle.era(for: ctx, development: c.development) {
            asked = true
            return try XCTUnwrap(
                c.descentOverBound, "\(label): the core asked descent_over_bound, the engine did not")
        }
        XCTAssertEqual(
            asked, c.descentOverBound != nil, "\(label): descent_over_bound asked where the engine asks it")
        switch eraOutcome {
        case .refused(let reasons):
            XCTAssertNil(c.spouses, "\(label): the engine read the family, the core stopped")
            outcome = .refused(reasons)
        case .ok(let found):
            let spouses = try XCTUnwrap(c.spouses, "\(label): the core read on, the engine stopped")
            let descendants = try XCTUnwrap(c.descendants, label)
            // The later reads come from the engine's recorded rows; each records that it ran, so
            // the core reads only where the engine read.
            var askedKinBound = false
            var askedRemote = false
            var datesAsked: [String] = []
            let rules = try c.survivorship.map(survivorship)
            let reads = Settle.Reads(
                survivorship: { rules },
                personDates: { id in
                    datesAsked.append(id)
                    let calls = c.personDates
                    guard datesAsked.count <= calls.count, calls[datesAsked.count - 1].id == id else {
                        throw CocoaError(.coderValueNotFound)
                    }
                    let row = calls[datesAsked.count - 1].row
                    return PersonDates(
                        bornTo: try self.date(row.bornTo), diedFrom: try self.date(row.diedFrom),
                        aliveOn: try self.date(row.aliveOn))
                },
                kinOverBound: {
                    askedKinBound = true
                    return try XCTUnwrap(c.kinOverBound, "\(label): the core asked kin_over_bound, the engine did not")
                },
                remoteKin: {
                    askedRemote = true
                    return try XCTUnwrap(c.remoteKin, "\(label): the core read remote_kin, the engine did not").map {
                        RemoteKin(
                            id: $0.id, name: $0.name, status: $0.status, up: $0.upPath, down: $0.downPath,
                            birthUnrecorded: $0.birthUnrecorded)
                    }
                },
                quote: { id in
                    let row = try XCTUnwrap(
                        c.quotes.first { $0.era == found.id && $0.id == id }, "\(label): no quotes_cited row for \(id)")
                    return QuoteText(cite: row.cite, text: row.text, url: row.url)
                })
            outcome = try Settle.plan(
                context: ctx, era: found, spouses: try spouses.map(kin),
                descendants: try descendants.map(kin), development: c.development, reads: reads)
            XCTAssertEqual(askedKinBound, c.kinOverBound != nil, "\(label): kin_over_bound asked where the engine asks it")
            XCTAssertEqual(askedRemote, c.remoteKin != nil, "\(label): remote_kin read where the engine reads it")
            XCTAssertEqual(datesAsked, c.personDates.map(\.id), "\(label): person_dates asked where the engine asks it")
        }

        switch outcome {
        case .ok(let plan):
            let written = try XCTUnwrap(c.written, "\(label): the core planned, the engine refused \(c.refused ?? [])")
            XCTAssertEqual(plan.shares.map(share), written, "\(label): shares")
            for s in plan.shares {
                XCTAssertTrue(s.share.fitsInt64, "\(label): a planned share must fit 64 bits")
            }
            if let settled = c.settled {
                XCTAssertEqual(plan.shares.map(share), settled.shares.map(\.row), "\(label): settled shares")
                XCTAssertEqual(plan.eraID, settled.eraId, label)
                XCTAssertEqual(plan.assumptions, settled.assumptions, "\(label): assumptions")
                XCTAssertEqual(plan.personChecked, settled.personChecked, label)
                return []
            }
            // The engine refused after writing (its sum or chain check, in Cypher): the
            // core's part, the planned shares, still had to match.
            return try XCTUnwrap(c.refused, label).map(\.code)
        case .refused(let reasons):
            XCTAssertNil(c.written, "\(label): the engine wrote shares, the core refused \(reasons)")
            let expected = try XCTUnwrap(c.refused, "\(label): the engine settled, the core refused \(reasons)")
            XCTAssertEqual(reasons.map(\.code), expected.map(\.code), "\(label): codes")
            XCTAssertEqual(reasons.map(\.message), expected.map(\.message), "\(label): messages")
            return reasons.map(\.code)
        }
    }

    // MARK: - Deaths

    func testTheCourtFamilySharesEqualTheEngine() throws {
        let committed = try vectors().deaths.filter(\.committed)
        XCTAssertFalse(committed.isEmpty, "no committed family in the vectors")
        var settled = 0
        for family in committed {
            for c in family.deaths {
                try check(c, in: family.family)
                if c.settled != nil { settled += 1 }
            }
        }
        XCTAssertGreaterThan(settled, 0, "the court family settled no death")
    }

    func testEveryDeathMatchesTheEngine() throws {
        let v = try vectors()
        var compared = 0
        var codes = Set<String>()
        var expectedCodes = Set<String>()
        for family in v.deaths {
            for c in family.deaths {
                codes.formUnion(try check(c, in: family.family))
                expectedCodes.formUnion((c.refused ?? []).map(\.code))
                compared += 1
            }
        }
        XCTAssertEqual(compared, v.deaths.map(\.deaths.count).reduce(0, +))
        XCTAssertEqual(codes, expectedCodes, "every refusal code in the vectors was compared")
        XCTAssertTrue(codes.contains(Settle.outOfRange), "the vectors reach a share past 64 bits")
    }

    /// The sentences the worksheet shows beside each share of a family a person entered (the
    /// web's childLineAssumptions): each share's line is Python's line for that heir, link for
    /// link, and the links on every share's line, each once, give the engine's own child-link
    /// assumptions, word for word. Two people can share a name, so the links are compared by id.
    func testTheChildLineSentencesAreTheEngines() throws {
        var withLinks = 0
        var deep = 0
        for family in try vectors().deaths {
            for c in family.deaths {
                guard let settled = c.settled, let kin = c.descendants else { continue }
                let links = kin.compactMap { row in row.parent.map { Settle.ChildLink(child: row.id, parent: $0) } }
                var names = Dictionary(kin.map { ($0.id, $0.name) }, uniquingKeysWith: { first, _ in first })
                names[c.decedent] = c.context.name
                var line: [Settle.ChildLink] = []
                for s in settled.shares {
                    let label = "\(family.family)/\(c.decedent)/\(s.heir)"
                    let python = s.line.map { Settle.ChildLink(child: $0.child, parent: $0.parent) }
                    XCTAssertEqual(Settle.childLinks(from: c.decedent, to: s.heir, links: links), python, label)
                    XCTAssertEqual(
                        Settle.childLine(from: c.decedent, to: s.heir, links: links, names: names),
                        python.map { Settle.linkAssumption(child: names[$0.child]!, parent: names[$0.parent]!) },
                        label)
                    for link in python where !line.contains(link) { line.append(link) }
                    if python.count >= 2 { deep += 1 }
                }
                let lines = line.map { Settle.linkAssumption(child: names[$0.child]!, parent: names[$0.parent]!) }
                let engine = settled.assumptions.filter { $0.contains(" is treated as a birth child able to inherit from ") }
                XCTAssertEqual(lines.sorted(), engine.sorted(), "\(family.family)/\(c.decedent)")
                if !engine.isEmpty { withLinks += 1 }
            }
        }
        XCTAssertGreaterThan(withLinks, 5, "few settled deaths pass through a child link")
        XCTAssertGreaterThan(deep, 100, "few shares pass through two links or more")
    }

    /// One line, written out: a grandchild's share passes through two links, top first.
    func testAChildLineReadsFromTheDecedentDown() {
        let links = [Settle.ChildLink(child: "c2", parent: "x"), Settle.ChildLink(child: "g1", parent: "c2")]
        let names = ["x": "decedent", "c2": "child 2", "g1": "grandchild 1"]
        XCTAssertEqual(
            Settle.childLine(from: "x", to: "g1", links: links, names: names),
            [
                Settle.linkAssumption(child: "child 2", parent: "decedent"),
                Settle.linkAssumption(child: "grandchild 1", parent: "child 2"),
            ])
        XCTAssertEqual(Settle.childLine(from: "x", to: "s", links: links, names: names), [])
        XCTAssertEqual(Settle.childLine(from: "x", to: "x", links: links, names: names), [])
    }

    /// The engine orders death_context: eras by start, each era's quotes by id. The core keeps
    /// the order it is given, so the vectors must carry it as the store returned it.
    func testDeathContextArrivesInStoreOrder() throws {
        var eras = 0
        for family in try vectors().deaths {
            for c in family.deaths {
                let starts = c.eras.map(\.start)
                XCTAssertEqual(starts, starts.sorted(), "\(family.family)/\(c.decedent): era order")
                for era in c.eras {
                    let ids = era.quoteIds.map { Array($0.unicodeScalars.map(\.value)) }
                    XCTAssertEqual(
                        ids, ids.sorted { $0.lexicographicallyPrecedes($1) },
                        "\(family.family)/\(c.decedent): quotes of \(era.id)")
                    eras += 1
                }
            }
        }
        XCTAssertGreaterThan(eras, 0, "no era was checked")
    }

    func testTheDescentBoundIsReachedAndRefusedPastIt() throws {
        var over = 0
        var deepest = 0
        for family in try vectors().deaths {
            for c in family.deaths {
                if c.descentOverBound == true { over += 1 }
                deepest = max(deepest, (c.descendants ?? []).compactMap(\.depth).max() ?? 0)
            }
        }
        XCTAssertGreaterThan(over, 0, "no vector is past the descent bound")
        XCTAssertEqual(deepest, Settle.descentBound, "a vector reads descendants at the bound")
    }

    func testInt64MaxIsTheEngines() throws {
        XCTAssertEqual(try vectors().int64Max, String(Int64.max))
    }

    // MARK: - Rationals

    private func rational(_ f: Fraction) throws -> Rational {
        try Rational(wireNum: f.num, wireDen: f.den)
    }

    private func assertSame(_ r: Rational, _ f: Fraction, _ what: String) {
        XCTAssertEqual(String(r.num), f.num, what)
        XCTAssertEqual(String(r.den), f.den, what)
    }

    func testArithmeticEqualsPythonFractions() throws {
        let ops = try vectors().rationals.operations
        XCTAssertFalse(ops.isEmpty)
        for (i, op) in ops.enumerated() {
            let a = try rational(op.a)
            let b = try rational(op.b)
            assertSame(a + b, op.sum, "#\(i) sum")
            assertSame(a - b, op.difference, "#\(i) difference")
            assertSame(a * b, op.product, "#\(i) product")
            assertSame(a.divided(by: op.k), op.aOverK, "#\(i) a/k")
            assertSame(Rational.reciprocal(op.k + 1), op.reciprocalKPlus1, "#\(i) 1/(k+1)")
            assertSame(max(a, b), op.max, "#\(i) max")
            XCTAssertEqual(a < b ? -1 : (a == b ? 0 : 1), op.compare, "#\(i) compare")
            XCTAssertEqual(a.fitsInt64, op.aFits, "#\(i) a fits")
            XCTAssertEqual(b.fitsInt64, op.bFits, "#\(i) b fits")
            XCTAssertEqual((a + b).fitsInt64, op.sumFits, "#\(i) sum fits")
            XCTAssertEqual(a.int64Parts != nil, op.aFits && a.num >= BigInt(Int64.min), "#\(i) parts")
        }
    }

    func testFractionsAreKeptInLowestTerms() throws {
        let cases = try vectors().rationals.unreduced
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            assertSame(try Rational(wireNum: c.num, wireDen: c.den), c.reduced, "\(c.num)/\(c.den)")
        }
    }

    func testWireIntegersParseExactlyAsTheEngineDoes() throws {
        let cases = try vectors().rationals.wireInt
        XCTAssertTrue(cases.contains { $0.value == nil }, "the vectors hold refused texts")
        XCTAssertTrue(cases.contains { $0.value != nil }, "the vectors hold accepted texts")
        for c in cases {
            if let value = c.value {
                XCTAssertEqual(String(try Rational.wireInteger(c.text)), value, c.text.debugDescription)
            } else {
                XCTAssertThrowsError(try Rational.wireInteger(c.text), c.text.debugDescription) { error in
                    XCTAssertEqual(error as? Rational.Failure, .notAnInteger(c.text))
                }
            }
        }
    }

    /// The sum check reads its digit strings as the engine's wire_int does, then asks for
    /// exactly (1, 1): every wire case the engine parsed is 1 only where the engine read 1.
    func testTheSumCheckIsExactlyOneOverOne() throws {
        let cases = try vectors().rationals.wireInt
        var parsed = 0
        for c in cases {
            guard let value = c.value else {
                XCTAssertThrowsError(try Settle.sumIsOne(num: c.text, den: "1"), c.text)
                continue
            }
            parsed += 1
            XCTAssertEqual(try Settle.sumIsOne(num: c.text, den: "1"), value == "1", c.text)
            XCTAssertEqual(try Settle.sumIsOne(num: "1", den: c.text), value == "1", c.text)
        }
        XCTAssertGreaterThan(parsed, 0)
        for c in cases {
            if let value = c.value {
                XCTAssertEqual(try Rational.wireText(c.text), value, c.text)
            } else {
                XCTAssertThrowsError(try Rational.wireText(c.text), c.text)
            }
        }
        XCTAssertFalse(try Settle.sumIsOne(num: "2", den: "2"))
        XCTAssertTrue(try Settle.sumIsOne(num: "1", den: "1"))
    }

    func testAZeroDenominatorIsRefusedNotACrash() {
        XCTAssertThrowsError(try Rational(wireNum: "1", wireDen: "0")) { error in
            XCTAssertEqual(error as? Rational.Failure, .zeroDenominator)
        }
    }

    /// The drawing ratio: exact for small shares, finite for parts far past a Double's range,
    /// and 0 for a negative part.
    func testTheDrawingRatioStaysFinite() throws {
        XCTAssertEqual(try Rational(5, 8).ratio, 0.625)
        XCTAssertEqual(try Rational(1, 40).ratio, 0.025)
        let huge = BigInt(1) << 2000
        // 2^2000 + 1 and 3 * 2^2000 share no factor, so the parts stay past a Double's range.
        let r = try Rational(huge + 1, huge * 3)
        XCTAssertGreaterThan(r.den.bitWidth, 2000)
        XCTAssertEqual(r.ratio, 1.0 / 3.0, accuracy: 1e-12)
        XCTAssertEqual(try Rational(-1, 2).ratio, 0)
    }
}
