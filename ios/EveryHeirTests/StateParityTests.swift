import EveryHeirCore
import Foundation
import XCTest

@testable import EveryHeir

/// Every hand-worked state example in vectors/states.json, worked out by the phone, compared with
/// the engine's expected owners, shares, refusal codes and statute lines, as
/// web/src/engine/state-parity.test.ts compares the page's. The examples are invented family records
/// for testing the statutes (the file's own note says so), not evidence about any real family. A
/// missing or empty vector file fails the test; it never skips.
final class StateParityTests: XCTestCase {
    struct Example {
        let id: String
        let asOf: String
        let family: StateWorksheet.Family
        /// Each tract's owners ("num/den") and, where the vector names them, the quote id behind
        /// each share of the last listed death; or its one refusal code.
        let expected: [String: Expected]
        let lastDeath: String?
    }

    enum Expected: Equatable {
        case owners([String: String], quotes: [String: String]?)
        case refusal(String)
    }

    private func examples() throws -> [Example] {
        let folder = try XCTUnwrap(
            Bundle(for: StateVectorMarker.self).url(forResource: "vectors", withExtension: nil), "no vectors folder in the test bundle")
        let data = try Data(contentsOf: folder.appendingPathComponent("states.json"))
        let root = try XCTUnwrap(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        let rows = try XCTUnwrap(root["examples"] as? [[String: Any]], "vectors/states.json has no examples")
        return try rows.map { row in
            let id = try XCTUnwrap(row["id"] as? String)
            let family = try XCTUnwrap(row["family"] as? [String: Any], id)
            let expected = try XCTUnwrap(row["expected"] as? [String: [String: Any]], id)
            return Example(
                id: id, asOf: try XCTUnwrap(row["as_of"] as? String, id),
                family: try StateWorksheet.Family(vector: family),
                expected: try expected.mapValues { tract in
                    if let code = tract["refusal"] as? String { return .refusal(code) }
                    let owners = try XCTUnwrap(tract["owners"] as? [String: String], id)
                    return .owners(owners, quotes: tract["quote_ids"] as? [String: String])
                },
                lastDeath: (family["deaths"] as? [String])?.last)
        }
    }

    /// The tract as the vector states it, read from the phone's worksheet.
    private func actual(_ tract: StateWorksheet.Tract, lastDeath: String?, quotes: Bool) -> Expected {
        switch tract.result {
        case .stopped(let stop, _):
            return stop.codes.count == 1 ? .refusal(stop.codes[0]) : .refusal(stop.codes.joined(separator: "+"))
        case .owners(let owners, _, _):
            var shares: [String: String] = [:]
            var ids: [String: String] = [:]
            for owner in owners {
                shares[owner.id] = owner.share
                for step in owner.steps where step.from == lastDeath { ids[step.to] = step.quote }
            }
            return .owners(shares, quotes: quotes ? ids : nil)
        }
    }

    func testTheVectorsCoverEveryStateTheWorksheetSettles() throws {
        let all = try examples()
        XCTAssertGreaterThanOrEqual(all.count, 90, "vectors/states.json lost examples")
        let states = Set(all.flatMap { $0.family.holdings.map(\.state) })
        XCTAssertEqual(states.sorted(), StateWorksheet.states.map(\.code).sorted())
        // The picker's list agrees with the release gate on the bundled rules.
        XCTAssertEqual(StateWorksheet.offered(try StateWorksheet.rules()), ["GA", "FL", "NY", "NC", "SC", "TX", "VA", "AL"])
    }

    func testEveryStateVectorMatchesTheEngine() async throws {
        let all = try examples()
        XCTAssertFalse(all.isEmpty)
        var mismatches: [String] = []
        var checked = 0
        for example in all {
            let sheet = try await StateWorksheet.read(example.family, asOf: example.asOf)
            var got: [String: Expected] = [:]
            for tract in sheet.tracts {
                var quotes = false
                if case .owners(_, let named)? = example.expected[tract.id] { quotes = named != nil }
                got[tract.id] = actual(tract, lastDeath: example.lastDeath, quotes: quotes)
            }
            if got != example.expected {
                mismatches.append("\(example.id): expected \(example.expected), got \(got)")
            }
            checked += 1
        }
        XCTAssertEqual(checked, all.count)
        XCTAssertEqual(mismatches, [], "\(mismatches.count) of \(all.count) state vectors differ")
    }

    /// The method lines the engine adds to a settlement's assumptions, in the order it prints
    /// them, only on the date of a death that divides among descendants.
    func testTheMethodQuotesMatchTheEngine() async throws {
        let all = try examples()
        for (id, methods) in [
            ("tx-branch-representation", ["per-capita", "representation"]), ("sc-branch-representation", ["representation"]),
        ] {
            let example = try XCTUnwrap(all.first { $0.id == id })
            let sheet = try await StateWorksheet.read(example.family, asOf: example.asOf)
            guard case .owners(_, let shown, _) = try XCTUnwrap(sheet.tracts.first).result else {
                return XCTFail("\(id) did not settle")
            }
            XCTAssertEqual(shown.map { String($0.key.split(separator: "/").last!) }, methods, id)
            XCTAssertTrue(shown.allSatisfy { !$0.cite.isEmpty && !$0.text.isEmpty && $0.url.hasPrefix("https://") }, id)
            let before = try await StateWorksheet.read(example.family, asOf: "2025-12-31")
            guard case .owners(let owners, let none, _) = try XCTUnwrap(before.tracts.first).result else {
                return XCTFail("\(id) before the death")
            }
            XCTAssertEqual(owners.map(\.id), ["owner"], id)
            XCTAssertEqual(none, [], id)
        }
        let shared = try XCTUnwrap(all.first { $0.id == "ga-fl-shared-child" })
        let sheet = try await StateWorksheet.read(shared.family, asOf: shared.asOf)
        guard case .owners(let owners, let methods, _) = try XCTUnwrap(sheet.tracts.first { $0.state == "FL" }).result
        else { return XCTFail("the Florida tract did not settle") }
        XCTAssertEqual(owners.map(\.share), ["1/1"])
        XCTAssertEqual(methods, [])
    }

    /// Each share shows the statute line it rests on, word for word from the bundled rules.
    func testEachShareShowsItsStatuteLineFromTheBundledRules() async throws {
        let rules = try StateWorksheet.rules()
        let example = try XCTUnwrap(try examples().first { $0.id == "va-mixed-children" })
        let sheet = try await StateWorksheet.read(example.family, asOf: example.asOf)
        guard case .owners(let owners, _, _) = try XCTUnwrap(sheet.tracts.first).result else {
            return XCTFail("va-mixed-children did not settle")
        }
        let quotes = Dictionary(uniqueKeysWithValues: rules.eras("VA").flatMap(\.quotes).map { ($0.key, $0) })
        XCTAssertEqual(owners.count, 3)
        for owner in owners {
            let statute = try XCTUnwrap(owner.statutes.first, owner.id)
            let quote = try XCTUnwrap(quotes[statute.key], statute.key)
            XCTAssertEqual(statute.cite, quote.cite)
            XCTAssertEqual(statute.text, quote.readingText)
            XCTAssertEqual(statute.url, quote.url)
        }
    }

    /// A date before the record's earliest day is refused for the whole worksheet, as the page
    /// refuses it, and a stopped state names the death that stopped it.
    func testADateBeforeTheRecordIsRefusedAndAStopNamesTheDeath() async throws {
        let all = try examples()
        let example = try XCTUnwrap(all.first { $0.id == "ny-spouse-and-issue" })
        do {
            _ = try await StateWorksheet.read(example.family, asOf: "1800-01-01")
            XCTFail("a date before the record was accepted")
        } catch let refused as StateWorksheet.Refused {
            XCTAssertEqual(refused.kind, .beforeRecord)
            XCTAssertEqual(refused.message, "Use 1950-01-01 or a later date.")
        }
        let sheet = try await StateWorksheet.read(example.family, asOf: example.asOf)
        guard case .stopped(let stop, let entry) = try XCTUnwrap(sheet.tracts.first).result else {
            return XCTFail("ny-spouse-and-issue settled")
        }
        XCTAssertEqual(stop.codes, ["ny_estate_value_required"])
        XCTAssertFalse(entry)
        XCTAssertEqual(stop.about, example.family.people.first { $0.id == "owner" }?.name)
    }
}

private final class StateVectorMarker {}
