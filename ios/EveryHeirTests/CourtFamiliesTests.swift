import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

/// The nine court families on the phone: each bundled export read only when it is the pinned one,
/// opened through the app's own path (its facts entered into a fresh copy of the shipped
/// rules-only store and its deaths replayed in the export's order), and checked against the owners
/// its export records. The figures compared come from the export files.
@MainActor
final class CourtFamiliesTests: XCTestCase {
    private static let order = [
        "bell-v-carter", "brittain-bros-v-davis", "frady-v-irvin", "gigger-v-white", "hughes-v-heard",
        "jones-v-alexander", "payton-v-johnson", "reed-v-norman", "roach-v-roach",
    ]

    private func temporary(_ name: String) -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("\(name)-\(UUID().uuidString)")
        addTeardownBlock { try? FileManager.default.removeItem(at: dir) }
        return dir
    }

    private func appFile(_ id: String) throws -> Data {
        try Data(contentsOf: try XCTUnwrap(Bundle.main.url(forResource: id, withExtension: "json"), id))
    }

    private func manifest() throws -> String {
        let url = try XCTUnwrap(Bundle.main.url(forResource: "MANIFEST", withExtension: "sha256"))
        return String(decoding: try Data(contentsOf: url), as: UTF8.self)
    }

    func testTheNineAreBundledPinnedAndInTheWebsOrder() throws {
        XCTAssertEqual(CourtFamilies.ids, Self.order)
        XCTAssertEqual(CourtFamilies.reed, "reed-v-norman")
        for id in Self.order {
            let family = try XCTUnwrap(CourtFamilies.load(id), id)
            XCTAssertEqual(family.id, id)
            struct Titled: Decodable { let title: String }
            XCTAssertEqual(family.title, try JSONDecoder().decode(Titled.self, from: try appFile(id)).title)
            XCTAssertEqual(family.title, try Export.load(id).title, id)
        }
    }

    func testACopyThatIsNotThePinnedOneIsNotRead() throws {
        let bytes = try appFile("bell-v-carter")
        XCTAssertNotNil(CourtFamilies.verified(bytes, id: "bell-v-carter", manifest: try manifest()))
        var changed = bytes
        changed.append(0x20)
        XCTAssertNil(CourtFamilies.verified(changed, id: "bell-v-carter", manifest: try manifest()))
        // The right bytes under another family's name are not that family.
        XCTAssertNil(CourtFamilies.verified(bytes, id: "roach-v-roach", manifest: try manifest()))
    }

    func testEachFamilyOpensThroughTheAppsPathAsItsExportSays() async throws {
        var stopped = 0
        for id in Self.order {
            let family = try XCTUnwrap(CourtFamilies.load(id), id)
            let export = try Export.load(id)
            let opened = try await FamilySession.openCourtFamily(family, directory: temporary(id))
            XCTAssertEqual(opened.verdict, .verified, id)
            let moments = opened.snapshot.moments
            XCTAssertEqual(moments.filter(\.settled).map(\.id), export.deaths.filter(\.settled).map(\.person), id)
            let firstStopped = export.deaths.first { !$0.settled }
            XCTAssertEqual(moments.first { !$0.settled }?.id, firstStopped?.person, id)
            XCTAssertEqual(moments.first { !$0.settled }?.refusalCodes, firstStopped?.codes, id)
            if firstStopped != nil { stopped += 1 }
        }
        // Bell, Brittain, Hughes, Jones and Payton each stop a death.
        XCTAssertEqual(stopped, 5)
    }

    func testOwnersThatDifferFromTheExportAreNotVerified() async throws {
        let family = try XCTUnwrap(CourtFamilies.load("roach-v-roach"))
        let opened = try await FamilySession.openCourtFamily(family, directory: temporary("roach"))
        XCTAssertEqual(opened.verdict, .verified)
        var wrong = family
        let date = try XCTUnwrap(wrong.expected.keys.first)
        wrong.expected[date] = Array((wrong.expected[date] ?? []).dropLast())
        let again = try await FamilySession.openCourtFamily(wrong, directory: temporary("roach-wrong"))
        XCTAssertNotEqual(again.verdict, .verified)
    }

    func testTheSessionOpensACourtFamilyAndComesBackToReed() async throws {
        let session = FamilySession(workRoot: temporary("session"))
        await session.open()
        XCTAssertEqual(session.courtID, CourtFamilies.reed)
        XCTAssertTrue(session.canEdit)

        await session.openCourt("bell-v-carter")
        XCTAssertEqual(session.courtID, "bell-v-carter")
        XCTAssertEqual(session.familyTitle, "Bell v. Carter (Ga. 1912)")
        XCTAssertTrue(session.verified)
        XCTAssertEqual(session.moment?.settled, false)
        XCTAssertFalse(session.snapshot?.moments.contains(where: \.settled) ?? true)
        // Edits and Undo replay Reed's store, so only Reed takes them.
        XCTAssertFalse(session.canEdit)

        await session.openCourt("jones-v-alexander")
        XCTAssertEqual(session.moment?.settled, true)
        XCTAssertEqual(session.snapshot?.moments.filter { !$0.settled }.count, 1)

        await session.openCourt(CourtFamilies.reed)
        XCTAssertEqual(session.courtID, CourtFamilies.reed)
        XCTAssertEqual(session.familyTitle, "Reed v. Norman (Ga. 1924)")
        XCTAssertTrue(session.canEdit)
        XCTAssertTrue(session.verified)
    }
}
