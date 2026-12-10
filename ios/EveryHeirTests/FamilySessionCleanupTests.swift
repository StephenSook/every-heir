import Foundation
import XCTest

@testable import EveryHeir

@MainActor
final class FamilySessionCleanupTests: XCTestCase {
    func testLaunchRetriesFilesThatRemain() async throws {
        let files = try fixture()
        let (session, attempts) = await launch(files, failing: [
            files.work.path: 1, files.pdfs.path: 1, files.legacyWorksheet.path: 1,
        ])

        try assertCourt(session, notice: nil)
        for target in [files.work, files.pdfs, files.legacyWorksheet] {
            XCTAssertEqual(attempts[target.path], 2, target.lastPathComponent)
        }
        for stale in [files.oldFacts, files.worksheet, files.legacyWorksheet] {
            XCTAssertFalse(FileManager.default.fileExists(atPath: stale.path), stale.lastPathComponent)
        }
    }

    func testLaunchReportsOnlyUnclearedFacts() async throws {
        let files = try fixture()
        let (session, attempts) = await launch(files, failing: [files.work.path: .max])

        try assertCourt(session, notice: "Facts entered last time could not be cleared from this phone.")
        XCTAssertEqual(attempts[files.work.path], 2)
        XCTAssertTrue(FileManager.default.fileExists(atPath: files.oldFacts.path))
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.worksheet.path))
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.legacyWorksheet.path))
    }

    func testLaunchReportsOnlyUnclearedWorksheetPDF() async throws {
        let files = try fixture()
        let (session, attempts) = await launch(files, failing: [files.pdfs.path: .max])

        try assertCourt(session, notice: "A worksheet PDF saved last time could not be cleared from this phone.")
        XCTAssertEqual(attempts[files.pdfs.path], 2)
        XCTAssertTrue(FileManager.default.fileExists(atPath: files.worksheet.path))
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.oldFacts.path))
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.legacyWorksheet.path))
    }

    func testLaunchReportsUnclearedFactsAndLegacyPDF() async throws {
        let files = try fixture()
        let (session, attempts) = await launch(files, failing: [files.work.path: .max, files.legacyWorksheet.path: .max])

        try assertCourt(session, notice: "Facts entered last time and a worksheet PDF could not be cleared from this phone.")
        XCTAssertEqual(attempts[files.work.path], 2)
        XCTAssertEqual(attempts[files.legacyWorksheet.path], 2)
        XCTAssertTrue(FileManager.default.fileExists(atPath: files.oldFacts.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: files.legacyWorksheet.path))
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.worksheet.path))
    }

    func testCleanLaunchShowsNoNotice() async throws {
        let files = try fixture()
        let session = FamilySession(workRoot: files.work, pdfRoot: files.pdfs, legacyPDFRoot: files.legacy)
        await session.open()

        try assertCourt(session, notice: nil)
        for stale in [files.oldFacts, files.worksheet, files.legacyWorksheet] {
            XCTAssertFalse(FileManager.default.fileExists(atPath: stale.path), stale.lastPathComponent)
        }
    }

    /// Builds before 15's review fixes kept the state worksheet's stores in the temporary
    /// directory as state-<state>-<UUID>. Launch removes them too, and nothing else there.
    func testLaunchClearsStateStoresAnEarlierBuildLeftInTheTemporaryDirectory() async throws {
        let files = try fixture()
        let store = files.legacy.appendingPathComponent("state-FL-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: store, withIntermediateDirectories: true)
        try Data("test fixture".utf8).write(to: store.appendingPathComponent("FL.rl"))
        let other = files.legacy.appendingPathComponent("state-of-mind", isDirectory: true)
        try FileManager.default.createDirectory(at: other, withIntermediateDirectories: true)
        let session = FamilySession(workRoot: files.work, pdfRoot: files.pdfs, legacyPDFRoot: files.legacy)
        await session.open()

        try assertCourt(session, notice: nil)
        XCTAssertFalse(FileManager.default.fileExists(atPath: store.path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: other.path))
    }

    func testLaunchCountsAFileThatIsGoneEvenIfRemovalThrows() async throws {
        let files = try fixture()
        var attempts = 0
        let session = FamilySession(workRoot: files.work, pdfRoot: files.pdfs, legacyPDFRoot: files.legacy) { url in
            let isLegacyWorksheet = url.path == files.legacyWorksheet.path
            if isLegacyWorksheet { attempts += 1 }
            try FileManager.default.removeItem(at: url)
            if isLegacyWorksheet { throw CocoaError(.fileWriteNoPermission) }
        }
        await session.open()

        try assertCourt(session, notice: nil)
        XCTAssertEqual(attempts, 1)
        XCTAssertFalse(FileManager.default.fileExists(atPath: files.legacyWorksheet.path))
    }

    func testLaunchUsesASeparateCopyWhenStalePathCannotHoldTheStore() async throws {
        let files = try fixture()
        try FileManager.default.removeItem(at: files.work)
        try Data("test fixture".utf8).write(to: files.work)

        let (session, attempts) = await launch(files, failing: [files.work.path: .max])

        try assertCourt(session, notice: "Facts entered last time could not be cleared from this phone.")
        XCTAssertEqual(attempts[files.work.path], 2)
        XCTAssertEqual(try Data(contentsOf: files.work), Data("test fixture".utf8))

        let fallback = files.root.appendingPathComponent("working-fallback", isDirectory: true)
        XCTAssertTrue(FileManager.default.fileExists(atPath: fallback.path))
        let next = FamilySession(workRoot: files.work, pdfRoot: files.pdfs, legacyPDFRoot: files.legacy)
        await next.open()

        try assertCourt(next, notice: nil)
        XCTAssertFalse(FileManager.default.fileExists(atPath: fallback.path))
    }

    private struct LaunchFiles: Sendable {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("cleanup-test-\(UUID().uuidString)")
        var work: URL { root.appendingPathComponent("working", isDirectory: true) }
        var oldFacts: URL { work.appendingPathComponent("test-fixture-facts.txt") }
        var pdfs: URL { root.appendingPathComponent("worksheets", isDirectory: true) }
        var worksheet: URL { pdfs.appendingPathComponent("test-fixture.pdf") }
        var legacy: URL { root.appendingPathComponent("tmp", isDirectory: true) }
        var legacyWorksheet: URL { legacy.appendingPathComponent("Every Heir worksheet test fixture.pdf") }
    }

    private func fixture() throws -> LaunchFiles {
        let files = LaunchFiles()
        try FileManager.default.createDirectory(at: files.root, withIntermediateDirectories: true)
        addTeardownBlock { try FileManager.default.removeItem(at: files.root) }
        for target in [files.oldFacts, files.worksheet, files.legacyWorksheet] {
            try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data("test fixture".utf8).write(to: target)
        }
        return files
    }

    private func launch(_ files: LaunchFiles, failing: [String: Int]) async -> (FamilySession, [String: Int]) {
        var attempts: [String: Int] = [:]
        let session = FamilySession(workRoot: files.work, pdfRoot: files.pdfs, legacyPDFRoot: files.legacy) { url in
            attempts[url.path, default: 0] += 1
            if attempts[url.path, default: 0] <= failing[url.path, default: 0] {
                throw CocoaError(.fileWriteNoPermission)
            }
            try FileManager.default.removeItem(at: url)
        }
        await session.open()
        return (session, attempts)
    }

    private func assertCourt(
        _ session: FamilySession, notice: String?, file: StaticString = #filePath, line: UInt = #line
    ) throws {
        let court = try Export.load("reed-v-norman")
        let tract = try XCTUnwrap(court.facts.tracts.first, file: file, line: line)
        XCTAssertEqual(session.stage, .ready(.verified), file: file, line: line)
        XCTAssertEqual(session.snapshot?.tract, tract.id, file: file, line: line)
        XCTAssertEqual(session.cleanupNotice, notice, file: file, line: line)
    }
}
