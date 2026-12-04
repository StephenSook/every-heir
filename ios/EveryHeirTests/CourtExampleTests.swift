import EveryHeirCore
import XCTest

@testable import EveryHeir

/// "Try the 1899 court death" fills the own-family form from the court family's export, as
/// web/src/ui/court-example.test.ts does: every value compared with the Reed and Roach exports.
final class CourtExampleTests: XCTestCase {
    private final class Marker {}

    /// The repo's data/export file, as the test bundle carries it.
    private func exported(_ name: String) throws -> Data {
        let folder = try XCTUnwrap(Bundle(for: Marker.self).url(forResource: "export", withExtension: nil))
        return try Data(contentsOf: folder.appendingPathComponent(name))
    }

    private func appManifest() throws -> String {
        let url = try XCTUnwrap(Bundle.main.url(forResource: "MANIFEST", withExtension: "sha256"))
        return String(decoding: try Data(contentsOf: url), as: UTF8.self)
    }

    func testTheBundledCourtExportIsTheRepoFileThatTheManifestPins() throws {
        let url = try XCTUnwrap(
            Bundle.main.url(forResource: "reed-v-norman", withExtension: "json"), "the app does not bundle the export")
        let bundled = try Data(contentsOf: url)
        XCTAssertEqual(bundled, try exported("reed-v-norman.json"))
        XCTAssertNil(StoreCheck.verify([UInt8](bundled), manifest: try appManifest(), path: CourtExample.path))
        XCTAssertEqual(CourtExample.read()?.holder, "J. J. Reed")
    }

    func testACopyTheManifestDoesNotPinIsNotRead() throws {
        let bundled = try exported("reed-v-norman.json")
        let manifest = try appManifest()
        XCTAssertEqual(CourtExample.verified(bundled, manifest: manifest)?.holder, "J. J. Reed")
        XCTAssertNil(CourtExample.verified(bundled + Data(" ".utf8), manifest: manifest))
    }

    func testFillsTheFormFromTheReedAndRoachExports() throws {
        for id in ["reed-v-norman", "roach-v-roach"] {
            let facts = try Export.load(id).facts
            let holding = try XCTUnwrap(facts.held.first, id)
            let people = Dictionary(uniqueKeysWithValues: facts.people.map { ($0.id, $0) })
            let holder = try XCTUnwrap(people[holding.person], id)
            let tract = try XCTUnwrap(facts.tracts.first { $0.id == holding.tract }, id)
            let spouses = facts.married.compactMap { $0.a == holder.id ? $0.b : $0.b == holder.id ? $0.a : nil }
            let children = facts.child_of.filter { $0.parent == holder.id }.map(\.child)
            var seen = Set<String>()
            let heirs = (spouses + children).filter { seen.insert($0).inserted }.map { id -> OwnFamilyEntry.Heir in
                let person = people[id]!
                if let from = person.died_from {
                    return OwnFamilyEntry.Heir(
                        id: id, name: person.name, evidence: .died, day: from,
                        diedTo: person.died_to == from ? nil : person.died_to)
                }
                return OwnFamilyEntry.Heir(id: id, name: person.name, evidence: .alive, day: person.alive_on ?? "")
            }

            let data = try exported("\(id).json")
            let example = try XCTUnwrap(CourtExample(json: data), id)
            XCTAssertEqual(example.holder, holder.name, id)
            XCTAssertEqual(example.tract, tract.name, id)
            XCTAssertEqual(example.share, "\(holding.num)/\(holding.den)", id)
            let ends = [holder.died_from, holder.died_to].compactMap { $0 }
            XCTAssertEqual(example.death, (ends.count == 2 && ends[0] != ends[1] ? ends : Array(ends.prefix(1))).joined(separator: " to "), id)
            XCTAssertEqual(example.heirs, heirs, id)
            XCTAssertEqual(example.marriages.map(\.spouse), spouses, id)
            XCTAssertEqual(example.marriages.map(\.sex), spouses.map { people[$0]?.sex ?? "" }, id)
            XCTAssertEqual(example.children, children, id)
        }
    }

    func testTheExampleReplacesTheFormAndLeavesTheElectionToAnswer() throws {
        let example = try XCTUnwrap(CourtExample.read())
        var entered = OwnFamilyEntry()
        entered.share = "1/3"
        entered.addHeir()
        entered.addMarriage()
        entered.election = "dower"
        var filled = entered
        filled.fill(from: example)
        XCTAssertEqual(filled.share, "1/1")
        XCTAssertEqual(filled.death, "1898-01-01 to 1899-12-31")
        XCTAssertEqual(filled.election, "")
        XCTAssertEqual(filled.heirs.map(\.id), ["rachel-norman-reed", "jc-reed"])
        // Row ids continue from the form's own, so a row added later never repeats one.
        XCTAssertEqual(filled.marriages, [OwnFamilyEntry.Marriage(id: "marriage-3", spouse: "rachel-norman-reed", sex: "F")])
        // The court record treats J. C. Reed as J. J. Reed's heir, so the link is answered yes.
        XCTAssertEqual(
            filled.children,
            [OwnFamilyEntry.ChildLink(id: "link-4", child: "jc-reed", parent: OwnFamilyEntry.holderID, eligible: true)])
        var added = filled
        added.addHeir()
        XCTAssertEqual(added.heirs.last?.id, "heir-5")

        // An answer given for this widow stays through a change of name; loading again asks again.
        var answered = filled
        answered.election = "child_part"
        answered.rename("jc-reed", to: "J. C. Reed, Jr.")
        XCTAssertEqual(answered.election, "child_part")
        answered.fill(from: example)
        XCTAssertEqual(answered.election, "")
    }
}
