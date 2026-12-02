import Foundation
import Relate
import SwiftUI
import UIKit
import XCTest

@testable import EveryHeir

/// The N1 contract spike: what the phone app needs from Relate 1.5.0, asked on the Simulator.
///
/// This class opens the store folder Graph.new writes: the Reed v. Norman family settled by the
/// Python engine, carrying the ontology the engine applied and its preview opt-in, built by
/// ios/scripts/build_fixture_store.py into the folder named by EVERYHEIR_FIXTURE_DIR (xcodebuild
/// passes it as TEST_RUNNER_EVERYHEIR_FIXTURE_DIR), with the figures the engine read back from it
/// (court.json). ContractSpikeBundledTests runs every test again on the committed store the app
/// ships, data/every-heir.rl, after its SHA-256 check, against the engine's export for it. Every
/// statement here is a bundled one from cypher/.
class ContractSpikeTests: XCTestCase {
    /// The store this class opens; each test works on a private copy of it.
    class func storeURL() throws -> URL { try fixtureDir().appendingPathComponent("court") }

    /// The figures the engine reports for that store.
    class func figures() throws -> Fixture {
        let data = try Data(contentsOf: try fixtureDir().appendingPathComponent("court.json"))
        return try JSONDecoder().decode(Fixture.self, from: data)
    }

    struct Owner: Decodable, Equatable, Sendable {
        let owner: String
        let num: String
        let den: String
        let paths: Int
        let diedUnsettled: Bool
        enum CodingKeys: String, CodingKey {
            case owner, num, den, paths
            case diedUnsettled = "died_unsettled"
        }
    }

    struct Fixture: Decodable, Sendable {
        struct Holding: Decodable, Sendable {
            let asOf: String
            let owners: [Owner]
            enum CodingKeys: String, CodingKey {
                case asOf = "as_of"
                case owners
            }
        }
        struct Share: Decodable, Sendable {
            let heir: String
            let num: Int64
            let den: Int64
            let quote: String
        }
        struct Settlement: Decodable, Sendable {
            let x: String
            let rule: String
            let shares: [Share]
        }
        let tracts: [String]
        let owners: [String: Holding]
        let settlements: [Settlement]

        init(tracts: [String], owners: [String: Holding], settlements: [Settlement]) {
            self.tracts = tracts
            self.owners = owners
            self.settlements = settlements
        }

        /// The same figures from a family's export: "between" is its first as-of date (the end
        /// of the first settled death's range), "today" its last; settlements are its settled
        /// deaths in replay order.
        init(export: Export) throws {
            let dates = export.expected.keys.sorted()
            let tracts = export.facts.tracts.map(\.id).sorted()
            var owners: [String: Holding] = [:]
            for tract in tracts {
                for (label, date) in [("between", dates.first), ("today", dates.last)] {
                    let asOf = try XCTUnwrap(date, "\(export.family_id) has no settled death")
                    let rows = try XCTUnwrap(export.expected[asOf]).filter { $0.tract == tract }
                    owners["\(tract)@\(label)"] = Holding(
                        asOf: asOf,
                        owners: rows.map {
                            Owner(
                                owner: $0.owner, num: $0.num, den: $0.den, paths: $0.paths,
                                diedUnsettled: $0.died_unsettled)
                        })
                }
            }
            let settlements = try export.deaths.filter(\.settled).map { death in
                Settlement(
                    x: death.person, rule: try XCTUnwrap(death.era),
                    shares: try death.shares.map { share in
                        Share(
                            heir: share.heir, num: try XCTUnwrap(Int64(share.num)),
                            den: try XCTUnwrap(Int64(share.den)), quote: share.quote_id)
                    })
            }
            self.init(tracts: tracts, owners: owners, settlements: settlements)
        }

        func holding(_ label: String) throws -> Holding {
            let key = "\(try XCTUnwrap(tracts.first))@\(label)"
            return try XCTUnwrap(owners[key], "fixture has no \(key)")
        }
    }

    struct Settled: Decodable, Sendable {
        let settled: Bool
    }

    enum Spike: Error { case abort }

