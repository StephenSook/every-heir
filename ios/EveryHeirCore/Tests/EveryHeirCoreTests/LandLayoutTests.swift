import BigInt
import Foundation
import XCTest

@testable import EveryHeirCore

/// The land bar's layout and labels, case for case with web/src/ui/landbar.test.ts, so the
/// phones and the page draw the same segments and the same labels from the same rows.
final class LandLayoutTests: XCTestCase {
    private typealias Row = LandLayout.Row

    /// The web test's measure: 7.2 points a character.
    private let measure: (String) -> Double = { Double($0.count) * 7.2 }

    private static let repo = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent()

    private struct Export: Decodable {
        struct Person: Decodable { let id: String; let name: String }
        struct Facts: Decodable { let people: [Person] }
        struct Holding: Decodable { let owner: String; let num: String; let den: String }
        let facts: Facts
        let expected: [String: [Holding]]
    }

    private func holding(_ owner: String, _ num: BigInt, _ den: BigInt) -> Row {
        Row(owner: owner, num: num, den: den)
    }

    private func kinds(_ bar: LandLayout.Bar) -> [String] {
        bar.segments.map { segment in
            switch segment {
            case .owner(let slice): "owner \(slice.weight)"
            case .tail(let weight, _): "tail \(weight)"
            case .unrecorded(let weight): "unrecorded \(weight)"
            }
        }
    }

    func testWidthsAreExactProportions() throws {
        let rows = [holding("first", 1, 3), holding("second", 1, 2), holding("third", 1, 6)]
        let bar = try LandLayout.layout(rows, width: 600)
        XCTAssertEqual(bar.segments.map(\.weight), [2, 3, 1])
        XCTAssertEqual(bar.segments.reduce(BigInt(0)) { $0 + $1.weight }, bar.denominator)
        for (index, segment) in bar.segments.enumerated() {
            XCTAssertEqual(segment.weight * rows[index].den, bar.denominator * rows[index].num)
        }
    }

    func testTailFoldsUnder3Points() throws {
        let rows = [
            holding("large", 994, 1000), holding("at-cutoff", 3, 1000),
            holding("under-cutoff", 2, 1000), holding("smallest", 1, 1000),
        ]
        let bar = try LandLayout.layout(rows, width: 1000)
        XCTAssertEqual(kinds(bar), ["owner 994", "owner 3", "tail 3"])
        guard case .tail(_, let members) = bar.segments.last else { return XCTFail("no tail") }
        XCTAssertEqual(members.map(\.row.owner), ["under-cutoff", "smallest"])
        let wide = try LandLayout.layout(rows, width: 3000)
        XCTAssertFalse(wide.segments.contains { if case .tail = $0 { true } else { false } })
    }

    func testUnrecordedLandAndA19DigitFractionKeepTheirWidths() throws {
        let den = BigInt(Int.max)  // 9223372036854775807, 19 digits
        let bar = try LandLayout.layout([holding("tiny", 1, den)], width: 1000)
        XCTAssertEqual(bar.denominator, den)
        XCTAssertEqual(kinds(bar), ["tail 1", "unrecorded \(den - 1)"])
    }

    func testLandBarLabelsFoldEqualSmallShares() throws {
        let url = Self.repo.appendingPathComponent("data/export/reed-v-norman.json")
        let reed = try JSONDecoder().decode(Export.self, from: Data(contentsOf: url))
        let held = try XCTUnwrap(reed.expected["1920-12-31"])
        let rows = LandLayout.ordered(held.map { holding($0.owner, BigInt($0.num)!, BigInt($0.den)!) })
        let names = Dictionary(uniqueKeysWithValues: reed.facts.people.map { ($0.id, $0.name) })
        for width in [1392.0, 342.0] {
            let labels = LandLayout.labels(
                try LandLayout.layout(rows, width: width), names: names, width: width, measure: measure)
            XCTAssertEqual(labels.first { $0.owners.contains("jc-reed") }?.text, "J. C. Reed 5/8", "\(width)")
            let small = rows.filter { $0.num == 1 && $0.den == 40 }.map(\.owner)
            let folded = labels.filter { $0.owners.contains(where: small.contains) }
            XCTAssertEqual(folded.map(\.text), ["5 × 1/40"], "\(width)")
            XCTAssertEqual(folded.map(\.owners), [small], "\(width)")
            XCTAssertEqual(labels.flatMap(\.owners), rows.map(\.owner))
            for (index, label) in labels.enumerated() {
                XCTAssertGreaterThanOrEqual(label.left, index > 0 ? labels[index - 1].right : 0)
                XCTAssertLessThanOrEqual(label.right, width)
                XCTAssertGreaterThanOrEqual(label.right - label.left, measure(label.text))
            }
        }
    }

    func testANarrowRunIncludesEveryMemberOfTheTail() throws {
        let rows = [
            holding("large", 994, 1000), holding("edge", 3, 1000),
            holding("tiny", 2, 1000), holding("smallest", 1, 1000),
        ]
        let width = 1000.0
        let labels = LandLayout.labels(
            try LandLayout.layout(rows, width: width), names: [:], width: width, measure: measure)
        XCTAssertEqual(labels.map(\.text), ["large 994/1000", "3 small shares"])
        XCTAssertEqual(labels[1].owners, ["edge", "tiny", "smallest"])
        XCTAssertEqual(labels[1].start, 994)
        XCTAssertEqual(labels[1].end, width)
        XCTAssertGreaterThanOrEqual(labels[1].left, labels[0].right)
        XCTAssertLessThanOrEqual(labels[1].right, width)
    }

    func testPatternsCycleOverOwnersAndTheTailSharesOne() throws {
        let rows = [
            holding("a", 400, 1000), holding("b", 300, 1000), holding("c", 200, 1000),
            holding("d", 98, 1000), holding("e", 1, 1000),
        ]
        let bar = try LandLayout.layout(rows, width: 1000)
        let patterns = LandLayout.patterns(bar)
        XCTAssertEqual(
            ["a", "b", "c", "d", "e"].map { patterns[$0]?.rawValue },
            ["0", "1", "2", "0", "tail"])
        XCTAssertEqual(LandLayout.pattern(bar.segments.last!, index: bar.segments.count - 1), .unrecorded)
    }

    func testSpansMeetEndToEndAndTheLastEndsAtTheWidth() throws {
        let rows = try [
            Row(owner: "a", wireNum: "1", wireDen: "3"), Row(owner: "b", wireNum: "1", wireDen: "2"),
            Row(owner: "c", wireNum: "1", wireDen: "1000"),
        ]
        let bar = try LandLayout.layout(rows, width: 390)
        let spans = LandLayout.spans(bar, width: 390)
        XCTAssertEqual(spans.count, bar.segments.count)
        XCTAssertEqual(spans.first?.lowerBound, 0)
        XCTAssertEqual(spans.last?.upperBound, 390)
        for (left, right) in zip(spans, spans.dropFirst()) { XCTAssertEqual(left.upperBound, right.lowerBound) }
        XCTAssertEqual(spans[0].upperBound, 130, accuracy: 1e-6)
        XCTAssertThrowsError(try Row(owner: "x", wireNum: "+1", wireDen: "2"))
    }

    func testOrderedPutsTheLargestShareFirstAndKeepsTies() {
        let rows = [holding("x", 1, 8), holding("y", 5, 8), holding("z", 1, 8)]
        XCTAssertEqual(LandLayout.ordered(rows).map(\.owner), ["y", "x", "z"])
    }
}
