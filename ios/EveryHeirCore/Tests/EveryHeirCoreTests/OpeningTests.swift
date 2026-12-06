import Foundation
import XCTest

@testable import EveryHeirCore

/// The two page rules in vectors/opening-and-status.json, which the web and the Android core
/// read too: the death an entered family opens on, and when an owner is living on record.
final class OpeningTests: XCTestCase {
    struct Shared: Decodable {
        struct Death: Decodable {
            let person: String
            let died_from: String
            let died_to: String
            let settled: Bool
        }
        struct OpeningCase: Decodable {
            let id: String
            let holder: String
            let deaths: [Death]
            let opens_on: String
            let opens_after: String
        }
        struct LivingCase: Decodable {
            let id: String
            let as_of: String
            let alive_on: String?
            let born_to: String?
            let living_on_record: Bool
        }
        struct Section<Case: Decodable>: Decodable {
            let cases: [Case]
        }
        let opening: Section<OpeningCase>
        let living_on_record: Section<LivingCase>
    }

    /// The repo root holds ios/EveryHeirCore/Tests/EveryHeirCoreTests, this file's folder.
    private static let sharedURL = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent()
        .deletingLastPathComponent()
        .deletingLastPathComponent()
        .deletingLastPathComponent()
        .deletingLastPathComponent()
        .appendingPathComponent("vectors/opening-and-status.json")

    private func shared() throws -> Shared {
        try JSONDecoder().decode(Shared.self, from: Data(contentsOf: Self.sharedURL))
    }

    private func day(_ text: String) throws -> CivilDate {
        try XCTUnwrap(CivilDate(iso: text), "not a date: \(text)")
    }

    func testEveryOpeningCaseOpensOnTheSharedDeath() throws {
        let cases = try shared().opening.cases
        XCTAssertEqual(cases.count, 8)
        for item in cases {
            let deaths = try item.deaths.map {
                Opening.Death(person: $0.person, diedTo: try day($0.died_to), settled: $0.settled)
            }
            let index = try XCTUnwrap(Opening.index(deaths, holders: [item.holder]), item.id)
            XCTAssertEqual(item.deaths[index].person, item.opens_after, item.id)
            XCTAssertEqual(item.deaths[index].died_to, item.opens_on, item.id)
        }
    }

    func testNoDeathsOpensOnNothing() {
        XCTAssertNil(Opening.index([], holders: ["first-holder"]))
    }

    /// With no settled death and no holder among the deaths, the first death is shown, as before.
    func testNoSettledDeathAndNoHolderShowsTheFirst() throws {
        let deaths = [
            Opening.Death(person: "son", diedTo: try day("1940-02-01"), settled: false),
            Opening.Death(person: "daughter", diedTo: try day("1950-02-01"), settled: false),
        ]
        XCTAssertEqual(Opening.index(deaths, holders: ["first-holder"]), 0)
    }

    func testEveryLivingCaseMatchesTheSharedAnswer() throws {
        let cases = try shared().living_on_record.cases
        XCTAssertEqual(cases.count, 10)
        for item in cases {
            let living = Opening.livingOnRecord(
                aliveOn: try item.alive_on.map(day), bornTo: try item.born_to.map(day), asOf: try day(item.as_of))
            XCTAssertEqual(living, item.living_on_record, item.id)
        }
    }

    func testNoDateIsNeverLivingOnRecord() throws {
        XCTAssertFalse(Opening.livingOnRecord(aliveOn: try day("1923-01-27"), bornTo: nil, asOf: nil))
    }
}
