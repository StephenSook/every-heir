import XCTest

/// Search the law from the land screen: the words a person types, the status line the web shows,
/// and each match's dates, statute line and source.
@MainActor
final class LawSearchUITests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launch()
    }

    override func tearDownWithError() throws {
        app.terminate()
    }

    private func openSearch() {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "label CONTAINS[c] %@", "verified on this phone"), evaluatedWith: cell)
        waitForExpectations(timeout: 60)
        let open = app.buttons["search-the-law"]
        XCTAssertTrue(open.waitForExistence(timeout: 10))
        XCTAssertEqual(open.label, "Search the law")
        open.tap()
        XCTAssertTrue(app.staticTexts["Search the law"].waitForExistence(timeout: 10))
    }

    private func search(_ words: String) -> String {
        let field = app.textFields["law-words"]
        XCTAssertTrue(field.waitForExistence(timeout: 10))
        field.tap()
        if let old = field.value as? String, !old.isEmpty, old != field.placeholderValue {
            field.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: old.count))
        }
        if !words.isEmpty { field.typeText(words) }
        app.buttons["law-search"].tap()
        let status = app.staticTexts["law-status"]
        XCTAssertTrue(status.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "label != ''"), evaluatedWith: status)
        waitForExpectations(timeout: 30)
        return status.label
    }

    func testSearchShowsTheWebsStatusLineAndEachMatch() throws {
        openSearch()
        XCTAssertEqual(search("widow"), "2 matches for widow.")
        let matches = app.descendants(matching: .any).matching(identifier: "law-match")
        XCTAssertEqual(matches.count, 2)
        let covers = app.staticTexts.matching(identifier: "law-covers").allElementsBoundByIndex.map(\.label)
        XCTAssertTrue(
            covers.contains(
                "For deaths on or after April 8, 1968 and before July 1, 1969. Not used to settle: rule_date_disputed"),
            "\(covers)")
        // Any element type: iOS 26 exposes a SwiftUI Link differently from iOS 27.
        let cite = app.descendants(matching: .any).matching(identifier: "law-cite").firstMatch
        XCTAssertTrue(cite.exists)
        XCTAssertFalse(cite.label.isEmpty)
        XCTAssertEqual(app.staticTexts["law-legal-line"].label, "Georgia only. Not legal advice.")

        XCTAssertEqual(search("telephone"), "No match for telephone.")
        XCTAssertEqual(app.descendants(matching: .any).matching(identifier: "law-match").count, 0)
    }

    func testTextWithNoWordSendsNothing() throws {
        openSearch()
        XCTAssertEqual(search("a"), "Type a word of two or more letters.")
    }
}