    // MARK: - Fixture

    private static func fixtureDir() throws -> URL {
        let dir = try XCTUnwrap(
            ProcessInfo.processInfo.environment["EVERYHEIR_FIXTURE_DIR"],
            "set TEST_RUNNER_EVERYHEIR_FIXTURE_DIR to the folder holding court and court.json")
        return URL(fileURLWithPath: dir)
    }

    func fixture() throws -> Fixture { try Self.figures() }

    /// A private copy of a store, so a test may write to it.
    func workingCopy(of source: URL) throws -> URL {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("spike-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: dir) }
        let copy = dir.appendingPathComponent(source.lastPathComponent)
        try FileManager.default.copyItem(at: source, to: copy)
        return copy
    }

    // MARK: - Bundled reads and writes

    private static func holdingsStatement(_ tract: String, _ asOf: String) throws -> Statement {
        try BundledCypher.statement(
            named: "holdings", ["tract": .string(tract), "as_of": .string(asOf)])
    }

    static func holdings(_ tx: Relate.Transaction, _ tract: String, _ asOf: String) throws -> [Owner] {
        try tx.run(holdingsStatement(tract, asOf)).decode(Owner.self)
    }

    private static func settled(_ tx: Relate.Transaction, _ x: String) throws -> Bool {
        let rows = try tx.run(BundledCypher.statement(named: "death_context", ["x": .string(x)]))
            .decode(Settled.self)
        guard rows.count == 1 else { throw Spike.abort }
        return rows[0].settled
    }

    private static func clearDerived(_ tx: Relate.Transaction) throws {
        try tx.run(BundledCypher.statement(named: "clear_derived"))
    }

    private static func writeShares(_ tx: Relate.Transaction, _ settlement: Fixture.Settlement) throws {
        let shares: [CypherValue] = settlement.shares.map { share in
            .map([
                "heir": .string(share.heir), "num": .int(share.num), "den": .int(share.den),
                "quote": .string(share.quote),
            ])
        }
        try tx.run(
            BundledCypher.statement(
                named: "write_shares",
                ["x": .string(settlement.x), "rule": .string(settlement.rule), "shares": .list(shares)]))
    }

    /// Every figure the spike compares: holdings at both dates and each death's settled flag.
    private struct Snapshot: Equatable, Sendable {
        let today: [Owner]
        let between: [Owner]
        let settled: [Bool]
    }

    private static func snapshot(_ tx: Relate.Transaction, _ fx: Fixture) throws -> Snapshot {
        let tract = fx.tracts[0]
        return Snapshot(
            today: try holdings(tx, tract, fx.holding("today").asOf),
            between: try holdings(tx, tract, fx.holding("between").asOf),
            settled: try fx.settlements.map { try settled(tx, $0.x) })
    }

    // MARK: - (a) a copied store opens writable

    func testACopiedStoreOpensWritableAndCommitsAWrite() async throws {
        let fx = try fixture()
        let db = try Database(path: try workingCopy(of: try Self.storeURL()).path)
        let before = try await db.read { tx in try Self.snapshot(tx, fx) }
        XCTAssertEqual(before.today, try fx.holding("today").owners)
        XCTAssertEqual(before.settled, fx.settlements.map { _ in true })

        try await db.write { tx in try Self.clearDerived(tx) }
        let after = try await db.read { tx in try Self.snapshot(tx, fx) }
        XCTAssertEqual(after.settled, fx.settlements.map { _ in false }, "the cleared store committed")
    }

    // MARK: - (b) a statement loaded from a bundled file runs, with parameters

    func testABundledStatementRunsWithParametersAtBothDates() async throws {
        let fx = try fixture()
        let db = try Database(readOnlyPath: try workingCopy(of: try Self.storeURL()).path)
        let tract = fx.tracts[0]
        let today = try fx.holding("today")
        let between = try fx.holding("between")
        let gotToday = try await db.read { tx in try Self.holdings(tx, tract, today.asOf) }
        let gotBetween = try await db.read { tx in try Self.holdings(tx, tract, between.asOf) }
        XCTAssertEqual(gotToday, today.owners)
        XCTAssertEqual(gotBetween, between.owners)
        XCTAssertNotEqual(today.owners, between.owners, "the two dates must differ for this to prove anything")
    }

    // MARK: - (d) delete and re-create edges in one write transaction, reads see the writes

    func testDeleteAndRecreateInOneTransactionSeesItsOwnWrites() async throws {
        let fx = try fixture()
        let db = try Database(path: try workingCopy(of: try Self.storeURL()).path)
        let expected = Snapshot(
            today: try fx.holding("today").owners, between: try fx.holding("between").owners,
            settled: fx.settlements.map { _ in true })

        let (cleared, rewritten) = try await db.write { tx in
            try Self.clearDerived(tx)
            let cleared = try Self.snapshot(tx, fx)
            for settlement in fx.settlements { try Self.writeShares(tx, settlement) }
            return (cleared, try Self.snapshot(tx, fx))
        }
        XCTAssertEqual(cleared.settled, fx.settlements.map { _ in false }, "the read saw the delete")
        XCTAssertNotEqual(cleared.today, expected.today, "the read saw the delete")
        XCTAssertEqual(rewritten, expected, "the read saw the re-created shares")

        let committed = try await db.read { tx in try Self.snapshot(tx, fx) }
        XCTAssertEqual(committed, expected)
    }

    // MARK: - (e) a throw inside the transaction leaves everything unchanged

    func testAThrowInsideTheWriteLeavesTheStoreUnchanged() async throws {
        let fx = try fixture()
        let db = try Database(path: try workingCopy(of: try Self.storeURL()).path)
        let before = try await db.read { tx in try Self.snapshot(tx, fx) }

        do {
            try await db.write { tx in
                try Self.clearDerived(tx)
                XCTAssertEqual(try Self.snapshot(tx, fx).settled, fx.settlements.map { _ in false })
                throw Spike.abort
            }
            XCTFail("the write should have thrown")
        } catch Spike.abort {}

        let after = try await db.read { tx in try Self.snapshot(tx, fx) }
        XCTAssertEqual(after, before)
    }

    // MARK: - (f) the store carries its ontology: it opens both ways and its constraints hold

    /// The bundled add_person statement, for a person with only an id and a name.
    private static func addPerson(id: String) throws -> Statement {
        try BundledCypher.statement(
            named: "add_person",
            [
                "id": .string(id), "name": .string("a second entry"), "born_from": .null,
                "born_to": .null, "died_from": .null, "died_to": .null, "alive_on": .null,
                "sex": .null, "spouse_election": .null,
            ])
    }

    func testTheStoreCarriesItsOntologyOpensBothWaysAndKeepsItsConstraints() async throws {
        let fx = try fixture()
        let tract = fx.tracts[0]
        let today = try fx.holding("today")
        let readOnly = try Database(readOnlyPath: try workingCopy(of: try Self.storeURL()).path)
        let viaReadOnly = try await readOnly.read { tx in try Self.holdings(tx, tract, today.asOf) }
        XCTAssertEqual(viaReadOnly, today.owners)

        let writable = try Database(path: try workingCopy(of: try Self.storeURL()).path)
        let rewritten = try await writable.write { tx in
            try Self.clearDerived(tx)
            for settlement in fx.settlements { try Self.writeShares(tx, settlement) }
            return try Self.holdings(tx, tract, today.asOf)
        }
        XCTAssertEqual(rewritten, today.owners)

        // The ontology's uniqueness constraint on a person's id is what refuses a second person
        // with an id already entered: the engine's duplicate_person. It must hold on the phone.
        let entered = try XCTUnwrap(fx.settlements.first?.x)
        do {
            try await writable.write { tx in try tx.run(Self.addPerson(id: entered)) }
            XCTFail("a second person with the id \(entered) was written")
        } catch RelateError.engine(let error) {
            XCTAssertEqual(error.code, EngineError.StatusCode.constraintValidationFailed, "\(error)")
        }
    }

    // MARK: - (c) @LiveQuery: bundled statement, parameters, re-run on as-of change and on commit

    @MainActor func testLiveQueryRunsTheBundledStatementAndRerunsOnAsOfAndOnCommit() async throws {
        let fx = try fixture()
        let db = try Database(path: try workingCopy(of: try Self.storeURL()).path)
        let tract = fx.tracts[0]
        let today = try fx.holding("today")
        let between = try fx.holding("between")

        let shown = Shown()
        let asOf = AsOf(today.asOf)
        let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 390, height: 844))
        window.rootViewController = UIHostingController(
            rootView: LiveHoldings(tract: tract, asOf: asOf, shown: shown).relateDatabase(db))
        window.makeKeyAndVisible()
        defer { window.isHidden = true }

