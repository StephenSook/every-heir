import Foundation
import XCTest

@testable import EveryHeirCore

/// Settle.descentBound must be the bound the shared Cypher walks. The statements are read from
/// the repo's cypher/ directory, the same files the app bundles byte for byte.
final class DescentBoundTests: XCTestCase {
    private static let cypherDir = URL(fileURLWithPath: #filePath)
        .deletingLastPathComponent()  // Tests/EveryHeirCoreTests
        .deletingLastPathComponent()  // Tests
        .deletingLastPathComponent()  // EveryHeirCore
        .deletingLastPathComponent()  // ios
        .deletingLastPathComponent()  // repo root
        .appendingPathComponent("cypher")

    private func statement(_ name: String) throws -> String {
        try String(contentsOf: Self.cypherDir.appendingPathComponent("\(name).cypher"), encoding: .utf8)
    }

    /// Every quantified CHILD_OF walk in a statement, as written between the braces.
    private func walks(_ text: String) -> [String] {
        let pattern = try! NSRegularExpression(pattern: #"CHILD_OF\]-*>?\{([0-9,]+)\}"#)
        let range = NSRange(text.startIndex..., in: text)
        return pattern.matches(in: text, range: range).compactMap {
            Range($0.range(at: 1), in: text).map { String(text[$0]) }
        }
    }

    func testTheDescendantReadsWalkTheBound() throws {
        for name in ["descendants", "baseline_descendants", "guard_add_child"] {
            XCTAssertEqual(walks(try statement(name)), ["1,\(Settle.descentBound)"], name)
        }
    }

    func testTheOverBoundReadLooksOneStepPastIt() throws {
        XCTAssertEqual(walks(try statement("descent_over_bound")), ["\(Settle.descentBound + 1)"])
    }
}
