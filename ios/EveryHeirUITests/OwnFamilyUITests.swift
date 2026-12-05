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

    func testOwnFamilyPrivacyNoticeStartsCollapsedAndExplainsRisk() {
        let engine = app.staticTexts["engine-cell"]
        XCTAssertTrue(engine.waitForExistence(timeout: 30))
        wait(for: engine, "label CONTAINS[c] %@", "verified on this phone")
        let start = app.buttons["start-own-family"]
        start.tap()

        let title = app.staticTexts["own-privacy-title"]
        XCTAssertTrue(title.waitForExistence(timeout: 10))
        XCTAssertEqual(title.label, "Your family stays on this device")
        XCTAssertEqual(app.staticTexts["own-privacy"].label,
            "Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. "
                + "What you add stays only on this phone. It's cleared the next time the app starts after being closed.")
        XCTAssertLessThan(title.frame.minY, app.buttons["court-example"].frame.minY)

        let why = app.buttons["own-privacy-why"]
        let details = app.staticTexts["own-privacy-details"]
        XCTAssertEqual(why.label, "Why this matters")
        XCTAssertEqual(why.value as? String, "Collapsed")
        XCTAssertFalse(details.exists)
        why.tap()
        XCTAssertTrue(details.waitForExistence(timeout: 10))
        XCTAssertEqual(why.value as? String, "Expanded")
        XCTAssertEqual(details.label,
            "Some buyers look for heirs who don't know they own a share, buy it cheaply, and then ask a court to divide or sell the whole property. "
                + "A list of your family's owners can help them. Keep your worksheet private, and share it only with your lawyer.")
        why.tap()
        XCTAssertEqual(why.value as? String, "Collapsed")
        XCTAssertFalse(details.exists)
    }

    func testAnEnteredFamilyGetsSharesAndTheWorksheetSaysWhatItAssumes() throws {
        let court = try ThreeScreensUITests.courtHeadline()
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")
        let willNotice =
            "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who"
            + " died without one. Ask a lawyer."
        // A court family's land has no will notice: the case decided that.
        XCTAssertFalse(element("will-notice").exists)

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        XCTAssertEqual(app.staticTexts["will-notice"].label, willNotice)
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

        let stop = element("stop-card")
        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        XCTAssertTrue(stop.label.contains("inheritance_unconfirmed"), stop.label)

        // No: shares stop before anything is entered.
        choose("link-1-eligible", "No")
        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        wait(for: stop, "label CONTAINS %@", "child_not_eligible")
        // The card shows under the fields: the form scrolls all of it into view.
        XCTAssertTrue(wholeOnScreen(stop), "the stop card is not wholly on screen: \(stop.frame)")
        snap("own-form-stopped")
        XCTAssertTrue(stop.label.contains("You answered No, so this child isn't counted in the shares."), stop.label)
        let fix = "Remove this child's row to work out the shares without them, or answer Yes if they can inherit from this parent."
        XCTAssertTrue(stop.label.contains(fix), stop.label)
        XCTAssertTrue(app.staticTexts["Shares stopped"].exists)

        choose("link-1-eligible", "Choose yes or no")
        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(stop.waitForExistence(timeout: 30))
        wait(for: stop, "label CONTAINS %@", "inheritance_unconfirmed")

        // Yes: the shares are worked out and the entered family is shown.
        choose("link-1-eligible", "Yes")
        app.buttons["work-out-shares"].tap()
        let headline = app.staticTexts["headline"]
        XCTAssertTrue(element("owner-heir-1").waitForExistence(timeout: 30))
        XCTAssertEqual(headline.label, "1 owner")
        wait(for: cell, "label CONTAINS[c] %@", "rules verified on this phone")
        XCTAssertTrue(element("deeds-line").exists)
        XCTAssertFalse(app.buttons["add-relative"].exists, "an entered family offers edits")
        XCTAssertEqual(app.staticTexts["will-notice"].label, willNotice)
        snap("own-land")

        app.buttons["open-worksheet"].tap()
        let assumption = "a child is treated as a birth child able to inherit from a first holder: not adopted out, not born"
            + " outside the marriage without proof, not the parent's killer, as entered."
        let link = app.staticTexts.matching(NSPredicate(format: "label == %@", assumption)).firstMatch
        XCTAssertTrue(link.waitForExistence(timeout: 30))
        let privacy = app.staticTexts["worksheet-privacy"]
        XCTAssertEqual(privacy.label, "Private. This lists your family's owners. Share it only with your lawyer.")
        XCTAssertLessThan(privacy.frame.minY, app.staticTexts["the home place"].frame.minY)
        XCTAssertTrue(element("deeds-line").exists)
        XCTAssertTrue(app.staticTexts["legal-line"].exists)
        snap("own-worksheet")
        app.navigationBars.buttons.element(boundBy: 0).tap()

        tapClearOfTheBar(app.buttons["court-families"])
        let reed = app.buttons["court-family-reed-v-norman"]
        XCTAssertTrue(reed.waitForExistence(timeout: 10))
        reed.tap()
        wait(for: headline, "label == %@", "\(court.count) owners")
        wait(for: cell, "NOT (label CONTAINS[c] %@)", "rules verified")
        XCTAssertFalse(element("deeds-line").exists)
        XCTAssertFalse(element("will-notice").exists)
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

        // Any change to the form takes the card away, since it described the facts as they were
        // (the page clears it on a marriage change).
        choose("marriage-1-partner", "a child")
        expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: stop)
        waitForExpectations(timeout: 10)
        XCTAssertFalse(app.buttons["own-election"].exists, "the widow is now the child's")
        choose("marriage-1-partner", "a first holder")
        XCTAssertTrue(app.buttons["own-election"].waitForExistence(timeout: 10))

        choose("own-election", "Child's part")
        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(element("owner-heir-1").waitForExistence(timeout: 30))
        XCTAssertEqual(app.staticTexts["headline"].label, "2 owners")
        XCTAssertTrue(element("owner-heir-2").exists)
    }

    /// A marriage entered twice is an entry error, as on the page (cbe14c6, then 7ca398b's words):
    /// the line shows beside the marriage rows, the widow's election is not asked, "Work out shares"
    /// shows the same line and the form stays open, and fixing the rows clears both lines.
    func testAMarriageEnteredTwiceIsAnEntryError() throws {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        type("own-holder", "Parent")
        type("own-tract", "Home tract")
        type("own-share", "1/1")
        type("own-death", "1950-05-01")
        for (n, name) in [(1, "Child"), (2, "Wife")] {
            app.buttons["add-heir"].tap()
            type("heir-\(n)-name", name)
            choose("heir-\(n)-evidence", "Known alive on")
            type("heir-\(n)-day", "2015-01-01")
        }
        app.buttons["add-marriage"].tap()
        choose("marriage-1-spouse", "Wife")
        choose("marriage-1-sex", "Male")
        app.buttons["add-link"].tap()
        choose("link-1-child", "Child")
        choose("link-1-parent", "Parent")
        choose("link-1-eligible", "Yes")
        app.buttons["add-marriage"].tap()
        choose("marriage-2-spouse", "Wife")
        choose("marriage-2-sex", "Female")

        let message = "Parent and Wife are in more than one marriage row. Enter each marriage once."
        let line = element("marriage-duplicate")
        XCTAssertTrue(line.waitForExistence(timeout: 10), "no line beside the marriages")
        XCTAssertEqual(line.label, message)
        XCTAssertFalse(app.buttons["own-election"].exists)
        app.buttons["work-out-shares"].tap()
        let shown = element("own-message")
        XCTAssertTrue(shown.waitForExistence(timeout: 10), "no line on the press")
        XCTAssertEqual(shown.label, message)
        XCTAssertTrue(app.staticTexts["Start your own family"].exists, "the form closed")
        snap("own-duplicate-marriage")

        choose("marriage-1-sex", "Female")
        app.buttons["marriage-2-remove"].tap()
        expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: element("marriage-duplicate"))
        waitForExpectations(timeout: 10)
        XCTAssertFalse(element("own-message").exists)
        XCTAssertTrue(app.buttons["own-election"].waitForExistence(timeout: 10), "no election question")
    }

    /// "Married to", as on the page since 9af67cf: a widow married to a child takes from that child's
    /// death, not the first holder's, and the worksheet says when a child's death had no marriage
    /// entered.
    func testAWidowMarriedToAChildTakesFromThatChildsDeath() throws {
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        type("own-holder", "a first holder")
        type("own-tract", "the home place")
        type("own-share", "1/1")
        type("own-death", "2001-03-01")
        for (n, name, evidence, day) in [
            (1, "child b", "Died on", "2005-06-01"), (2, "widow of child b", "Known alive on", "2012-01-01"),
            (3, "grandchild b1", "Known alive on", "2012-01-01"), (4, "child c", "Died on", "2003-01-01"),
            (5, "grandchild c1", "Known alive on", "2012-01-01"),
        ] {
            app.buttons["add-heir"].tap()
            type("heir-\(n)-name", name)
            choose("heir-\(n)-evidence", evidence)
            type("heir-\(n)-day", day)
        }
        app.buttons["add-marriage"].tap()
        choose("marriage-1-partner", "child b")
        choose("marriage-1-spouse", "widow of child b")
        choose("marriage-1-sex", "Female")
        for (n, child, parent) in [
            (1, "child b", "a first holder"), (2, "grandchild b1", "child b"), (3, "child c", "a first holder"),
            (4, "grandchild c1", "child c"),
        ] {
            app.buttons["add-link"].tap()
            choose("link-\(n)-child", child)
            choose("link-\(n)-parent", parent)
            choose("link-\(n)-eligible", "Yes")
        }
        snap("own-married-to-child")

        app.buttons["work-out-shares"].tap()
        XCTAssertTrue(element("owner-heir-2").waitForExistence(timeout: 30), "the child's widow owns no share")
        XCTAssertEqual(app.staticTexts["headline"].label, "3 owners")

        app.buttons["open-worksheet"].tap()
        let line = "No surviving spouse was entered for child c. This assumes none survived."
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label == %@", line)).firstMatch.waitForExistence(timeout: 30))
        let married = "No surviving spouse was entered for child b. This assumes none survived."
        XCTAssertFalse(app.staticTexts.matching(NSPredicate(format: "label == %@", married)).firstMatch.exists)
    }

    /// "Try the 1899 court death" fills the form from the court family's export, as the page's
    /// button does (web e2c3f68): it replaces what was entered, leaves the widow's election for the
    /// person and brings it into view, asks it again on a second load, and the shares match the export.
    func testTheCourtExampleFillsTheFormFromTheExport() throws {
        let reed = try ThreeScreensUITests.courtExport()
        let cell = app.staticTexts["engine-cell"]
        XCTAssertTrue(cell.waitForExistence(timeout: 30))
        wait(for: cell, "label CONTAINS[c] %@", "verified on this phone")

        app.buttons["start-own-family"].tap()
        XCTAssertTrue(app.staticTexts["Start your own family"].waitForExistence(timeout: 10))
        let share = app.textFields["own-share"]
        share.tap()
        share.typeText("1/3")
        app.buttons["Done"].firstMatch.tap()
        app.buttons["court-example"].tap()
        XCTAssertTrue(
            app.staticTexts["Filled from the 1899 court record. Answer the widow's election, then work out shares."]
                .waitForExistence(timeout: 10))
        let election = app.buttons["own-election"]
        XCTAssertTrue(election.waitForExistence(timeout: 10), "no election question")
        XCTAssertTrue(wholeOnScreen(election), "the election is not brought into view")
        XCTAssertTrue(election.label.contains("Unknown") || (election.value as? String) == "Unknown", election.label)
        snap("own-court-example")
        // The form's one primary action is green; going back is plain, and its arrow is not read.
        XCTAssertTrue(near(fill("work-out-shares"), 0x245535), "Work out shares is not green")
        XCTAssertTrue(near(fill("own-back-to-court"), 0xF4F3EB), "Back to court family is not plain")
        XCTAssertEqual(app.buttons["own-back-to-court"].label, "Back to court family")

        let heir = try XCTUnwrap(reed.people.first { $0.id == "rachel-norman-reed" })
        let heirFrom = try XCTUnwrap(heir.died_from)
        let heirTo = try XCTUnwrap(heir.died_to)
        let expected: [String: String] = [
            "own-holder": "J. J. Reed", "own-tract": "the premises in dispute, Catoosa County", "own-share": "1/1",
            "own-death": "1898-01-01 to 1899-12-31", "heir-1-name": "Rachel Norman Reed",
            "heir-1-day": "between \(heirFrom) and \(heirTo)",
            "heir-2-name": "J. C. Reed", "heir-2-day": "1923-01-27",
        ]
        for (id, value) in expected {
            let field = app.textFields[id]
            XCTAssertTrue(field.waitForExistence(timeout: 10), id)
            XCTAssertEqual(field.value as? String, value, id)
        }
        XCTAssertFalse(app.textFields["heir-3-name"].exists)
        for (id, words) in [
            ("heir-1-evidence", "Died on"), ("heir-2-evidence", "Known alive on"),
            ("marriage-1-spouse", "Rachel Norman Reed"), ("marriage-1-sex", "Female"),
            ("link-1-child", "J. C. Reed"), ("link-1-parent", "J. J. Reed"), ("link-1-eligible", "Yes"),
        ] {
            let picker = app.buttons[id]
            XCTAssertTrue(picker.exists, id)
            XCTAssertTrue(picker.label.contains(words) || (picker.value as? String) == words, "\(id): \(picker.label)")
        }

        choose("own-election", "Dower")
        app.buttons["court-example"].tap()
        XCTAssertTrue(wholeOnScreen(app.buttons["own-election"]), "the election is not brought into view again")
        XCTAssertTrue(app.buttons["own-election"].label.contains("Unknown") || (app.buttons["own-election"].value as? String) == "Unknown")
        choose("own-election", "Child's part")
        app.buttons["work-out-shares"].tap()

        // The owners on the last day of J. J. Reed's death, as the export names them.
        let holder = try XCTUnwrap(reed.people.first { $0.id == "jj-reed" })
        let rows = try XCTUnwrap(reed.expected[try XCTUnwrap(holder.died_to)])
        XCTAssertTrue(element("owner-\(rows[0].owner)").waitForExistence(timeout: 30))
        XCTAssertEqual(app.staticTexts["headline"].label, "\(rows.count) owners")
        for row in rows {
            let name = try XCTUnwrap(reed.people.first { $0.id == row.owner }).name
            let owner = element("owner-\(row.owner)")
            XCTAssertTrue(owner.exists, row.owner)
            // Each share is compared with the export in CourtExampleTests, through the engine.
            XCTAssertTrue(owner.label.contains(name), owner.label)
        }

        let reason = "Rachel Norman Reed's death is not worked out: No spouse or descendant of this person is entered here. "
            + "Add them to work out this death."
        let asOf = app.staticTexts["as-of"]
        XCTAssertTrue(asOf.label.contains("1899-12-31"), asOf.label)
        // A predicate, not a subscript: the apostrophe in "Reed's" breaks a string-identifier query.
        let reasonText = app.staticTexts.matching(NSPredicate(format: "label == %@", reason)).firstMatch
        XCTAssertTrue(reasonText.exists, "the stopped death is missing from the land")
        let widow = element("owner-rachel-norman-reed")
        XCTAssertTrue(widow.label.contains("Living status unknown"), widow.label)
        let unknown = "Confirm whether the owner is living. If deceased, find the death and estate records."
        XCTAssertTrue(widow.label.contains(unknown), widow.label)
        let child = element("owner-jc-reed")
        XCTAssertTrue(child.label.contains("Living on record"), child.label)
        XCTAssertFalse(child.label.contains(unknown), child.label)
        let next = app.buttons["next-death"]
        XCTAssertTrue(next.isEnabled)
        tapClearOfTheBar(next)
        wait(for: asOf, "label CONTAINS %@", heirTo)
        wait(for: widow, "label CONTAINS %@", "Estate unsettled")
        let estate = "Confirm the estate record and heirs."
        XCTAssertTrue(widow.label.contains(estate), widow.label)
        XCTAssertFalse(next.isEnabled)

        app.buttons["open-worksheet"].tap()
        XCTAssertTrue(app.staticTexts["FACTS STILL MISSING"].waitForExistence(timeout: 30))
        XCTAssertTrue(
            app.staticTexts.matching(NSPredicate(format: "label == %@", reason)).firstMatch.exists,
            "the worksheet omits the reason")
        XCTAssertTrue(app.staticTexts[estate].exists)
        XCTAssertFalse(app.staticTexts["Estate unsettled"].exists)
        XCTAssertFalse(app.staticTexts[unknown].exists)
    }

    // MARK: - Helpers

    /// A screenshot kept in the result bundle, to look at the screens the test drove.
    private func snap(_ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    /// A button's fill: a pixel 4 points inside its top-left corner, read once it is on screen.
    private func fill(_ id: String) -> [Int] {
        let button = app.buttons[id]
        XCTAssertTrue(button.waitForExistence(timeout: 10), id)
        XCTAssertTrue(wholeOnScreen(button) || { app.swipeUp(velocity: .slow); return wholeOnScreen(button) }(), id)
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

    private func near(_ pixel: [Int], _ hex: Int) -> Bool {
        let want = [(hex >> 16) & 0xFF, (hex >> 8) & 0xFF, hex & 0xFF]
        return pixel.count == 3 && zip(pixel, want).allSatisfy { abs($0 - $1) <= 10 }
    }

    private func element(_ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    /// Taps a land screen button once it sits above the bottom action bar. XCUITest calls a button
    /// under the bar hittable, and its tap then lands on the bar's Worksheet button instead.
    private func tapClearOfTheBar(_ button: XCUIElement) {
        XCTAssertTrue(button.waitForExistence(timeout: 30))
        let bar = app.buttons["open-worksheet"]
        var swipes = 0
        while bar.exists, button.frame.maxY > bar.frame.minY - 12, swipes < 6 {
            app.swipeUp(velocity: .slow)
            swipes += 1
        }
        XCTAssertLessThanOrEqual(button.frame.maxY, bar.frame.minY - 12, "the button stays under the bar")
        button.tap()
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
