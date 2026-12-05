import XCTest

/// The nine court families from the land screen: the list in the web's order, a family that settles
/// no death ("Shares are not worked out." and one stop card), one that settles a death and stops
/// the next, and back to Reed, the one family that takes edits.
@MainActor
final class CourtFamiliesUITests: XCTestCase {
    private var app: XCUIApplication!
    private let titles = [
        "Bell v. Carter (Ga. 1912)", "Brittain Bros. Co. v. Davis (Ga. 1931)", "Frady v. Irvin (Ga. 1980)",
        "Gigger v. White (Ga. 2003)", "Hughes v. Heard (Ga. 1959)", "Jones v. Alexander (Ga. Ct. App. 1982)",
        "Payton v. Johnson (Ga. 1972)", "Reed v. Norman (Ga. 1924)", "Roach v. Roach (Ga. 2009)",
    ]

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launch()
    }

    override func tearDownWithError() throws {
        app.terminate()
    }

    private func element(_ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    private func waitUntilVerified() {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "label CONTAINS[c] %@", "verified on this phone"), evaluatedWith: cell)
        waitForExpectations(timeout: 60)
    }

    private func open(_ id: String, title: String) {
        let list = app.buttons["court-families"]
        XCTAssertTrue(list.waitForExistence(timeout: 10))
        list.tap()
        let row = app.buttons["court-family-\(id)"]
        XCTAssertTrue(row.waitForExistence(timeout: 10), id)
        row.tap()
        let shown = element("family-title")
        XCTAssertTrue(shown.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "label == %@", title), evaluatedWith: shown)
        waitForExpectations(timeout: 60)
        waitUntilVerified()
    }

    private var stopCards: Int { app.descendants(matching: .any).matching(identifier: "stopped-death").count }

    func testTheListAndAStoppedFamilyAndBackToReed() throws {
        waitUntilVerified()
        XCTAssertEqual(element("family-title").label, "Reed v. Norman (Ga. 1924)")
        XCTAssertFalse(app.buttons["back-to-court"].exists)

        app.buttons["court-families"].tap()
        let rows = app.buttons.matching(NSPredicate(format: "identifier BEGINSWITH %@", "court-family-"))
        XCTAssertTrue(rows.firstMatch.waitForExistence(timeout: 10))
        XCTAssertEqual(rows.allElementsBoundByIndex.map(\.label), titles)
        app.buttons["close-court-families"].tap()

        open("bell-v-carter", title: titles[0])
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        XCTAssertEqual(headline.label, "Shares are not worked out.")
        XCTAssertEqual(stopCards, 1)
        XCTAssertTrue(element("stopped-death").label.contains("survivorship_unclear"), element("stopped-death").label)
        XCTAssertFalse(app.buttons["add-relative"].exists)
        XCTAssertFalse(app.buttons["open-worksheet"].isEnabled)

        open("jones-v-alexander", title: titles[5])
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        XCTAssertTrue(headline.label.hasSuffix("owners") || headline.label.hasSuffix("owner"), headline.label)
        XCTAssertEqual(stopCards, 1)

        open("frady-v-irvin", title: titles[2])
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        XCTAssertEqual(stopCards, 0)

        open("reed-v-norman", title: titles[7])
        XCTAssertTrue(app.buttons["add-relative"].waitForExistence(timeout: 10))
        XCTAssertEqual(stopCards, 0)
    }
}