        try await waitUntil("first read") { shown.values.last == today.owners }
        asOf.value = between.asOf
        try await waitUntil("re-read on the new as-of") { shown.values.last == between.owners }

        let reads = shown.values.count
        try await db.write { tx in try Self.clearDerived(tx) }
        try await waitUntil("re-read after the clearing commit") {
            shown.values.count > reads && shown.values.last != between.owners
        }
        try await db.write { tx in
            for settlement in fx.settlements { try Self.writeShares(tx, settlement) }
        }
        try await waitUntil("re-read after the re-settling commit") { shown.values.last == between.owners }
        XCTAssertTrue(shown.errors.isEmpty, "\(shown.errors)")
    }

    @MainActor private func waitUntil(
        _ what: String, timeout: TimeInterval = 10, _ done: () -> Bool
    ) async throws {
        let deadline = Date().addingTimeInterval(timeout)
        while !done() {
            if Date() > deadline {
                XCTFail("timed out waiting for: \(what)")
                throw Spike.abort
            }
            try await Task.sleep(nanoseconds: 20_000_000)
        }
    }
}

@MainActor private final class Shown {
    var values: [[ContractSpikeTests.Owner]] = []
    var errors: [String] = []
}

@MainActor private final class AsOf: ObservableObject {
    @Published var value: String
    init(_ value: String) { self.value = value }
}

