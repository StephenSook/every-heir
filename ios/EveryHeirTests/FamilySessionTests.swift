import CoreGraphics
import EveryHeirCore
import Foundation
import PDFKit
import Relate
import UIKit
import XCTest

@testable import EveryHeir

/// The session behind the three screens: the first-launch check, the preset edit, a refused
/// edit, Undo, and the worksheet. The figures come from the engine's export of the court family.
@MainActor
final class FamilySessionTests: XCTestCase {
    private func opened() async throws -> FamilySession {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("session-\(UUID().uuidString)")
        let session = FamilySession(workRoot: root)
        await session.open()
        return session
    }

    private func owners(_ session: FamilySession, at moment: Moment) async throws -> [OwnerRow] {
        let db = try XCTUnwrap(session.database)
        let tract = try XCTUnwrap(session.snapshot?.tract)
        let asOf = moment.asOf.description
        return try await db.read { tx in try StoreHoldings.owners(of: tract, asOf: asOf, in: tx) }
    }

    private func lines(_ rows: [OwnerRow]) -> [String] {
        rows.map { "\($0.owner) \($0.num)/\($0.den) paths=\($0.paths) died=\($0.died_unsettled)" }.sorted()
    }

    private func lines(_ rows: [Export.Row], tract: String) -> [String] {
        rows.filter { $0.tract == tract }
            .map { "\($0.owner) \($0.num)/\($0.den) paths=\($0.paths) died=\($0.died_unsettled)" }.sorted()
    }

    private func preset(_ session: FamilySession, born: String = "") throws -> Relative {
        let snapshot = try XCTUnwrap(session.snapshot)
        return Relative(
            name: "a child nobody listed", parent: try XCTUnwrap(snapshot.moments.last).id, bornYear: born,
            aliveOn: try XCTUnwrap(snapshot.recordDate).description, eligibility: .yes)
    }

