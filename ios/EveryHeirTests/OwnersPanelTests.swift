import Relate
import XCTest

@testable import EveryHeir

/// The owner panel's choice of what to show. Relate's `@LiveQuery` keeps the rows it read last
/// while a changed query (another date, or another family's store) runs its first read, so rows
/// held while loading belong to the query before and must not be shown.
final class OwnersPanelTests: XCTestCase {
    private struct Broken: Error {}

    func testRowsHeldWhileANewQueryLoadsAreNotShown() {
        XCTAssertEqual(OwnersPanel.shown(.loading, rows: 3), .loading)
        XCTAssertEqual(OwnersPanel.shown(.loading, rows: 0), .loading)
    }

    func testLiveRowsAndAFailureShowAsTheyAre() {
        XCTAssertEqual(OwnersPanel.shown(.live, rows: 3), .rows)
        XCTAssertEqual(OwnersPanel.shown(.live, rows: 0), .none)
        XCTAssertEqual(OwnersPanel.shown(.failed(Broken()), rows: 3), .failed)
    }
}