private struct LiveHoldings: View {
    let tract: String
    @ObservedObject var asOf: AsOf
    let shown: Shown

    var body: some View {
        HoldingsRows(tract: tract, asOf: asOf.value, shown: shown)
    }
}

/// One live query of the bundled holdings statement, its parameters taken from the view.
private struct HoldingsRows: View {
    @LiveQuery private var rows: [ContractSpikeTests.Owner]
    let shown: Shown

    init(tract: String, asOf: String, shown: Shown) {
        _rows = LiveQuery(
            try BundledCypher.statement(
                named: "holdings", ["tract": .string(tract), "as_of": .string(asOf)]))
        self.shown = shown
    }

    var body: some View {
        let _ = shown.values.append(rows)
        let _ = $rows.error.map { shown.errors.append(String(describing: $0)) }
        Text("\(rows.count)")
    }
}

/// Every contract test again, on the committed store the app ships (data/every-heir.rl, one .rl
/// file made by `relate clone`), opened only after its SHA-256 matched data/MANIFEST.sha256, and
/// compared with the engine's export of the same family.
final class ContractSpikeBundledTests: ContractSpikeTests {
    override class func storeURL() throws -> URL { try BundledStore.verifiedURL() }
    override class func figures() throws -> Fixture {
        try Fixture(export: try Export.load("reed-v-norman"))
    }

    /// The first-launch check opens the bundled file where it is, read-only. That open reads it
    /// and leaves it the file the manifest pins.
    func testTheBundledStoreOpensReadOnlyWhereItIsAndStaysVerified() async throws {
        let fx = try fixture()
        let tract = fx.tracts[0]
        let today = try fx.holding("today")
        let db = try Database(readOnlyPath: try BundledStore.verifiedURL().path)
        let read = try await db.read { tx in try Self.holdings(tx, tract, today.asOf) }
        XCTAssertEqual(read, today.owners)
        XCTAssertNoThrow(try BundledStore.verifiedURL(), "the read-only open changed the file")
    }
}
