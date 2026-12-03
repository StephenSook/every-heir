import XCTest

/// The N5 gate on the Simulator: the three screens, driven as a person would.
///
/// 1. Launch shows the court family's headline.
/// 2. The preset child changes the owner count.
/// 3. A break-it edit shows the stop card, and the old result stays.
/// 4. The worksheet holds "Not legal advice".
@MainActor
final class ThreeScreensUITests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launch()
    }

    override func tearDownWithError() throws {
        app.terminate()
    }

    func testLaunchShowsTheCourtFamilysHeadline() throws {
        let expected = try Self.courtHeadline()
        waitUntilVerified()
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        XCTAssertEqual(headline.label, "\(expected.count) owners")
        let smallest = element("smallest-share")
        XCTAssertTrue(smallest.waitForExistence(timeout: 10))
        XCTAssertEqual(smallest.value as? String, expected.smallest)
    }

    func testThePresetChildChangesTheOwnerCount() throws {
        waitUntilVerified()
        let before = try ownerCount()
        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        app.buttons["add-button"].tap()
        XCTAssertTrue(app.staticTexts["change-summary"].waitForExistence(timeout: 30))
        XCTAssertTrue(app.buttons["undo-button"].exists)
        app.buttons["close-sheet"].tap()
        let changed = NSPredicate(format: "label != %@", "\(before) owners")
        expectation(for: changed, evaluatedWith: app.staticTexts["headline"])
        waitForExpectations(timeout: 30)
        XCTAssertNotEqual(try ownerCount(), before)
        XCTAssertTrue(element("owner-added-1").waitForExistence(timeout: 10))
    }

    func testABreakItEditShowsTheStopCardAndTheOldResultStays() throws {
        waitUntilVerified()
        let before = try ownerCount()
        let owners = ownerIDs()
        XCTAssertEqual(owners.count, before, "every owner row carries its own identifier")
        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        // A child born in the year the parent died: the birth range overlaps the death.
        let born = app.textFields["field-born"]
        born.tap()
        born.typeText("1920")
        app.buttons["add-button"].tap()
        XCTAssertTrue(element("stop-card").waitForExistence(timeout: 30))
        XCTAssertFalse(app.buttons["undo-button"].exists)
        // The number pad has no return key: Add puts it away, so it does not cover the card.
        XCTAssertEqual(app.keyboards.count, 0, "the keyboard is still up over the stop card")
        app.buttons["close-sheet"].tap()
        XCTAssertTrue(app.staticTexts["headline"].waitForExistence(timeout: 10))
        XCTAssertEqual(try ownerCount(), before)
        XCTAssertEqual(ownerIDs(), owners)
    }

    func testTheWorksheetHoldsNotLegalAdvice() throws {
        waitUntilVerified()
        app.buttons["open-worksheet"].tap()
        let legal = app.staticTexts["legal-line"]
        XCTAssertTrue(legal.waitForExistence(timeout: 30))
        XCTAssertTrue(legal.label.contains("Not legal advice"), legal.label)
        XCTAssertTrue(app.buttons["print-pdf"].exists)
        // Each step's section is a link to its source, labelled with the cite.
        XCTAssertTrue(element("cite-link").waitForExistence(timeout: 10))
    }

    /// Each line of descent is written out as the page writes it, with the lines' total first.
    func testTheWorksheetWritesEachLineOutWithTheTotalFirst() throws {
        waitUntilVerified()
        app.buttons["open-worksheet"].tap()
        let reed = element("sheet-owner-jc-reed")
        XCTAssertTrue(reed.waitForExistence(timeout: 30))
        let inside = reed.descendants(matching: .any)
        let sum = inside.matching(identifier: "path-sum").firstMatch
        XCTAssertTrue(sum.waitForExistence(timeout: 10))
        XCTAssertEqual(sum.label, "one half plus one eighth equals five eighths")
        let steps = inside.matching(identifier: "path-step-arithmetic").allElementsBoundByIndex.map(\.label)
        XCTAssertTrue(steps.contains("times one fourth of Rachel Norman Reed's one half"), "\(steps)")
        let equations = inside.matching(identifier: "path-equation").allElementsBoundByIndex
        XCTAssertEqual(
            equations.map(\.label),
            ["one times one half equals one half", "one times one half times one fourth equals one eighth"])
        XCTAssertTrue(equations.allSatisfy { sum.frame.minY < $0.frame.minY })
    }

    func testTheAboutSheetSaysGeorgiaAndLinksThePrivacyPolicy() throws {
        waitUntilVerified()
        app.buttons["open-about"].tap()
        let georgia = element("about-georgia")
        XCTAssertTrue(georgia.waitForExistence(timeout: 10))
        XCTAssertTrue(georgia.label.contains("Georgia law only"), georgia.label)
        XCTAssertTrue(element("about-cleared").label.contains("cleared the next time the app opens"))
        XCTAssertTrue(element("about-legal").label.contains("Not legal advice"))
        XCTAssertTrue(element("privacy-link").exists)
        app.buttons["close-about"].tap()
        XCTAssertTrue(app.staticTexts["headline"].waitForExistence(timeout: 10))
    }

    // MARK: - Helpers

    private func waitUntilVerified() {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        let verified = NSPredicate(format: "label CONTAINS[c] %@", "verified on this phone")
        expectation(for: verified, evaluatedWith: cell)
        waitForExpectations(timeout: 60)
    }

    /// The element with this identifier, whatever type SwiftUI gave it.
    private func element(_ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    private func ownerCount() throws -> Int {
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        let digits = headline.label.prefix { $0.isNumber }
        return try XCTUnwrap(Int(digits), headline.label)
    }

    private func ownerIDs() -> [String] {
        app.descendants(matching: .any).matching(NSPredicate(format: "identifier BEGINSWITH %@", "owner-"))
            .allElementsBoundByIndex.map { $0.identifier }.filter { $0 != "owner-list" }.sorted()
    }

    /// The court family's export (data/export/reed-v-norman.json): its people and the owners
    /// it expects on each settled date.
    struct CourtExport: Decodable {
        struct Person: Decodable {
            let id: String
            let name: String
            let died_to: String?
        }
        struct Row: Decodable {
            let owner: String
            let num: String
            let den: String
        }
        struct Facts: Decodable {
            let people: [Person]
        }
        let facts: Facts
        let expected: [String: [Row]]
        var people: [Person] { facts.people }
    }

    static func courtExport() throws -> CourtExport {
        let bundle = Bundle(for: ThreeScreensUITests.self)
        let url = try XCTUnwrap(bundle.url(forResource: "reed-v-norman", withExtension: "json"))
        return try JSONDecoder().decode(CourtExport.self, from: try Data(contentsOf: url))
    }

    /// The owner count and the smallest share on the court family's last settled date, read
    /// from the engine's export (data/export/reed-v-norman.json).
    static func courtHeadline() throws -> (count: Int, smallest: String) {
        struct Row: Decodable {
            let num: String
            let den: String
        }
        struct Export: Decodable {
            let expected: [String: [Row]]
        }
        let bundle = Bundle(for: ThreeScreensUITests.self)
        let url = try XCTUnwrap(bundle.url(forResource: "reed-v-norman", withExtension: "json"))
        let export = try JSONDecoder().decode(Export.self, from: try Data(contentsOf: url))
        let last = try XCTUnwrap(export.expected.keys.max())
        let rows = try XCTUnwrap(export.expected[last])
        // The court family's shares are small enough that a Double orders them exactly.
        let smallest = try XCTUnwrap(rows.min { a, b in
            (Double(a.num) ?? 0) / (Double(a.den) ?? 1) < (Double(b.num) ?? 0) / (Double(b.den) ?? 1)
        })
        return (rows.count, "\(smallest.num)/\(smallest.den)")
    }
}
