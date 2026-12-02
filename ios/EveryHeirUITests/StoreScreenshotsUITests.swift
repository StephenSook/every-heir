import XCTest

/// The App Store screenshots, captured from the app as a person drives it, on the court family.
///
/// This is a capture tool, not a gate: it runs only when TEST_RUNNER_EVERYHEIR_SHOTS names a
/// folder (ios/app-store/make_screenshots.sh sets it) and is skipped in every other run. It
/// writes four raw screens there; ios/app-store/label_screenshots.py adds one label to each.
/// The N5 gate is ThreeScreensUITests.
@MainActor
final class StoreScreenshotsUITests: XCTestCase {
    private var app: XCUIApplication!

    func testCaptureTheFourStoreScreens() throws {
        let path = ProcessInfo.processInfo.environment["EVERYHEIR_SHOTS"] ?? ""
        try XCTSkipIf(path.isEmpty, "capture tool: set TEST_RUNNER_EVERYHEIR_SHOTS to run it")
        let folder = URL(fileURLWithPath: path, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        continueAfterFailure = false
        app = XCUIApplication()
        app.launch()
        defer { app.terminate() }

        // 1. Land: the court family's owners on its last settled date.
        waitUntilVerified()
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(headline.waitForExistence(timeout: 30))
        let landHeadline = headline.label
        try save("1-land", in: folder)

        // 2. Add a relative: the preset child, committed, with the before and after list.
        app.buttons["add-relative"].tap()
        app.buttons["preset-child"].tap()
        app.buttons["add-button"].tap()
        let summary = app.staticTexts["change-summary"]
        XCTAssertTrue(summary.waitForExistence(timeout: 30))
        // Scroll the sheet so the whole before and after list shows, from its summary line.
        app.swipeUp(velocity: .slow)
        XCTAssertTrue(summary.isHittable, "the summary line scrolled off the top")
        Thread.sleep(forTimeInterval: 1.5)  // the scroll bar fades
        try save("2-add-a-relative", in: folder)
        app.buttons["undo-button"].tap()
        app.buttons["close-sheet"].tap()

        // 3. The stop card: a child born in the year the parent died is refused. Undo replays the
        // store, and "Add a relative" stays disabled until it is done.
        let add = app.buttons["add-relative"]
        XCTAssertTrue(add.waitForExistence(timeout: 30))
        expectation(for: NSPredicate(format: "isEnabled == true"), evaluatedWith: add)
        expectation(for: NSPredicate(format: "label == %@", landHeadline), evaluatedWith: headline)
        waitForExpectations(timeout: 60)
        // Undo took the child back: the land shows the court family again, so the stop card and
        // the worksheet below are captured on the family the store ships.
        XCTAssertFalse(
            app.descendants(matching: .any).matching(identifier: "owner-added-1").firstMatch.exists,
            "the added child is still on the land after Undo")
        add.tap()
        app.buttons["preset-child"].tap()
        let born = app.textFields["field-born"]
        born.tap()
        born.typeText("1920")
        app.buttons["add-button"].tap()
        XCTAssertTrue(element("stop-card").waitForExistence(timeout: 30))
        XCTAssertEqual(app.keyboards.count, 0)
        try save("3-stop-card", in: folder)
        app.buttons["close-sheet"].tap()

        // 4. The worksheet, from the top.
        XCTAssertTrue(app.buttons["open-worksheet"].waitForExistence(timeout: 30))
        app.buttons["open-worksheet"].tap()
        XCTAssertTrue(element("cite-link").waitForExistence(timeout: 30))
        try save("4-worksheet", in: folder)
    }

    private func save(_ name: String, in folder: URL) throws {
        let png = XCUIScreen.main.screenshot().pngRepresentation
        try png.write(to: folder.appendingPathComponent("\(name).png"), options: .atomic)
    }

    private func waitUntilVerified() {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        let verified = NSPredicate(format: "label CONTAINS[c] %@", "verified on this phone")
        expectation(for: verified, evaluatedWith: cell)
        waitForExpectations(timeout: 60)
    }

    private func element(_ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }
}
