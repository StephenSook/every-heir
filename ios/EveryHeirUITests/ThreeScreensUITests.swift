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
    private let legalLine = "Georgia only. A worksheet to bring to a lawyer. Not legal advice."
    private let landLine = "This land follows Georgia law. Not legal advice."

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
        XCTAssertFalse(app.staticTexts["cleanup-notice"].exists)
        let smallest = element("smallest-share")
        XCTAssertTrue(smallest.waitForExistence(timeout: 10))
        XCTAssertEqual(smallest.value as? String, expected.smallest)
        let legal = app.staticTexts["land-legal-line"]
        XCTAssertTrue(legal.waitForExistence(timeout: 10))
        XCTAssertEqual(legal.label, landLine)
    }

    func testThePresetChildChangesTheOwnerCount() throws {
        waitUntilVerified()
        let before = try ownerCount()
        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        app.buttons["eligible-yes"].tap()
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

    func testThePresetChildNeedsAnInheritanceAnswer() throws {
        waitUntilVerified()
        let before = try ownerCount()
        app.buttons["add-relative"].tap()
        let question = app.staticTexts["eligibility-question"]
        XCTAssertTrue(question.waitForExistence(timeout: 10))
        XCTAssertTrue(question.label.contains("this person"), question.label)
        // Before anything is added, the sheet's button is Cancel.
        XCTAssertEqual(app.buttons["close-sheet"].label, "Cancel")

        app.buttons["preset-child"].tap()
        XCTAssertTrue(question.label.contains("a child nobody listed"), question.label)
        XCTAssertTrue(question.label.contains("Rachel Norman Reed"), question.label)
        for (id, title) in [("eligible-yes", "Yes"), ("eligible-no", "No"), ("eligible-unknown", "Unknown")] {
            let answer = app.buttons[id]
            XCTAssertEqual(answer.label, title)
            XCTAssertFalse(answer.isSelected, title)
        }

        let stop = element("stop-card")
        let answers: [(button: String?, code: String)] = [
            (nil, "inheritance_unconfirmed"), ("eligible-no", "child_not_eligible"),
            ("eligible-unknown", "inheritance_unconfirmed"),
        ]
        for (button, code) in answers {
            if let button { app.buttons[button].tap() }
            app.buttons["add-button"].tap()
            XCTAssertTrue(stop.waitForExistence(timeout: 30))
            expectation(for: NSPredicate(format: "label CONTAINS %@", code), evaluatedWith: stop)
            waitForExpectations(timeout: 30)
            XCTAssertTrue(stop.label.contains("Nothing was saved. The last good result stays."), stop.label)
            XCTAssertFalse(app.buttons["undo-button"].exists)
            XCTAssertEqual(app.buttons["close-sheet"].label, "Cancel")
        }
        app.buttons["close-sheet"].tap()
        XCTAssertEqual(try ownerCount(), before)
        XCTAssertFalse(element("owner-added-1").exists)

        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        app.buttons["eligible-yes"].tap()
        app.buttons["add-button"].tap()
        XCTAssertTrue(app.staticTexts["change-summary"].waitForExistence(timeout: 30))
        XCTAssertTrue(element("change-list").exists)
        // After an add the change is applied, and the button only closes, through Undo too.
        XCTAssertEqual(app.buttons["close-sheet"].label, "Close")
        app.buttons["undo-button"].tap()
        let close = app.buttons["close-sheet"]
        expectation(for: NSPredicate(format: "isEnabled == true"), evaluatedWith: app.buttons["add-button"])
        waitForExpectations(timeout: 60)
        XCTAssertEqual(close.label, "Close")
    }

    func testABreakItEditShowsTheStopCardAndTheOldResultStays() throws {
        waitUntilVerified()
        let before = try ownerCount()
        let owners = ownerIDs()
        XCTAssertEqual(owners.count, before, "every owner row carries its own identifier")
        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        app.buttons["eligible-yes"].tap()
        // A child born in the year the parent died: the birth range overlaps the death.
        let born = app.textFields["field-born"]
        born.tap()
        born.typeText("1920")
        app.buttons["add-button"].tap()
        let stop = element("stop-card")
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        XCTAssertTrue(stop.label.contains("birth_unclear"), stop.label)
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
        XCTAssertEqual(legal.label, legalLine)
        XCTAssertFalse(app.staticTexts["worksheet-privacy"].exists)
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
        let expectedDeath = "J. J. Reed died between January 1, 1898 and December 31, 1899. "
            + "Code of 1863 through the Code of 1933: the widow elects a child's part or dower."
        let death = reed.staticTexts.matching(NSPredicate(format: "label == %@", expectedDeath)).firstMatch
        XCTAssertTrue(death.waitForExistence(timeout: 10))
        let equations = inside.matching(identifier: "path-equation").allElementsBoundByIndex
        XCTAssertEqual(
            equations.map(\.label),
            ["one times one half equals one half", "one times one half times one fourth equals one eighth"])
        XCTAssertTrue(equations.allSatisfy { sum.frame.minY < $0.frame.minY })
    }

    /// Tapping an owner's segment of the land bar, or the owner's row, opens the worksheet at
    /// that owner, as the web's clickable bar opens the owner's path (web #82).
    func testABarSegmentOrOwnerRowOpensTheWorksheetAtThatOwner() throws {
        waitUntilVerified()
        let bar = element("land-bar")
        XCTAssertTrue(bar.waitForExistence(timeout: 30))
        // The bar's last segment is Norman Reed's 1/40, the last of the equal smallest shares: the
        // worksheet has to scroll to reach that owner.
        bar.coordinate(withNormalizedOffset: CGVector(dx: 0.988, dy: 0.5)).tap()
        let last = element("sheet-owner-grandchild-5")
        XCTAssertTrue(last.waitForExistence(timeout: 30), "the bar tap did not open the worksheet at Norman Reed")
        // Scrolled to: the section's top sits in the window's upper half. (Its center can sit below
        // the screen, since a section with its quotes is taller than a phone.)
        let window = app.windows.firstMatch.frame
        var top = last.frame.minY
        for _ in 0..<20 where !(top >= window.minY && top < window.midY) {
            RunLoop.current.run(until: Date().addingTimeInterval(0.5))
            top = last.frame.minY
        }
        XCTAssertTrue(top >= window.minY && top < window.midY, "Norman Reed's section starts at \(top), not near the top")
        app.navigationBars.buttons.element(boundBy: 0).tap()

        let row = element("owner-dj-norman")
        XCTAssertTrue(row.waitForExistence(timeout: 30))
        row.tap()
        XCTAssertTrue(element("sheet-owner-dj-norman").waitForExistence(timeout: 30), "the row did not open the worksheet")
    }

    func testTheAboutSheetSaysGeorgiaAndLinksThePrivacyPolicy() throws {
        waitUntilVerified()
        app.buttons["open-about"].tap()
        let georgia = element("about-georgia")
        XCTAssertTrue(georgia.waitForExistence(timeout: 10))
        XCTAssertTrue(georgia.label.contains("Only Georgia is checked against court cases."), georgia.label)
        XCTAssertEqual(element("about-cleared").label,
            "What you add stays only on this phone. It's cleared the next time the app starts after being closed.")
        XCTAssertTrue(element("about-legal").label.contains("Not legal advice"))
        XCTAssertTrue(element("privacy-link").exists)
        app.buttons["close-about"].tap()
        XCTAssertTrue(app.staticTexts["headline"].waitForExistence(timeout: 10))
    }

    /// One primary action per screen, as web f5339e8 has it: "Next death" is the land screen's one
    /// filled green button, the rest are plain paper, lime fills no button, and no label carries
    /// "↗" or reads "→" aloud (the arrow on a button that opens another view is drawn, not read).
    /// The add-relative sheet's Add button is that sheet's green primary.
    func testTheLandScreenHasOneGreenPrimaryAndPlainSecondaries() throws {
        waitUntilVerified()
        let actions = ["previous-death", "next-death", "start-own-family", "add-relative", "open-worksheet"]
        // The court family opens on its last death, where Next death is off; then step back one.
        func check(on: String, off: String) {
            XCTAssertTrue(app.buttons[on].isEnabled, on)
            XCTAssertFalse(app.buttons[off].isEnabled, off)
            let fills = Dictionary(uniqueKeysWithValues: actions.map { ($0, fill($0)) })
            let green = actions.filter { near(fills[$0]!, 0x245535) }
            XCTAssertEqual(green, on == "next-death" ? ["next-death"] : [], "\(fills)")
            for action in actions where action != "next-death" && action != off {
                XCTAssertTrue(near(fills[action]!, 0xF4F3EB), "\(action) is not plain: \(fills[action]!)")
            }
            XCTAssertFalse(fills.values.contains { near($0, 0x68F12B) }, "lime fills a button: \(fills)")
        }
        check(on: "previous-death", off: "next-death")
        app.buttons["previous-death"].tap()
        check(on: "next-death", off: "previous-death")

        let labels = app.buttons.allElementsBoundByIndex.map(\.label)
        XCTAssertFalse(labels.contains { $0.contains("↗") || $0.contains("→") }, "\(labels)")
        XCTAssertEqual(app.buttons["open-worksheet"].label, "Worksheet")
        XCTAssertEqual(app.buttons["start-own-family"].label, "Start your own family")

        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        XCTAssertTrue(near(fill("add-button"), 0x245535), "Add is not green")
    }

    // MARK: - Helpers

    /// A button's fill: a pixel 4 points inside its top-left corner, inside the rule and away from
    /// the label, read from a screenshot of the button once it is wholly on screen.
    private func fill(_ id: String) -> [Int] {
        let button = app.buttons[id]
        XCTAssertTrue(button.waitForExistence(timeout: 10), id)
        let window = app.windows.firstMatch.frame
        for _ in 0..<6 where !window.contains(button.frame) { app.swipeUp(velocity: .slow) }
        XCTAssertTrue(window.contains(button.frame), "\(id) is not wholly on screen")
        let image = button.screenshot().image
        guard let cg = image.cgImage, let space = CGColorSpace(name: CGColorSpace.sRGB) else { return [] }
        let x = Int(4 * image.scale), y = Int(4 * image.scale)
        var data = [UInt8](repeating: 0, count: 4)
        data.withUnsafeMutableBytes { bytes in
            let context = CGContext(
                data: bytes.baseAddress, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4, space: space,
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
            context?.draw(cg, in: CGRect(x: -x, y: y - cg.height + 1, width: cg.width, height: cg.height))
        }
        return [Int(data[0]), Int(data[1]), Int(data[2])]
    }

    /// Whether a pixel is the colour [hex], within the rounding a screenshot adds.
    private func near(_ pixel: [Int], _ hex: Int) -> Bool {
        let want = [(hex >> 16) & 0xFF, (hex >> 8) & 0xFF, hex & 0xFF]
        return pixel.count == 3 && zip(pixel, want).allSatisfy { abs($0 - $1) <= 10 }
    }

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
            let died_from: String?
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
