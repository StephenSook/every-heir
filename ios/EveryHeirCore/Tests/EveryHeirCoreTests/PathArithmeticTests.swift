import XCTest

@testable import EveryHeirCore

/// A line of descent written out step by step, case for case with web/src/ui/path-text.test.ts:
/// the phones and the page show the same arithmetic for the same line.
final class PathArithmeticTests: XCTestCase {
    private func share(_ num: Int, _ den: Int) throws -> Rational { try Rational(num, den) }

    func testWritesJCReedsSecondLineIn1920AsTheWebDoes() throws {
        let line = PathArithmetic(
            initial: try share(1, 1),
            transfers: [("J. J. Reed", try share(1, 2)), ("Rachel Norman Reed", try share(1, 4))])
        XCTAssertEqual(line.transfers(), ["× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"])
        XCTAssertEqual(line.equation(), "1/1 × 1/2 × 1/4 = 1/8")
        XCTAssertEqual(line.product, try share(1, 8))
    }

    func testTheRunningShareIsReducedBeforeTheNextStep() throws {
        let line = PathArithmetic(initial: try share(1, 3), transfers: [("A", try share(3, 4)), ("B", try share(1, 2))])
        XCTAssertEqual(line.transfers(), ["× 3/4 of A's 1/3", "× 1/2 of B's 1/4"])
        XCTAssertEqual(line.equation(), "1/3 × 3/4 × 1/2 = 1/8")
    }

    func testAnOriginalHoldingIsItsOwnProduct() throws {
        let line = PathArithmetic(initial: try share(1, 2), transfers: [])
        XCTAssertEqual(line.transfers(), [])
        XCTAssertEqual(line.equation(), "1/2 = 1/2")
    }

    func testLinesAddUpToTheOwnersShare() throws {
        XCTAssertEqual(PathArithmetic.sum([try share(1, 2), try share(1, 8)], total: try share(5, 8)), "1/2 + 1/8 = 5/8")
    }

    func testSpokenWordsReplaceTheSymbols() throws {
        let say: (Rational) -> String = { "\($0.num) over \($0.den)" }
        let line = PathArithmetic(initial: try share(1, 1), transfers: [("J. J. Reed", try share(1, 2))])
        XCTAssertEqual(line.transfers(say: say, times: "times"), ["times 1 over 2 of J. J. Reed's 1 over 1"])
        XCTAssertEqual(line.equation(say: say, times: "times", equals: "equals"), "1 over 1 times 1 over 2 equals 1 over 2")
        XCTAssertEqual(
            PathArithmetic.sum(
                [try share(1, 2), try share(1, 8)], total: try share(5, 8), say: say, plus: "plus", equals: "equals"),
            "1 over 2 plus 1 over 8 equals 5 over 8")
    }
}
