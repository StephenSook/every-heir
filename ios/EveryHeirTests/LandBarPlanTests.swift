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

    func testAShareTheEngineWouldRefuseDrawsNoBar() {
        var rows = reed
        rows[0] = row("dj-norman", "a son", "+1", "8")
        let plan = LandBarPlan(owners: rows, width: 371)
        XCTAssertNil(plan.bar)
        XCTAssertTrue(plan.labels.isEmpty)
        XCTAssertTrue(plan.patterns.isEmpty)
    }
}
