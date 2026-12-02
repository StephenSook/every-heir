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

    /// Each statement that walks CHILD_OF, with how many walks it has; every walk is 1 to the bound.
    /// guard_add_child walks for the cycle and twice for married_in_line; guard_add_marriage walks
    /// up from each side.
    func testTheDescendantReadsWalkTheBound() throws {
        let walksIn = ["descendants": 1, "baseline_descendants": 1, "guard_add_child": 3, "guard_add_marriage": 2]
        for (name, count) in walksIn {
            let bound = "1,\(Settle.descentBound)"
            XCTAssertEqual(walks(try statement(name)), Array(repeating: bound, count: count), name)
        }
    }

    func testTheOverBoundReadLooksOneStepPastIt() throws {
        XCTAssertEqual(walks(try statement("descent_over_bound")), ["\(Settle.descentBound + 1)"])
    }

    /// Every quantified PASSED_TO walk in a statement, as written between the braces.
    private func chains(_ text: String) -> [String] {
        let pattern = try! NSRegularExpression(pattern: #"PASSED_TO\]-*>?\{([0-9,]+)\}"#)
        let range = NSRange(text.startIndex..., in: text)
        return pattern.matches(in: text, range: range).compactMap {
            Range($0.range(at: 1), in: text).map { String(text[$0]) }
        }
    }

    /// Settle.chainBound must be the chain the holdings read follows, and chain_over_bound must
    /// look one step past it.
    func testTheChainBoundIsTheHoldingsWalk() throws {
        XCTAssertEqual(chains(try statement("holdings")), ["0,\(Settle.chainBound)"])
        XCTAssertEqual(chains(try statement("chain_over_bound")), ["\(Settle.chainBound + 1)"])
    }
}