    func testTheShippedStoreVerifiesOnThisPhone() async throws {
        let session = try await opened()
        XCTAssertEqual(session.stage, .ready(.verified))
        XCTAssertEqual(session.engineLine, "RELATE 1.5.0 / VERIFIED ON THIS PHONE")
        XCTAssertTrue(session.canEdit)

        let manifest = try String(
            contentsOf: try XCTUnwrap(Bundle.main.url(forResource: "MANIFEST", withExtension: "sha256")), encoding: .utf8)
        XCTAssertEqual(session.storeHash.count, 64)
        XCTAssertTrue(manifest.contains(session.storeHash))

        let export = try Export.load("reed-v-norman")
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.moments.map(\.id), export.deaths.filter(\.settled).map(\.person))
        XCTAssertEqual(snapshot.moments.map(\.asOf.description).sorted(), export.expected.keys.sorted())
        XCTAssertEqual(session.selected, snapshot.moments.count - 1)
        for moment in snapshot.moments {
            let got = try await owners(session, at: moment)
            let want = try XCTUnwrap(export.expected[moment.asOf.description])
            XCTAssertEqual(lines(got), lines(want, tract: snapshot.tract), moment.asOf.description)
        }
    }

    func testTheReedWorksheetRefusesADateInsideTheDeathRange() async throws {
        let session = try await opened()
        let range = "Rachel Norman Reed died between January 1, 1920 and December 31, 1920."
        // The card's words are the bundled catalogue row, so a missing row fails here.
        let entry = try XCTUnwrap(try Refusals.load().entry("as_of_unclear"), "the catalogue has no as_of_unclear row")
        let reason = entry.reason
        let fix = entry.fix
        XCTAssertFalse(reason.isEmpty)
        XCTAssertFalse(fix.isEmpty)
        for date in ["1920-01-01", "1920-06-01"] {
            let day = try XCTUnwrap(CivilDate(iso: date))
            let read = try await session.worksheet(asOf: day)
            let sheet = try XCTUnwrap(read)
            XCTAssertEqual(sheet.asOf, date)
            XCTAssertTrue(sheet.owners.isEmpty)
            let refusal = try XCTUnwrap(sheet.asOfRefusal)
            XCTAssertEqual(refusal.ranges, [range])
            XCTAssertEqual(refusal.card.code, "as_of_unclear")
            XCTAssertEqual(refusal.card.reason, reason)
            XCTAssertEqual(refusal.card.fix, fix)
            let block = [range, "as_of_unclear", reason, fix]
            XCTAssertTrue(sheet.text.contains(block.joined(separator: "\n")))
            XCTAssertFalse(sheet.text.contains("\nOWNERS\n"))
            XCTAssertNil(sheet.text.range(of: #"\b\d+/\d+\b"#, options: .regularExpression))

            let pdf = try XCTUnwrap(PDFDocument(data: sheet.pdf()))
            // PDFKit reads the mono face's underscores out of line ("as of unclear _ _"), so both
            // sides compare with underscores read as spaces.
            func words(_ text: String) -> String {
                text.replacingOccurrences(of: "_", with: " ").split(whereSeparator: \.isWhitespace).joined(separator: " ")
            }
            let pdfText = words(try XCTUnwrap(pdf.string))
            XCTAssertTrue(pdfText.contains(words(block.joined(separator: " "))))
            XCTAssertNil(pdfText.range(of: #"\b\d+/\d+\b"#, options: .regularExpression))
        }
        for date in ["1919-12-31", "1920-12-31"] {
            let day = try XCTUnwrap(CivilDate(iso: date))
            let read = try await session.worksheet(asOf: day)
            let sheet = try XCTUnwrap(read)
            XCTAssertNil(sheet.asOfRefusal)
            XCTAssertFalse(sheet.owners.isEmpty)
        }
    }

    /// The comparison behind "VERIFIED ON THIS PHONE" refuses one changed figure, a refused
    /// death and an empty comparison.
    func testTheVerdictNeedsEveryFigureToMatch() {
        let row = OwnerRow(owner: "a", name: "A", num: "1", den: "2", paths: 1, died_unsettled: false)
        let moved = OwnerRow(owner: "a", name: "A", num: "1", den: "3", paths: 1, died_unsettled: false)
        let expected = ["1900-12-31": [row]]
        XCTAssertEqual(FamilySession.verdict(expected: expected, got: expected, refused: nil), .verified)
        XCTAssertNotEqual(
            FamilySession.verdict(expected: expected, got: ["1900-12-31": [moved]], refused: nil), .verified)
        XCTAssertNotEqual(FamilySession.verdict(expected: expected, got: [:], refused: nil), .verified)
        XCTAssertNotEqual(FamilySession.verdict(expected: expected, got: expected, refused: "x: era_span"), .verified)
        XCTAssertNotEqual(FamilySession.verdict(expected: [:], got: [:], refused: nil), .verified)
    }

    func testThePresetChildCommitsAndUndoRestoresTheStore() async throws {
        let session = try await opened()
        let last = try XCTUnwrap(session.snapshot?.moments.last)
        let before = try await owners(session, at: last)
        let people = try XCTUnwrap(session.snapshot?.people)
        let relative = try preset(session)

        await session.add(relative)
        guard case .added(let change)? = session.report else { return XCTFail("\(String(describing: session.report))") }
        XCTAssertEqual(change.before, before)
        XCTAssertNotEqual(change.after.count, before.count)
        XCTAssertTrue(change.after.contains { $0.owner == "added-1" })
        XCTAssertTrue(try XCTUnwrap(session.snapshot).children.contains(.init(child: "added-1", parent: relative.parent)))
        let now = try await owners(session, at: last)
        XCTAssertEqual(change.after, now)
        let total = try change.after.map { try Rational(wireNum: $0.num, wireDen: $0.den) }.sum()
        XCTAssertEqual(total, .one)
        XCTAssertEqual(session.committed.count, 1)
        XCTAssertTrue(session.canUndo)

        await session.undo()
        XCTAssertNil(session.report)
        XCTAssertEqual(session.committed.count, 0)
        XCTAssertEqual(session.stage, .ready(.verified))
        let undone = try await owners(session, at: last)
        XCTAssertEqual(undone, before)
        XCTAssertEqual(session.snapshot?.people, people)
    }

    /// Undo takes back only the last edit: the earlier one is replayed onto the fresh copy.
    func testUndoKeepsTheEarlierEdits() async throws {
        let session = try await opened()
        let last = try XCTUnwrap(session.snapshot?.moments.last)
        await session.add(try preset(session))
        let afterFirst = try await owners(session, at: last)
        var second = try preset(session)
        second.name = "a second child nobody listed"
        await session.add(second)
        guard case .added? = session.report else { return XCTFail("\(String(describing: session.report))") }
        XCTAssertEqual(session.committed.count, 2)

        await session.undo()
        XCTAssertEqual(session.committed.count, 1)
        let kept = try await owners(session, at: last)
        XCTAssertEqual(kept, afterFirst)
        let ids = Set(try XCTUnwrap(session.snapshot).people.map(\.id))
        XCTAssertTrue(ids.contains("added-1"))
        XCTAssertFalse(ids.contains("added-2"))
    }

    /// A read that fails after an edit commits: the store may hold the edit and the snapshot
    /// does not, so the session shows neither. No snapshot, a failed stage, and no worksheet.
    func testAFailedRefreshAfterACommitShowsNothing() async throws {
        let session = try await opened()
        // A first edit leaves its change list up, as the Add sheet shows it.
        await session.add(try preset(session))
        guard case .added? = session.report else { return XCTFail("\(String(describing: session.report))") }
        var second = try preset(session)
        second.name = "a second child nobody listed"
        session.failNextRefreshForTests = true
        await session.add(second)
        // The second edit committed, and then its refresh failed: the switch fired after the
        // commit was recorded.
        XCTAssertFalse(session.failNextRefreshForTests, "the refresh failure never fired")
        XCTAssertEqual(session.committed.count, 2)
        guard case .failed = session.stage else { return XCTFail("\(session.stage)") }
        XCTAssertNil(session.snapshot)
        XCTAssertNil(session.report, "the first edit's change list is still shown")
        XCTAssertFalse(session.busy)
        let made = try await session.worksheet()
        XCTAssertNil(made)
    }

    /// A failed Undo shows nothing either: not the edit's change list, not the owners, no
    /// worksheet.
    func testAFailedUndoShowsNothing() async throws {
        let session = try await opened()
        await session.add(try preset(session))
        guard case .added? = session.report else { return XCTFail("\(String(describing: session.report))") }
        session.failNextUndoForTests = true
        await session.undo()
        XCTAssertFalse(session.failNextUndoForTests, "the Undo failure never fired")
        guard case .failed = session.stage else { return XCTFail("\(session.stage)") }
        XCTAssertNil(session.snapshot)
        XCTAssertNil(session.report, "the edit's change list is still shown after a failed Undo")
        XCTAssertFalse(session.busy)
        let made = try await session.worksheet()
        XCTAssertNil(made)
    }

    /// Launch clears the worksheet PDFs with the working copy, as the About sheet says.
    func testLaunchClearsTheWorksheetPDFs() async throws {
        let base = FileManager.default.temporaryDirectory.appendingPathComponent("pdfs-\(UUID().uuidString)")
        let work = base.appendingPathComponent("working")
        let pdfs = base.appendingPathComponent("worksheets")
        let legacy = base.appendingPathComponent("tmp")
        try FileManager.default.createDirectory(at: legacy, withIntermediateDirectories: true)
        let first = FamilySession(workRoot: work, pdfRoot: pdfs, legacyPDFRoot: legacy)
        await first.open()
        let made = try await first.worksheet()
        let sheet = try XCTUnwrap(made)
        // The same call the Worksheet screen makes.
        let url = try first.writePDF(sheet)
        XCTAssertTrue(FileManager.default.fileExists(atPath: url.path))
        XCTAssertTrue(url.path.hasPrefix(pdfs.path))
        // A PDF an earlier build wrote straight into the temporary directory, and a file that
        // is not a worksheet.
        let old = legacy.appendingPathComponent("\(FamilySession.pdfPrefix)\(sheet.asOf).pdf")
        let other = legacy.appendingPathComponent("keep.txt")
        try Data("old".utf8).write(to: old)
        try Data("keep".utf8).write(to: other)

        let next = FamilySession(workRoot: work, pdfRoot: pdfs, legacyPDFRoot: legacy)
        await next.open()
        XCTAssertEqual(next.stage, .ready(.verified))
        XCTAssertFalse(FileManager.default.fileExists(atPath: url.path), "a worksheet PDF survived launch")
        XCTAssertFalse(FileManager.default.fileExists(atPath: old.path), "an earlier build's PDF survived launch")
        XCTAssertTrue(FileManager.default.fileExists(atPath: other.path), "launch removed a file that is not a worksheet")
    }

    /// The worksheet reads its owners from the store and its lines from the snapshot, so it must
    /// not mix two states. While an edit is settling it refuses; when an edit starts during its
    /// read it throws; once the edit is published, the added child has a line for every path.
    func testTheWorksheetNeverMixesAnEditInProgress() async throws {
        let session = try await opened()
        let relative = try preset(session)

        // An edit already settling: the worksheet refuses to start.
        let first = Task { await session.add(relative) }
        for _ in 0..<10_000 where !session.busy { await Task.yield() }
        XCTAssertTrue(session.busy, "the edit never started")
        do {
            _ = try await session.worksheet()
            XCTFail("a worksheet was made while an edit was settling")
        } catch {
            XCTAssertEqual(error as? FamilySession.Failure, .settling)
        }
        await first.value

        // An edit that starts and finishes while the worksheet's read waits: busy is false again,
        // so only the generation check can throw, and the read is thrown away.
        var second = relative
        second.name = "a second child nobody listed"
        do {
            _ = try await session.worksheet(afterRead: { await session.add(second) })
            XCTFail("a worksheet was made across an edit")
        } catch {
            XCTAssertEqual(error as? FamilySession.Failure, .settling)
        }
        guard case .added? = session.report else { return XCTFail("the second edit did not commit") }
        XCTAssertFalse(session.busy)

        // Settled: every owner, the added children included, has a line for each path.
        let last = try XCTUnwrap(session.snapshot?.moments.last)
        let made = try await session.worksheet()
        let sheetNow = try XCTUnwrap(made)
        let rows = try await owners(session, at: last)
        XCTAssertTrue(rows.contains { $0.owner == "added-2" })
        for (owner, row) in zip(sheetNow.owners, rows) {
            XCTAssertEqual(owner.lines.count, row.paths, owner.id)
        }
    }

    func testUnconfirmedInheritanceLeavesTheCourtStoreUntouched() async throws {
        try await assertRefusedAnswersLeaveTheCourtStoreUntouched([nil, .unknown], code: "inheritance_unconfirmed")
    }

    func testAnsweringNoLeavesTheCourtStoreUntouched() async throws {
        try await assertRefusedAnswersLeaveTheCourtStoreUntouched([.no], code: "child_not_eligible")
    }

    private func assertRefusedAnswersLeaveTheCourtStoreUntouched(_ answers: [Relative.Eligibility?], code: String) async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        let database = try XCTUnwrap(session.database)
        let last = try XCTUnwrap(snapshot.moments.last)
        let before = try await owners(session, at: last)
        let entry = try XCTUnwrap(session.refusals?.entry(code))
        XCTAssertFalse(entry.reason.isEmpty)
        XCTAssertFalse(entry.fix.isEmpty)

        for answer in answers {
            var relative = try preset(session)
            relative.eligibility = answer
            let label = answer?.rawValue ?? "unanswered"

            await session.add(relative)
            guard case .refused(let card)? = session.report else {
                return XCTFail("\(label) did not stop the edit")
            }
            XCTAssertEqual(card.code, code, label)
            XCTAssertEqual(card.reason, entry.reason, label)
            XCTAssertEqual(card.fix, entry.fix, label)
            XCTAssertEqual(card.detail, entry.reason, label)
            XCTAssertEqual(session.snapshot, snapshot, label)
            XCTAssertTrue(session.committed.isEmpty, label)
            XCTAssertFalse(session.canUndo, label)

            let kept = try await FamilySession.read(database, plans: snapshot.plans)
            XCTAssertEqual(kept.people, snapshot.people, label)
            XCTAssertEqual(kept.children, snapshot.children, label)
            let after = try await owners(session, at: last)
            XCTAssertEqual(after, before, label)
        }
    }

    func testChangingParentClearsTheInheritanceAnswer() {
        // Test fixture with two parents to choose from.
        var relative = Relative(name: "Test child", parent: "parent-1", bornYear: "", aliveOn: "")
        XCTAssertNil(relative.eligibility)
        relative.eligibility = .yes
        relative.parent = "parent-1"
        XCTAssertEqual(relative.eligibility, .yes)
        relative.parent = "parent-2"
        XCTAssertNil(relative.eligibility)
    }

    /// A child born in the year its parent died: the birth range overlaps the death, so the
    /// parent's settled death no longer settles. The Python engine refuses the same edit with
    /// birth_unclear (Graph.edit on families/reed-v-norman.json, add_person born 1920 then
    /// add_child to rachel-norman-reed).
    func testABreakItEditIsRefusedAndChangesNothing() async throws {
        let session = try await opened()
        let last = try XCTUnwrap(session.snapshot?.moments.last)
        let before = try await owners(session, at: last)
        let snapshot = session.snapshot

        await session.add(try preset(session, born: "1920"))
        guard case .refused(let card)? = session.report else { return XCTFail("\(String(describing: session.report))") }
        XCTAssertEqual(card.code, "birth_unclear")
        XCTAssertFalse(card.reason.isEmpty)
        XCTAssertFalse(card.fix.isEmpty)
        let stayed = try await owners(session, at: last)
        XCTAssertEqual(stayed, before)
        XCTAssertEqual(session.snapshot, snapshot)
        XCTAssertTrue(session.committed.isEmpty)
        XCTAssertFalse(session.canUndo)
    }

    func testAYearOrDateTheCoreCannotReadIsRefusedFirst() throws {
        func code(_ r: Relative) -> String? {
            if case .refused(let reasons) = FamilySession.changes(for: r, id: "added-1") { return reasons.first?.code }
            return nil
        }
        // Test fixtures for the entry checks.
        let badYear = Relative(name: "x", parent: "p", bornYear: "19x0", aliveOn: "", eligibility: .yes)
        let badDay = Relative(name: "x", parent: "p", bornYear: "", aliveOn: "1923-13-01", eligibility: .yes)
        let noName = Relative(name: "  ", parent: "p", bornYear: "", aliveOn: "", eligibility: .yes)
        XCTAssertEqual(code(badYear), "bad_value")
        XCTAssertEqual(code(badDay), "bad_value")
        XCTAssertEqual(code(noName), "bad_value")
        guard case .ok(let changes) = FamilySession.changes(
            for: Relative(name: "x", parent: "p", bornYear: "1905", aliveOn: "1923-01-27", eligibility: .yes),
            id: "added-1")
        else { return XCTFail("refused a readable form") }
        let born = Edit.DateRange(
            from: try XCTUnwrap(CivilDate(iso: "1905-01-01")), to: try XCTUnwrap(CivilDate(iso: "1905-12-31")))
        XCTAssertEqual(
            changes,
            [
                .addPerson(Edit.Person(id: "added-1", name: "x", born: born, aliveOn: CivilDate(iso: "1923-01-27"))),
                .addChild(child: "added-1", parent: "p"),
            ])
    }

    /// Every owner's lines of descent, built from the engine's plans, number the paths the
    /// `holdings` statement counted, on every date; every step names its rule and quote.
    func testTheWorksheetLinesAgreeWithTheHoldingsPaths() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        for (i, moment) in snapshot.moments.enumerated() {
            session.selected = i
            let made = try await session.worksheet()
            let sheet = try XCTUnwrap(made)
            let rows = try await owners(session, at: moment)
            XCTAssertEqual(sheet.owners.map(\.id), rows.map(\.owner))
            for (owner, row) in zip(sheet.owners, rows) {
                XCTAssertEqual(owner.share, "\(row.num)/\(row.den)")
                XCTAssertEqual(owner.lines.count, row.paths, owner.id)
                // Each line ends on its product, the lines add up to the share `holdings` read, and
                // an owner with more than one line shows that sum first.
                XCTAssertEqual(
                    owner.lines.map(\.arithmetic.product).sum(), try Rational(wireNum: row.num, wireDen: row.den),
                    owner.id)
                for line in owner.lines {
                    XCTAssertEqual(line.arithmetic.steps.map(\.share.description), line.steps.map(\.share), owner.id)
                    XCTAssertTrue(sheet.text.contains(line.arithmetic.equation()), owner.id)
                }
                XCTAssertEqual(owner.sum != nil, owner.lines.count > 1, owner.id)
                for step in owner.lines.flatMap(\.steps) {
                    XCTAssertFalse(step.rule.isEmpty)
                    XCTAssertTrue(snapshot.people.contains { $0.name == step.to }, step.to)
                    XCTAssertFalse(step.readingText.isEmpty, "\(owner.id) \(step.from)")
                    XCTAssertFalse(step.cite.isEmpty, "\(owner.id) \(step.from)")
                    XCTAssertTrue(step.source.hasPrefix("https://"), step.source)
                }
                XCTAssertTrue(sheet.text.contains(owner.name))
            }
            XCTAssertEqual(
                sheet.text.split(separator: "\n").last,
                "Georgia only. A worksheet to bring to a lawyer. Not legal advice.")
            XCTAssertTrue(sheet.text.contains(session.storeHash))
            XCTAssertTrue(sheet.text.contains(moment.asOf.description))
        }

        // Planted control: without the plans, a line count for an heir cannot match its paths.
        let bare = Snapshot(
            tract: snapshot.tract, tractName: snapshot.tractName, holders: snapshot.holders,
            moments: snapshot.moments, people: snapshot.people, children: snapshot.children, plans: [],
            quotes: [])
        let last = try XCTUnwrap(snapshot.moments.last)
        let lastOwners = try await owners(session, at: last)
        let heir = try XCTUnwrap(lastOwners.first { $0.paths > 0 })
        XCTAssertNotEqual(try Worksheet.lines(to: heir.owner, in: bare, asOf: last.asOf).count, heir.paths)
    }

    /// Each line of descent written out step by step, as the page writes it
    /// (web/src/ui/path-text.test.ts reads J. C. Reed's second line in 1920 the same way): the
    /// lines' total first, the share each heir took of the giver's running share, and each line's
    /// product.
    func testJCReedsLineThroughRachelNormanReedReadsAsTheWebDoes() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        session.selected = try XCTUnwrap(snapshot.moments.firstIndex { $0.name == "Rachel Norman Reed" })
        let made = try await session.worksheet()
        let text = try XCTUnwrap(made).text
        XCTAssertTrue(text.contains("  1/2 + 1/8 = 5/8\n  Line 1 of 2"), text)
        XCTAssertTrue(text.contains("      × 1/4 of Rachel Norman Reed's 1/2\n"), text)
        XCTAssertTrue(text.contains("    1/1 × 1/2 × 1/4 = 1/8\n"), text)
    }

    func testJCReedsStepsCarryTheExportedDeathRangesAndRuleEras() async throws {
        struct RulesExport: Decodable {
            struct Store: Decodable {
                struct Node: Decodable {
                    struct Properties: Decodable {
                        let id: String
                        let title: String?
                    }
                    let labels: [String]
                    let properties: Properties
                }
                let nodes: [Node]
            }
            let store: Store
        }

        let reed = try Export.load("reed-v-norman")
        let folder = try XCTUnwrap(Bundle(for: FamilySessionTests.self).url(forResource: "export", withExtension: nil))
        let rules = try JSONDecoder().decode(
            RulesExport.self, from: Data(contentsOf: folder.appendingPathComponent("rules-only.json")))
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        session.selected = try XCTUnwrap(snapshot.moments.firstIndex { $0.asOf.description == "1920-12-31" })
        let made = try await session.worksheet()
        let sheet = try XCTUnwrap(made)
        let holding = try XCTUnwrap(sheet.owners.first { $0.id == "jc-reed" })
        XCTAssertEqual(holding.lines.map { $0.steps.count }, [1, 2])

        for step in holding.lines.flatMap(\.steps) {
            let person = try XCTUnwrap(reed.facts.people.first { $0.name == step.from }, step.from)
            let death = try XCTUnwrap(reed.deaths.first { $0.person == person.id }, person.id)
            let eraID = try XCTUnwrap(death.era, person.id)
            let rule = try XCTUnwrap(rules.store.nodes.first { $0.labels.contains("Rule") && $0.properties.id == eraID })
            XCTAssertEqual(step.death.from.description, try XCTUnwrap(person.died_from), person.id)
            XCTAssertEqual(step.death.to.description, try XCTUnwrap(person.died_to), person.id)
            XCTAssertEqual(step.era.id, eraID, person.id)
            XCTAssertEqual(step.era.title, try XCTUnwrap(rule.properties.title), person.id)
        }
    }

    func testOneDayDeathTextUsesTheExactDate() throws {
        // Test fixture: one transfer on a single day.
        let day = try XCTUnwrap(CivilDate(iso: "1920-12-31"))
        let step = Worksheet.Step(
            from: "Test Person", share: "1/1", to: "Test Heir",
            death: .init(from: day, to: day), era: .init(id: "test-era", title: "Test rule era"),
            readingText: "", exactText: "", cite: "", source: "")
        XCTAssertEqual(step.deathText, "Test Person died December 31, 1920. Test rule era.")
    }

    func testDeathRangeTextFollowsTheArithmeticInTheExport() async throws {
        let session = try await opened()
        let made = try await session.worksheet()
        let sheet = try XCTUnwrap(made)
        let holding = try XCTUnwrap(sheet.owners.first { $0.id == "jc-reed" })
        let first = try XCTUnwrap(holding.lines.first)
        let step = try XCTUnwrap(first.steps.first)
        let arithmetic = try XCTUnwrap(first.arithmetic.transfers().first)
        let expected = "J. J. Reed died between January 1, 1898 and December 31, 1899. "
            + "Code of 1863 through the Code of 1933: the widow elects a child's part or dower."
        XCTAssertEqual(step.deathText, expected)
        XCTAssertTrue(sheet.text.contains("      \(arithmetic)\n      \(expected)\n"))
    }

    func testAPathStepWithoutARuleTitleThrows() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        let asOf = try XCTUnwrap(session.moment?.asOf)
        // Test fixture: replace the matched rule's title with a blank title.
        let moments = snapshot.moments.map { moment in
            guard moment.id == "jj-reed" else { return moment }
            return Moment(
                id: moment.id, name: moment.name, diedFrom: moment.diedFrom, asOf: moment.asOf,
                eras: moment.eras.map { EraInfo(id: $0.id, title: " ", quotes: $0.quotes) })
        }
        let incomplete = Snapshot(
            tract: snapshot.tract, tractName: snapshot.tractName, holders: snapshot.holders, moments: moments,
            people: snapshot.people, children: snapshot.children, plans: snapshot.plans, quotes: snapshot.quotes)
        XCTAssertThrowsError(try Worksheet.lines(to: "jc-reed", in: incomplete, asOf: asOf)) { error in
            XCTAssertEqual(error as? Worksheet.Failure, .missingRuleTitle("ga-1863-widow-elects"))
        }
    }

    func testAPathStepWithoutEitherDeathDateThrows() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        let asOf = try XCTUnwrap(session.moment?.asOf)
        for omitStart in [true, false] {
            // Test fixture: remove one endpoint from the person row.
            let people = snapshot.people.map { person in
                guard person.id == "jj-reed" else { return person }
                return FamilyRow.PersonRow(
                    id: person.id, name: person.name, born_from: person.born_from, born_to: person.born_to,
                    died_from: omitStart ? nil : person.died_from, died_to: omitStart ? person.died_to : nil,
                    alive_on: person.alive_on)
            }
            let incomplete = Snapshot(
                tract: snapshot.tract, tractName: snapshot.tractName, holders: snapshot.holders, moments: snapshot.moments,
                people: people, children: snapshot.children, plans: snapshot.plans, quotes: snapshot.quotes)
            XCTAssertThrowsError(try Worksheet.lines(to: "jc-reed", in: incomplete, asOf: asOf)) { error in
                XCTAssertEqual(error as? Worksheet.Failure, .missingDeathRange("jj-reed"))
            }
        }
    }

    /// The worksheet reads each owner's birth range: an owner alive in 1923 but born after the
    /// date may not be living on it, as the page says (vectors/opening-and-status.json).
    func testTheWorksheetAsksWhetherAnOwnerBornAfterTheDateIsLiving() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        let moment = try XCTUnwrap(snapshot.moments.last)
        let rows = try await owners(session, at: moment)
        let living = "Confirm whether the owner is living. If deceased, find the death and estate records."
        func sheet(bornTo: String?) throws -> Worksheet {
            // Test fixture: J. C. Reed's birth range ends on `bornTo` instead of in 1883.
            let people = try snapshot.people.map { person in
                guard person.id == "jc-reed" else { return person }
                return FamilyRow.PersonRow(
                    id: person.id, name: person.name, born_from: person.born_from,
                    born_to: try bornTo.map { StoreDate(try XCTUnwrap(CivilDate(iso: $0))) },
                    died_from: person.died_from, died_to: person.died_to, alive_on: person.alive_on)
            }
            let edited = Snapshot(
                tract: snapshot.tract, tractName: snapshot.tractName, holders: snapshot.holders, moments: snapshot.moments,
                people: people, children: snapshot.children, plans: snapshot.plans, quotes: snapshot.quotes)
            return try Worksheet.build(
                snapshot: edited, owners: rows, unclearRanges: [], asOf: moment.asOf, made: Date(), version: "1.5.0",
                storeHash: session.storeHash, own: false, courtAssumptions: [:], refusals: nil)
        }
        let jc = { (sheet: Worksheet) in sheet.owners.first { $0.id == "jc-reed" }?.missing }
        XCTAssertEqual(moment.asOf.description, "1920-12-31")
        XCTAssertEqual(snapshot.people.first { $0.id == "jc-reed" }?.born_to?.civil.description, "1883-03-31")
        XCTAssertEqual(jc(try sheet(bornTo: "1883-03-31")), [])
        XCTAssertEqual(jc(try sheet(bornTo: "1921-01-01")), [living])
        XCTAssertEqual(jc(try sheet(bornTo: "1920-12-31")), [])
    }

    /// The parts of a family's export the quote test reads: its people, each settled death's era
    /// and shares (heir and quote id), and the display fields of every quote a share cites.
    private struct QuoteExport: Decodable {
        struct Facts: Decodable { let people: [Person] }
        struct Person: Decodable { let id: String; let name: String }
        struct Death: Decodable { let person: String; let era: String?; let shares: [Share] }
        struct Share: Decodable { let heir: String; let quote_id: String }
        let facts: Facts
        let deaths: [Death]
        let quotes: [CitedQuoteRow]
    }

    private func exportQuotes(_ id: String) throws -> QuoteExport {
        let folder = try XCTUnwrap(Bundle(for: FamilySessionTests.self).url(forResource: "export", withExtension: nil))
        let url = folder.appendingPathComponent("\(id).json")
        return try JSONDecoder().decode(QuoteExport.self, from: Data(contentsOf: url))
    }

    /// The worksheet quotes the law as the engine's export does: the reading text, the cite as
    /// the link's label, and the scan text kept for one tap. The store's quotes_cited rows equal
    /// the export's quotes list. Each step's expected quote is found from the export alone: the
    /// death of the person the step names as giver, that death's era, and the quote id of the
    /// share it gave the step's heir. Two steps with swapped quotes fail here.
    func testTheWorksheetQuotesAreTheExportsQuotes() async throws {
        let session = try await opened()
        let snapshot = try XCTUnwrap(session.snapshot)
        let export = try exportQuotes("reed-v-norman")
        let order: (CitedQuoteRow, CitedQuoteRow) -> Bool = { ($0.era, $0.id) < ($1.era, $1.id) }
        XCTAssertFalse(export.quotes.isEmpty)
        XCTAssertEqual(snapshot.quotes.sorted(by: order), export.quotes.sorted(by: order))
        // The two texts differ for at least one quote, so "Text as scanned" is shown.
        XCTAssertTrue(export.quotes.contains { $0.reading_text != $0.text })

        let ids = Dictionary(grouping: export.facts.people, by: \.name).mapValues { $0.map(\.id) }
        func id(_ name: String) throws -> String {
            let found = try XCTUnwrap(ids[name], name)
            XCTAssertEqual(found.count, 1, "two people are named \(name)")
            return found[0]
        }
        var steps = 0
        for i in snapshot.moments.indices {
            session.selected = i
            let made = try await session.worksheet()
            let sheet = try XCTUnwrap(made)
            for step in sheet.owners.flatMap({ $0.lines.flatMap(\.steps) }) {
                let giver = try id(step.from)
                let heir = try id(step.to)
                let death = try XCTUnwrap(export.deaths.first { $0.person == giver }, giver)
                let era = try XCTUnwrap(death.era, giver)
                let share = try XCTUnwrap(death.shares.first { $0.heir == heir }, "\(giver) to \(heir)")
                let row = try XCTUnwrap(export.quotes.first { $0.era == era && $0.id == share.quote_id }, share.quote_id)
                XCTAssertEqual(step.cite, row.cite, "\(giver) to \(heir)")
                XCTAssertEqual(step.readingText, row.reading_text, "\(giver) to \(heir)")
                XCTAssertEqual(step.exactText, row.text, "\(giver) to \(heir)")
                XCTAssertEqual(step.source, row.url, "\(giver) to \(heir)")
                XCTAssertTrue(sheet.text.contains(row.cite))
                steps += 1
            }
        }
        XCTAssertGreaterThan(steps, 0)
    }

    func testTheWorksheetPrintsAsAPaginatedPDF() async throws {
        let session = try await opened()
        let made = try await session.worksheet()
        let sheet = try XCTUnwrap(made)
        let data = sheet.pdf()
        XCTAssertEqual(String(decoding: data.prefix(5), as: UTF8.self), "%PDF-")
        let provider = try XCTUnwrap(CGDataProvider(data: data as CFData))
        let document = try XCTUnwrap(CGPDFDocument(provider))
        XCTAssertGreaterThanOrEqual(document.numberOfPages, 1)
    }

    func testTheFontsShipAndRegister() {
        XCTAssertNotNil(UIFont(name: Typeface.displayName, size: 12))
        XCTAssertNotNil(UIFont(name: Typeface.monoName, size: 12))
        XCTAssertTrue(Typeface.uiFont(Typeface.displayName, size: 40, weight: 700).fontName.hasPrefix("Phudu"))
        XCTAssertTrue(Typeface.uiFont(Typeface.monoName, size: 12, weight: 500).fontName.hasPrefix("GeistMono"))
        for license in ["Phudu-OFL", "GeistMono-OFL"] {
            XCTAssertNotNil(Bundle.main.url(forResource: license, withExtension: "txt"), license)
        }
    }

    func testFractionsAreSaidInWords() {
        XCTAssertEqual(FractionWords.say(num: "5", den: "8"), "five eighths")
        XCTAssertEqual(FractionWords.say(num: "1", den: "40"), "one fortieth")
        XCTAssertEqual(FractionWords.say(num: "1", den: "2"), "one half")
        XCTAssertEqual(FractionWords.say(num: "3", den: "5"), "three fifths")
        XCTAssertEqual(FractionWords.say(num: "1", den: "21"), "one twenty-first")
        XCTAssertEqual(FractionWords.say(num: "1", den: "1"), "one")
    }

    /// The stop card's words are the repo's docs/refusals.json, byte for byte, and every code
    /// the engine's vectors use has an entry.
    func testTheBundledRefusalsAreTheRepoFile() throws {
        let repo = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("docs/refusals.json")
        let bundled = try XCTUnwrap(Bundle.main.url(forResource: "refusals", withExtension: "json"))
        XCTAssertEqual(try Data(contentsOf: bundled), try Data(contentsOf: repo))
        let refusals = try Refusals.load()
        let used = Set(try Export.seeded().vectors.flatMap { $0.deaths.flatMap(\.codes) })
        XCTAssertFalse(used.isEmpty)
        for code in used { XCTAssertNotNil(refusals.entry(code), code) }
        XCTAssertNotNil(refusals.entry("share_arithmetic_out_of_range"))
    }
}
