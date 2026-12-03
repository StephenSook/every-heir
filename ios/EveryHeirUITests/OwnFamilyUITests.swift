import XCTest

/// "Start your own family" on the Simulator, driven as a person would: a first holder and one
/// child, the child link answered no and then yes, the shares, the worksheet's link sentence and
/// the deeds line, then back to the court family.
@MainActor
final class OwnFamilyUITests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launch()
    }

    override func tearDownWithError() throws {
        app.terminate()
    }

    func testAnEnteredFamilyGetsSharesAndTheWorksheetSaysWhatItAssumes() throws {
        let court = try ThreeScreensUITests.courtHeadline()
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        XCTAssertTrue(
            app.staticTexts["Your facts stay on this phone unless you print, save or share the worksheet."].exists)
        XCTAssertFalse(app.buttons["work-out-shares"].isEnabled, "an empty form can be sent")
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "2010-05-01")
        app.buttons["add-heir"].tap()
        type("heir-1-name", "a child")
        choose("heir-1-evidence", "Known alive on")
        type("heir-1-day", "2015-01-01")
        app.buttons["add-link"].tap()
        choose("link-1-child", "a child")
        choose("link-1-parent", "a first holder")
        let question =
            "Is a child a birth child able to inherit from a first holder: not adopted out, not born outside"
            + " the marriage without proof, not the parent's killer?"
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label == %@", question)).firstMatch.waitForExistence(timeout: 10))

        snap("own-form-filled")

        // No: shares stop before anything is entered.
        choose("link-1-eligible", "No")
        app.buttons["work-out-shares"].tap()
        let stop = element("stop-card")
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        // The card shows under the fields: the form scrolls all of it into view.
        XCTAssertTrue(wholeOnScreen(stop), "the stop card is not wholly on screen: \(stop.frame)")
        snap("own-form-stopped")
        XCTAssertTrue(stop.label.contains("inheritance_unconfirmed"), stop.label)
        XCTAssertTrue(app.staticTexts["Shares stopped"].exists)

        // Yes: the shares are worked out and the entered family is shown.
        choose("link-1-eligible", "Yes")
        app.buttons["work-out-shares"].tap()
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(element("owner-heir-1").waitForExistence(timeout: 30))
        XCTAssertEqual(headline.label, "1 owner")
        wait(for: cell, "label CONTAINS[c] %@", "rules verified on this phone")
        XCTAssertTrue(element("deeds-line").exists)
        XCTAssertFalse(app.buttons["add-relative"].exists, "an entered family offers edits")
        snap("own-land")

        app.buttons["open-worksheet"].tap()
        let link = element("link-assumption")
        XCTAssertTrue(link.waitForExistence(timeout: 30))
        XCTAssertEqual(
            link.label,
            "a child is treated as a birth child able to inherit from a first holder: not adopted out, not born"
                + " outside the marriage without proof, not the parent's killer, as entered.")
        XCTAssertTrue(element("deeds-line").exists)
        XCTAssertTrue(app.staticTexts["legal-line"].exists)
        snap("own-worksheet")
        app.navigationBars.buttons.element(boundBy: 0).tap()

        app.buttons["back-to-court"].tap()
        wait(for: headline, "label == %@", "\(court.count) owners")
        wait(for: cell, "NOT (label CONTAINS[c] %@)", "rules verified")
        XCTAssertFalse(element("deeds-line").exists)
        XCTAssertTrue(app.buttons["add-relative"].exists)
    }

    /// A death inside an era that needs a widow's election asks for it, in the web's words, and the
    /// answer reaches the engine: Unknown stops with election_unknown, a child's part shares the land.
    func testTheElectionQuestionShowsForADeathInItsEra() throws {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "1950-05-01")
        for (n, name) in [(1, "a widow"), (2, "a child")] {
            app.buttons["add-heir"].tap()
            type("heir-\(n)-name", name)
            choose("heir-\(n)-evidence", "Known alive on")
            type("heir-\(n)-day", "1955-01-01")
        }
        XCTAssertFalse(app.buttons["own-election"].exists)
        app.buttons["add-marriage"].tap()
        choose("marriage-1-spouse", "a widow")
        choose("marriage-1-sex", "Female")
        XCTAssertFalse(app.buttons["own-election"].exists)
        app.buttons["add-link"].tap()
        choose("link-1-child", "a child")
        choose("link-1-parent", "a first holder")
        choose("link-1-eligible", "Yes")
        XCTAssertTrue(app.buttons["own-election"].waitForExistence(timeout: 10), "no election question")
        XCTAssertTrue(app.staticTexts["WIDOW'S ELECTION"].exists || app.staticTexts["Widow's election"].exists)
        snap("own-election")

        app.buttons["work-out-shares"].tap()
        let stop = element("stop-card")
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        XCTAssertTrue(stop.label.contains("election_unknown"), stop.label)

        choose("own-election", "Child's part")
        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(element("owner-heir-1").waitForExistence(timeout: 30))
        XCTAssertEqual(app.staticTexts["headline"].label, "2 owners")
        XCTAssertTrue(element("owner-heir-2").exists)
    }

    // MARK: - Helpers

    /// A screenshot kept in the result bundle, to look at the screens the test drove.
    private func snap(_ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    private func element(_ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    /// Whether all of the element is inside the window, within a few seconds (the scroll animates).
    private func wholeOnScreen(_ element: XCUIElement) -> Bool {
        let window = app.windows.firstMatch.frame
        let deadline = Date().addingTimeInterval(5)
        repeat {
            if window.contains(element.frame) { return true }
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
        } while Date() < deadline
        return false
    }

    private func wait(for element: XCUIElement, _ format: String, _ value: String) {
        expectation(for: NSPredicate(format: format, value), evaluatedWith: element)
        waitForExpectations(timeout: 60)
    }

    private func type(_ id: String, _ text: String) {
        let field = app.textFields[id]
        XCTAssertTrue(field.waitForExistence(timeout: 10), id)
        field.tap()
        field.typeText(text)
        app.buttons["Done"].firstMatch.tap()
    }

    /// Opens a menu picker and taps the choice with this label.
    private func choose(_ id: String, _ label: String) {
        let picker = app.buttons[id]
        XCTAssertTrue(picker.waitForExistence(timeout: 10), id)
        picker.tap()
        let item = app.buttons[label].firstMatch
        XCTAssertTrue(item.waitForExistence(timeout: 10), "\(id): no \(label)")
        item.tap()
    }
}
