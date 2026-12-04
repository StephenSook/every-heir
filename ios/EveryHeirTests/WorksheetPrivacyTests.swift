import Foundation
import PDFKit
import SwiftUI
import UIKit
import XCTest

@testable import EveryHeir

@MainActor
final class WorksheetPrivacyTests: XCTestCase {
    func testSnapshotCoverFollowsScenePhaseAboveTheWindowsContent() throws {
        let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 320, height: 600))
        let anchor = SnapshotPrivacyCover.Anchor()
        let family = UILabel()
        family.text = "Test family shares"
        window.addSubview(anchor)
        window.addSubview(family)

        anchor.update(for: .active)
        XCTAssertTrue(window.subviews.last === family)
        for phase in [ScenePhase.inactive, .background] {
            anchor.update(for: phase)
            let cover = try XCTUnwrap(window.subviews.last as? UILabel)
            XCTAssertEqual(cover.text, "Every Heir")
            XCTAssertEqual(cover.frame, window.bounds)
            XCTAssertEqual(cover.backgroundColor, UIColor(Palette.paper))
            XCTAssertTrue(cover.isOpaque)
        }
        anchor.update(for: .active)
        XCTAssertTrue(window.subviews.last === family)
    }

    func testOpeningWorksheetDoesNotCreateAPDF() async throws {
        let session = try await opened()
        let worksheet = WorksheetPresentation()
        await worksheet.load(from: session)

        XCTAssertNotNil(worksheet.sheet)
        XCTAssertFalse(FileManager.default.fileExists(atPath: session.pdfRoot.path))
    }

    func testCompletedShareRemovesItsWorksheetPDF() async throws {
        try await assertShareRemovesPDF(completed: true)
    }

    func testCancelledShareRemovesItsWorksheetPDF() async throws {
        try await assertShareRemovesPDF(completed: false)
    }

    private func assertShareRemovesPDF(completed: Bool) async throws {
        let session = try await opened()
        let worksheet = WorksheetPresentation()
        await worksheet.load(from: session)
        let url = try XCTUnwrap(worksheet.beginExport(in: session))
        let pdf = try XCTUnwrap(PDFDocument(url: url))
        XCTAssertGreaterThan(pdf.pageCount, 0)
        let controller = WorksheetShareSheet(url: url) { failed in
            worksheet.finishExport(in: session, at: url, failed: failed)
        }.makeController()

        let finish = try XCTUnwrap(controller.completionWithItemsHandler)
        finish(nil, completed, nil, nil)

        XCTAssertNil(worksheet.exportURL)
        XCTAssertFalse(FileManager.default.fileExists(atPath: url.path))
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: session.pdfRoot.path), [])
    }

    private func opened() async throws -> FamilySession {
        let base = FileManager.default.temporaryDirectory.appendingPathComponent("worksheet-test-\(UUID().uuidString)")
        let session = FamilySession(
            workRoot: base.appendingPathComponent("working"), pdfRoot: base.appendingPathComponent("worksheets"),
            legacyPDFRoot: base.appendingPathComponent("tmp"))
        addTeardownBlock { try FileManager.default.removeItem(at: base) }
        await session.open()
        XCTAssertEqual(session.stage, .ready(.verified))
        return session
    }
}
