import EveryHeirCore
import XCTest

@testable import EveryHeir

/// The land bar's plan in the app: the owner rows the `holdings` statement returns, measured in
/// the rail's own face at a phone's width.
final class LandBarPlanTests: XCTestCase {
    private func row(_ owner: String, _ name: String, _ num: String, _ den: String) -> OwnerRow {
        OwnerRow(owner: owner, name: name, num: num, den: den, paths: 1, died_unsettled: false)
    }

    /// Reed v. Norman on 1920-12-31, in the statement's order (by owner id).
    private var reed: [OwnerRow] {
        [
            row("dj-norman", "a son of Rachel Norman Reed by her first marriage", "1", "8"),
            row("grandchild-1", "Pranthia Robinson", "1", "40"),
            row("grandchild-2", "Fannie Middleton", "1", "40"),
            row("grandchild-3", "Ruth Davis", "1", "40"),
            row("grandchild-4", "Roland Reed", "1", "40"),
            row("grandchild-5", "Norman Reed", "1", "40"),
            row("jb-norman", "J. B. Norman", "1", "8"),
            row("jc-reed", "J. C. Reed", "5", "8"),
        ]
    }

    func testThePhoneRailNamesTheLargestShareAndFoldsTheEqualSmallOnes() {
        let width = 371.0
        let plan = LandBarPlan(owners: reed, width: width)
        XCTAssertEqual(plan.labels.map(\.text), ["J. C. Reed 5/8", "1/8", "1/8", "5 × 1/40"])
        XCTAssertEqual(plan.labels.flatMap(\.owners).first, "jc-reed")
        for (left, right) in zip(plan.labels, plan.labels.dropFirst()) {
            XCTAssertLessThanOrEqual(left.right, right.left)
        }
        XCTAssertLessThanOrEqual(plan.labels.last?.right ?? .infinity, width)
        XCTAssertEqual(Set(plan.patterns.keys), Set(reed.map(\.owner)))
        XCTAssertEqual(plan.patterns["jc-reed"], .diagonal)
        XCTAssertEqual(plan.patterns["dj-norman"], .dots)
        XCTAssertEqual(plan.patterns["jb-norman"], .stripes)
    }

    /// A tap at the middle of each segment opens that segment's owner; the folded block of small
    /// shares and a tap off the bar open none (web #82's clickable bar).
    func testATapOpensTheOwnerUnderItAndTheFoldedBlockOpensNone() throws {
        let width = 371.0
        let plan = LandBarPlan(owners: reed, width: width)
        let bar = try XCTUnwrap(plan.bar)
        var opened: [String] = []
        var folded = 0
        for (segment, span) in zip(bar.segments, LandLayout.spans(bar, width: width)) {
            let found = plan.owner(at: (span.lowerBound + span.upperBound) / 2, width: width)
            switch segment {
            case .owner(let slice):
                XCTAssertEqual(found, slice.row.owner)
                if let found { opened.append(found) }
            case .tail, .unrecorded:
                XCTAssertNil(found)
                folded += 1
            }
        }
        // Each 1/40 is about 9 points wide at this width, so every owner draws alone.
        XCTAssertEqual(Set(opened), Set(reed.map(\.owner)))
        XCTAssertEqual(opened.first, "jc-reed")
        XCTAssertEqual(folded, 0)
        XCTAssertNil(plan.owner(at: -1, width: width))
        XCTAssertNil(plan.owner(at: width + 1, width: width))

        // Owners under 3 points fold into one block, which opens none.
        let tiny = [row("a", "A", "998", "1000"), row("b", "B", "1", "1000"), row("c", "C", "1", "1000")]
        let small = LandBarPlan(owners: tiny, width: width)
        let smallBar = try XCTUnwrap(small.bar)
        let spans = LandLayout.spans(smallBar, width: width)
        let tail = try XCTUnwrap(zip(smallBar.segments, spans).first { if case .tail = $0.0 { true } else { false } })
        XCTAssertNil(small.owner(at: (tail.1.lowerBound + tail.1.upperBound) / 2, width: width))
        XCTAssertEqual(small.owner(at: spans[0].lowerBound + 1, width: width), "a")
    }

    func testAShareTheEngineWouldRefuseDrawsNoBar() {
        var rows = reed
        rows[0] = row("dj-norman", "a son", "+1", "8")
        let plan = LandBarPlan(owners: rows, width: 371)
        XCTAssertNil(plan.bar)
        XCTAssertTrue(plan.labels.isEmpty)
        XCTAssertTrue(plan.patterns.isEmpty)
    }
}
