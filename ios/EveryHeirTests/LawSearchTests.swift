import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

/// Search the law on the phone. The words sent and the quotes found are the engine's own for
/// every vector in vectors/search-terms.json (src/everyheir/search.py writes it), on the shipped
/// rules-only store, and each match carries its rule's dates and the reason it is not used, as
/// the web's ruleQuote gives them.
final class LawSearchTests: XCTestCase {
    private struct Vectors: Decodable {
        struct Found: Decodable, Equatable {
            let quote: String
            let era: String
        }
        struct Vector: Decodable {
            let text: String
            let sent: String?
            let found: [Found]
        }
        let vectors: [Vector]
    }

    private func vectors() throws -> [Vectors.Vector] {
        let url = try XCTUnwrap(
            Bundle(for: Self.self).url(forResource: "vectors", withExtension: nil),
            "the test bundle has no vectors folder"
        ).appendingPathComponent("search-terms.json")
        let all = try JSONDecoder().decode(Vectors.self, from: Data(contentsOf: url)).vectors
        XCTAssertEqual(all.count, 18)
        return all
    }

    private func shippedRules() throws -> Database {
        try Database(readOnlyPath: try BundledStore.verifiedURL(.rulesOnly).path)
    }

    /// The vectors a search got wrong: its words, or its quotes and their order.
    private func misses(
        _ vectors: [Vectors.Vector], _ results: [LawSearch.Result]
    ) -> [String] {
        zip(vectors, results).compactMap { vector, result in
            let found = result.found.map { Vectors.Found(quote: $0.quote, era: $0.era) }
            return result.sent == vector.sent && found == vector.found ? nil : vector.text
        }
    }

    func testTermsSendTheEngineWordsForEveryVector() throws {
        for vector in try vectors() {
            XCTAssertEqual(LawWords.terms(vector.text), vector.sent, vector.text)
        }
    }

    func testSearchFindsTheEngineQuotesForEveryVectorInOrder() async throws {
        let all = try vectors()
        let law = try await LawSearch.Library.read(try shippedRules())
        var results: [LawSearch.Result] = []
        for vector in all {
            results.append(try await law.search(vector.text))
        }
        XCTAssertEqual(misses(all, results), [])
        // Most vectors find something, so an empty search can't pass for a working one.
        XCTAssertGreaterThanOrEqual(results.filter { !$0.found.isEmpty }.count, 9)
    }

    func testAWrongQuoteOrOrderIsCaught() async throws {
        let all = try vectors()
        let law = try await LawSearch.Library.read(try shippedRules())
        let widow = try XCTUnwrap(all.firstIndex { $0.text == "widow" })
        var result = try await law.search(all[widow].text)
        XCTAssertEqual(misses([all[widow]], [result]), [])
        result.found.reverse()
        XCTAssertEqual(misses([all[widow]], [result]), ["widow"])
    }

    func testNoWordsSendsNoQuery() async throws {
        let law = try await LawSearch.Library.read(try shippedRules())
        for text in ["", "a", "+ -"] {
            let result = try await law.search(text)
            XCTAssertNil(result.sent, text)
            XCTAssertEqual(result.found, [], text)
        }
    }

    func testEachMatchCarriesItsQuoteRuleDatesAndWhyItIsUnused() async throws {
        let law = try await LawSearch.Library.read(try shippedRules())
        let found = try await law.search("widow").found
        let gap = try XCTUnwrap(found.first { $0.era == "ga-1968-gap" })
        XCTAssertEqual(gap.quote, "seymour-date")
        XCTAssertEqual(gap.from, CivilDate(year: 1968, month: 4, day: 8))
        XCTAssertEqual(gap.to, CivilDate(year: 1969, month: 7, day: 1))
        XCTAssertEqual(gap.unused, "rule_date_disputed")
        XCTAssertEqual(
            gap.covers,
            "For deaths on or after April 8, 1968 and before July 1, 1969. Not used to settle: rule_date_disputed")
        XCTAssertTrue(gap.text.contains("prior to July 1, 1969"), gap.text)
        XCTAssertFalse(gap.cite.isEmpty)
        XCTAssertTrue(gap.source.hasPrefix("https://"), gap.source)

        let law1969 = try XCTUnwrap(found.first { $0.era == "ga-1969-widow-takes" })
        XCTAssertEqual(law1969.from, CivilDate(year: 1969, month: 7, day: 1))
        XCTAssertEqual(law1969.to, CivilDate(year: 1982, month: 11, day: 1))
        XCTAssertNil(law1969.unused)
        XCTAssertEqual(law1969.covers, "For deaths on or after July 1, 1969 and before November 1, 1982")
    }

    func testTheUnusedReasonFollowsTheWebOrder() async throws {
        let law = try await LawSearch.Library.read(try shippedRules())
        // A gap's own code first, even though the gap era is not person checked.
        XCTAssertEqual(try law.rule("ga-1968-gap").unused, "rule_date_disputed")
        // Not verified.
        XCTAssertEqual(try law.rule("ga-before-1863").unused, "unverified_era")
        // Verified and person checked: used.
        XCTAssertNil(try law.rule("ga-ocga-53-2-1").unused)
        XCTAssertNil(try law.rule("ga-ocga-53-10-2").unused)
        XCTAssertThrowsError(try law.rule("no-such-rule"))
    }

    func testCoversReadsTheRuleBookFloorAndAnOpenEnd() throws {
        let floor = try XCTUnwrap(CivilDate(year: 1700, month: 1, day: 1))
        let end1863 = try XCTUnwrap(CivilDate(year: 1863, month: 1, day: 1))
        let start2022 = try XCTUnwrap(CivilDate(year: 2022, month: 7, day: 1))
        XCTAssertEqual(LawSearch.covers(from: floor, to: end1863, unused: nil), "For deaths before January 1, 1863")
        XCTAssertEqual(LawSearch.covers(from: start2022, to: nil, unused: nil), "For deaths on or after July 1, 2022")
        XCTAssertEqual(
            LawSearch.covers(from: floor, to: end1863, unused: "unverified_era"),
            "For deaths before January 1, 1863. Not used to settle: unverified_era")
    }

    func testTheStatusLineReadsAsTheWebs() {
        XCTAssertEqual(LawSearch.status(sent: nil, count: 0), "Type a word of two or more letters.")
        XCTAssertEqual(LawSearch.status(sent: "telephone", count: 0), "No match for telephone.")
        XCTAssertEqual(LawSearch.status(sent: "widow", count: 1), "1 match for widow.")
        XCTAssertEqual(LawSearch.status(sent: "widow", count: 2), "2 matches for widow.")
    }
}
