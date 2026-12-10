import XCTest

/// "Land in another state" from the land screen: the Georgia and Florida worked example, worked
/// out on the phone, shows the Georgia tract split between the spouse and the child and the Florida
/// tract to the spouse, each share with its statute line. The expected shares are the engine's
/// answer for the same family in vectors/states.json (ga-fl-shared-child), an invented family made
/// for the calculation, as the worked example says on screen.
@MainActor
final class StateLandUITests: XCTestCase {
    private var app: XCUIApplication!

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

    /// Waits until the engine has checked the shipped store and the land screen's buttons are on:
    /// on a phone the first-launch check can outlast the first swipe, and a tap on a button the
    /// app has turned off opens nothing.
    private func openTheStateSheet() {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "label CONTAINS[c] %@", "verified on this phone"), evaluatedWith: cell)
        waitForExpectations(timeout: 120)
        let open = app.buttons["land-in-other-states"]
        XCTAssertTrue(open.waitForExistence(timeout: 10))
        // The button is the last in the land screen's scroll view, and the bottom bar (Add a
        // relative, Worksheet) can cover it until the view is scrolled to its end.
        for _ in 0..<4 { app.scrollViews.firstMatch.swipeUp() }
        let bar = app.buttons["add-relative"]
        if bar.exists { XCTAssertLessThan(open.frame.maxY, bar.frame.minY, "the bottom bar covers the button") }
        expectation(for: NSPredicate(format: "isEnabled == true"), evaluatedWith: open)
        waitForExpectations(timeout: 60)
        open.tap()
        XCTAssertTrue(app.staticTexts["state-sheet-title"].waitForExistence(timeout: 10))
    }

    /// Waits for the element, then scrolls until it can be tapped: up to eight swipes up, then up
    /// to sixteen down, for an element above the fold.
    private func reveal(_ target: XCUIElement, in scroller: XCUIElement) {
        XCTAssertTrue(target.waitForExistence(timeout: 10))
        var swipes = 0
        while !target.isHittable && swipes < 24 {
            if swipes < 8 { scroller.swipeUp() } else { scroller.swipeDown() }
            swipes += 1
        }
        XCTAssertTrue(target.isHittable)
    }

    private func type(_ id: String, _ text: String) {
        let field = app.textFields[id]
        reveal(field, in: app.scrollViews.firstMatch)
        field.tap()
        field.typeText(text)
        app.buttons["Done"].firstMatch.tap()
    }

    /// Opens a menu picker and taps the choice with this label.
    private func choose(_ id: String, _ label: String) {
        let picker = app.buttons[id]
        reveal(picker, in: app.scrollViews.firstMatch)
        picker.tap()
        let item = app.buttons[label].firstMatch
        XCTAssertTrue(item.waitForExistence(timeout: 10), "\(id): no \(label)")
        item.tap()
    }

    /// A family typed in, on New York land: with the descendants question unanswered the shares
    /// stop and the card names that fact; with it and the usual-shares question answered Yes, the
    /// surviving spouse takes the tract under the New York line, as the engine's ny-spouse-only
    /// vector gives it.
    func testAFamilyOnNewYorkLandStopsOnTheMissingFactThenSettles() throws {
        openTheStateSheet()

        choose("state-picker", "New York")
        XCTAssertTrue(app.staticTexts["state-will-notice"].waitForExistence(timeout: 5))
        type("state-holder", "Owner")
        type("state-tract", "NY parcel")
        type("state-share", "1/1")
        type("state-death", "2024-06-01")
        app.buttons["state-add-heir"].tap()
        type("state-heir-1-name", "Spouse")
        choose("state-heir-1-evidence", "Known alive on")
        type("state-heir-1-day", "2025-01-01")
        app.buttons["state-add-marriage"].tap()
        choose("state-marriage-1-spouse", "Spouse")
        choose("state-marriage-1-sex", "Female")

        let work = app.buttons["state-work-out"]
        reveal(work, in: app.scrollViews.firstMatch)
        work.tap()
        let title = app.staticTexts["state-land-title"]
        XCTAssertTrue(title.waitForExistence(timeout: 60))
        XCTAssertEqual(title.label, "Your land shares")
        let stop = element("state-stop")
        XCTAssertTrue(stop.waitForExistence(timeout: 10))
        XCTAssertTrue(stop.label.contains("state_descendants_incomplete"), stop.label)
        XCTAssertTrue(stop.label.contains("Check that the list includes all their children"), stop.label)
        XCTAssertFalse(element("state-owner-tract-heir-1").exists)

        app.navigationBars.buttons.firstMatch.tap()
        choose("state-holder-complete", "Yes")
        // New York lets the spouse take only on a Yes to the usual-shares question (EPTL 5-1.2).
        XCTAssertTrue(element("state-holder-new-york-note").exists)
        choose("state-holder-rights", "Yes")
        reveal(work, in: app.scrollViews.firstMatch)
        work.tap()
        let owner = element("state-owner-tract-heir-1")
        XCTAssertTrue(owner.waitForExistence(timeout: 60))
        XCTAssertEqual(owner.value as? String, "1/1")
        XCTAssertFalse(element("state-stop").exists)
        let cite = element("state-cite-ny-1992/spouse-alone")
        reveal(cite, in: app.scrollViews.firstMatch)
        XCTAssertTrue(cite.label.contains("4-1.1"), cite.label)
    }

    func testTheWorkedExampleShowsEachStatesShares() throws {
        openTheStateSheet()
        let worked = app.buttons["state-worked-example"]
        XCTAssertTrue(worked.waitForExistence(timeout: 10))
        worked.tap()

        let title = app.staticTexts["state-land-title"]
        XCTAssertTrue(title.waitForExistence(timeout: 60))
        XCTAssertEqual(title.label, "Georgia and Florida worked example")
        XCTAssertEqual(app.staticTexts["state-as-of"].label, "Shares on 2024-12-31")

        let expected = [
            ("state-owner-ga-tract-spouse", "1/2"), ("state-owner-ga-tract-child", "1/2"),
            ("state-owner-fl-tract-spouse", "1/1"),
        ]
        let scroller = app.scrollViews.firstMatch
        for (id, share) in expected {
            let owner = element(id)
            reveal(owner, in: scroller)
            XCTAssertEqual(owner.value as? String, share, id)
        }
        XCTAssertFalse(element("state-owner-fl-tract-child").exists, "the child takes no Florida share")
        // The Florida share rests on Fla. Stat. 732.102(2): both have only this child.
        let cite = element("state-cite-fl-2011/spouse-and-descendants")
        reveal(cite, in: scroller)
        XCTAssertTrue(cite.label.contains("732.102"), cite.label)
        XCTAssertFalse(element("state-stop").exists)
    }
}
