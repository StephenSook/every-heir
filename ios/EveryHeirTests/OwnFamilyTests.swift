import EveryHeirCore
import Foundation
import PDFKit
import XCTest

@testable import EveryHeir

/// "Start your own family", as the web's OwnFamilyForm runs it: the same checks in the same order
/// with the same words, the same calls in the same order, and the engine's shares for the family
/// vectors/from-empty.json enters, read back by name.
@MainActor
final class OwnFamilyTests: XCTestCase {
    private struct Vector: Decodable {
        struct Step: Decodable {
            struct Args: Decodable {
                let id: String?
                let name: String?
            }
            let call: String
            let args: Args
            let expect: [String: AnyDecodable]
        }
        let steps: [Step]
    }

    /// Only the shapes this test reads: a string or a map of strings, anything else skipped.
    private enum AnyDecodable: Decodable {
        case text(String)
        case map([String: String])
        case other

        init(from decoder: Decoder) throws {
            let c = try decoder.singleValueContainer()
            if let s = try? c.decode(String.self) {
                self = .text(s)
            } else if let m = try? c.decode([String: String].self) {
                self = .map(m)
            } else {
                self = .other
            }
        }
    }

    private func vector() throws -> Vector {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "vectors", withExtension: nil), "no vectors folder")
            .appendingPathComponent("from-empty.json")
        return try JSONDecoder().decode(Vector.self, from: Data(contentsOf: url))
    }

    /// The from-empty family as a person enters it on the form: the same names, dates, marriage
    /// and child links, each link answered yes.
    private func fromEmpty() -> OwnFamilyEntry {
        var e = OwnFamilyEntry()
        e.holder = "decedent"
        e.tract = "the home place"
        e.share = "1/1"
        e.death = "2010-05-01"
        for (name, evidence, day) in [
            ("spouse", OwnFamilyEntry.Evidence.alive, "2015-01-01"),
            ("child 1", .alive, "2015-01-01"),
            ("child 2", .died, "2004-02-01"),
            ("grandchild 1", .alive, "2015-01-01"),
        ] {
            e.addHeir()
            let id = e.heirs.last!.id
            e.rename(id, to: name)
            e.heirs[e.heirs.count - 1].evidence = evidence
            e.heirs[e.heirs.count - 1].day = day
        }
        let id = Dictionary(uniqueKeysWithValues: e.heirs.map { ($0.name, $0.id) })
        e.addMarriage()
        e.marry(e.marriages[0].id, spouse: id["spouse"]!)
        e.marriages[0].sex = "F"
        for (child, parent) in [
            (id["child 1"]!, OwnFamilyEntry.holderID), (id["child 2"]!, OwnFamilyEntry.holderID),
            (id["grandchild 1"]!, id["child 2"]!),
        ] {
            e.addChildLink()
            let link = e.children.last!.id
            e.relink(link, child: child, parent: parent)
            e.answer(link, eligible: true)
        }
        return e
    }

    /// A first holder who died in 1950, a widow and a child who outlived them, the child linked yes.
    private func widowAndChild(_ election: String) -> OwnFamilyEntry {
        var e = OwnFamilyEntry()
        e.holder = "a first holder"
        e.tract = "the home place"
        e.share = "1/1"
        e.death = "1950-05-01"
        for name in ["a widow", "a child"] {
            e.addHeir()
            e.rename(e.heirs.last!.id, to: name)
            e.heirs[e.heirs.count - 1].evidence = .alive
            e.heirs[e.heirs.count - 1].day = "1955-01-01"
        }
        e.addMarriage()
        e.marry(e.marriages[0].id, spouse: e.heirs[0].id)
        e.marriages[0].sex = "F"
        e.election = election
        e.addChildLink()
        e.relink(e.children[0].id, child: e.heirs[1].id, parent: OwnFamilyEntry.holderID)
        e.answer(e.children[0].id, eligible: true)
        return e
    }

    /// A holder who died 2010-05-01 holding 1/9223372036854775807, and two children who outlived
    /// them. The Python engine settles it into halves, then raises ShareRangeError reading the
    /// tract's owners: each child's 1/18446744073709551614 does not fit 64 bits.
    private func pastSixtyFourBits() -> OwnFamilyEntry {
        var e = OwnFamilyEntry()
        e.holder = "a first holder"
        e.tract = "the home place"
        e.share = "1/9223372036854775807"
        e.death = "2010-05-01"
        for name in ["child 1", "child 2"] {
            e.addHeir()
            e.rename(e.heirs.last!.id, to: name)
            e.heirs[e.heirs.count - 1].evidence = .alive
            e.heirs[e.heirs.count - 1].day = "2015-01-01"
            e.addChildLink()
            e.relink(e.children.last!.id, child: e.heirs.last!.id, parent: OwnFamilyEntry.holderID)
            e.answer(e.children.last!.id, eligible: true)
        }
        return e
    }

    private func shares(_ session: FamilySession, asOf: String = "1950-05-01") async throws -> [String: String] {
        let db = try XCTUnwrap(session.database)
        let rows = try await db.read { tx in try StoreHoldings.owners(of: "tract", asOf: asOf, in: tx) }
        return Dictionary(uniqueKeysWithValues: rows.map { ($0.name, "\($0.num)/\($0.den)") })
    }

    private func session() -> (FamilySession, URL) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("own-\(UUID().uuidString)")
        return (FamilySession(workRoot: root), root)
    }

    func testTheFormChecksInTheWebsOrderWithItsWords() {
        XCTAssertEqual(OwnFamilyEntry().check(electionEras: []), .incomplete)
        let good = fromEmpty()
        guard case .ready = good.check(electionEras: []) else { return XCTFail("the from-empty family did not check") }

        var e = good
        e.heirs[0].name = "  "
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.namesMessage))
        e = good
        e.tract = " "
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.namesMessage))
        e = good
        e.death = "May 1, 2010"
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.deathMessage))
        e.share = "one"
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.deathMessage), "death is checked first")
        e = good
        e.share = "one"
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.shareMessage))
        e = good
        e.heirs[1].day = "2015/01/01"
        XCTAssertEqual(e.check(electionEras: []), .message(OwnFamilyEntry.dayMessage))

        // A link not answered yes stops it before any call, ahead of a date that is not a day.
        e = good
        e.answer(e.children[1].id, eligible: false)
        XCTAssertEqual(e.check(electionEras: []), .refused("child_not_eligible"))
        e.death = "2010-02-30"
        XCTAssertEqual(e.check(electionEras: []), .refused("child_not_eligible"))
        e = good
        e.answer(e.children[2].id, eligible: nil)
        XCTAssertEqual(e.check(electionEras: []), .refused("inheritance_unconfirmed"))
        e = good
        e.death = "2010-02-30"
        XCTAssertEqual(e.check(electionEras: []), .refused("bad_value"))
        // An heir's date that is not a day stops at that heir's call, after the calls before it.
        e = good
        e.heirs[0].day = "0000-01-01"
        guard case .ready(let late) = e.check(electionEras: []) else { return XCTFail("stopped before any call") }
        XCTAssertEqual(late.stop, "bad_value")
        XCTAssertEqual(late.entries.count, 2, "the first holder and the holding")
        e = good
        e.death = "2010-05-01 to 2010-06-30"
        guard case .ready(let calls) = e.check(electionEras: []) else { return XCTFail("a range did not check") }
        guard case .person(let holder)? = calls.entries.first else { return XCTFail("no first holder") }
        XCTAssertEqual(holder.died?.to.description, "2010-06-30")
    }

    func testTheCallsAreTheWebsInItsOrder() throws {
        let e = fromEmpty()
        guard case .ready(let calls) = e.check(electionEras: []) else { return XCTFail("did not check") }
        let id = Dictionary(uniqueKeysWithValues: e.heirs.map { ($0.name, $0.id) })
        let day = { (s: String) in CivilDate(iso: s)! }
        let x = OwnFamilyEntry.holderID
        XCTAssertEqual(
            calls.entries,
            [
                .person(
                    Edit.Person(id: x, name: "decedent", died: Edit.DateRange(from: day("2010-05-01"), to: day("2010-05-01")))),
                .holding(Edit.Holding(person: x, tract: "tract", tractName: "the home place", num: "1", den: "1")),
                .person(Edit.Person(id: id["spouse"]!, name: "spouse", aliveOn: day("2015-01-01"), sex: "F")),
                .person(Edit.Person(id: id["child 1"]!, name: "child 1", aliveOn: day("2015-01-01"))),
                .person(
                    Edit.Person(
                        id: id["child 2"]!, name: "child 2", died: Edit.DateRange(from: day("2004-02-01"), to: day("2004-02-01")))),
                .person(Edit.Person(id: id["grandchild 1"]!, name: "grandchild 1", aliveOn: day("2015-01-01"))),
                .marriage(a: x, b: id["spouse"]!),
                .child(child: id["child 1"]!, parent: x),
                .child(child: id["child 2"]!, parent: x),
                .child(child: id["grandchild 1"]!, parent: id["child 2"]!),
            ])
    }

    func testTheRowsClearAnswersAndLinksAsTheWebDoes() {
        var e = fromEmpty()
        let child2 = e.heirs[2].id
        e.rename(child2, to: "child two")
        XCTAssertEqual(e.children.map(\.eligible), [true, nil, nil], "a renamed person's links need a new answer")
        e.marry(e.marriages[0].id, spouse: e.heirs[1].id)
        XCTAssertEqual(e.marriages[0].sex, "", "a changed spouse needs their sex again")
        e.removeHeir(child2)
        XCTAssertEqual(e.children.count, 1, "removing an heir removes their links")
        XCTAssertEqual(
            e.question(e.children[0]),
            "Is child 1 a birth child able to inherit from decedent: not adopted out, not born outside the marriage"
                + " without proof, not the parent's killer?")
        e.addHeir()
        e.rename(e.heirs.last!.id, to: "child 1")
        XCTAssertEqual(e.options(includeHolder: false).map(\.label), ["spouse", "child 1 (2)", "grandchild 1", "child 1 (4)"])
        XCTAssertEqual(e.options(includeHolder: true).first?.label, "decedent")
    }

    func testTheElectionIsAskedOnlyWhenTheWebAsksIt() {
        let era = [OwnFamilyEntry.ElectionEra(start: "1900-01-01", end: "2010-06-01")]
        var e = fromEmpty()
        XCTAssertTrue(e.electionNeeded(eras: era))
        XCTAssertFalse(e.electionNeeded(eras: []))
        XCTAssertFalse(e.electionNeeded(eras: [.init(start: "2010-05-02", end: nil)]), "the era starts after the death")
        XCTAssertFalse(e.electionNeeded(eras: [.init(start: "1900-01-01", end: "2010-05-01")]), "the era ended")
        e.marriages[0].sex = "M"
        XCTAssertFalse(e.electionNeeded(eras: era), "no wife survives")
        e = fromEmpty()
        e.election = "dower"
        guard case .ready(let calls) = e.check(electionEras: era), case .person(let holder) = calls.entries[0] else {
            return XCTFail("did not check")
        }
        XCTAssertEqual(holder.spouseElection, "dower")
        guard case .ready(let none) = e.check(electionEras: []), case .person(let unasked) = none.entries[0] else {
            return XCTFail("did not check")
        }
        XCTAssertNil(unasked.spouseElection, "an election the form does not ask is not sent")
    }

    /// The web e2e's fillOwnFamily, each edit as the form makes it: Parent, Home tract, 1/1, died
    /// 2010-05-01; Child and Spouse known alive on 2015-01-01; Spouse married to Parent, female;
    /// Child linked to Parent, its question not yet answered.
    private func webFamily() -> OwnFamilyEntry {
        var e = OwnFamilyEntry()
        e.rename(OwnFamilyEntry.holderID, to: "Parent")
        e.tract = "Home tract"
        e.share = "1/1"
        e.death = "2010-05-01"
        for name in ["Child", "Spouse"] { addHeir(&e, name, .alive, "2015-01-01") }
        e.addMarriage()
        e.marry(e.marriages[0].id, spouse: id(e, "Spouse"))
        e.marriages[0].sex = "F"
        e.addChildLink()
        e.relink(e.children[0].id, child: id(e, "Child"), parent: OwnFamilyEntry.holderID)
        return e
    }

    /// Adds an heir and fills the row in the page's order: name, survival evidence, date.
    private func addHeir(_ e: inout OwnFamilyEntry, _ name: String, _ evidence: OwnFamilyEntry.Evidence, _ day: String) {
        e.addHeir()
        let i = e.heirs.count - 1
        e.rename(e.heirs[i].id, to: name)
        e.heirs[i].evidence = evidence
        e.heirs[i].day = day
    }

    private func id(_ e: OwnFamilyEntry, _ name: String) -> String { e.heirs.first { $0.name == name }!.id }
    private func index(_ e: OwnFamilyEntry, _ name: String) -> Int { e.heirs.firstIndex { $0.name == name }! }

    /// The web's "does not ask the election when the engine will refuse survivorship" (b3da83e).
    func testTheElectionIsNotAskedWhenTheEngineWillRefuseSurvivorship() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-01-01 to 1950-12-31"
        let child = index(e, "Child")
        e.heirs[child].evidence = .died
        e.heirs[child].day = "1950-06-01"
        e.answer(e.children[0].id, eligible: true)
        let wife = index(e, "Spouse")
        e.rename(e.heirs[wife].id, to: "Wife")
        e.heirs[wife].day = "1960-01-01"
        addHeir(&e, "Grandchild", .alive, "1960-01-01")
        e.addChildLink()
        e.relink(e.children[1].id, child: id(e, "Grandchild"), parent: e.heirs[child].id)
        e.answer(e.children[1].id, eligible: true)

        XCTAssertTrue(e.submittable)
        XCTAssertFalse(e.electionNeeded(eras: eras))
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        guard case .refused(let card)? = await session.startOwn(e, eras: eras) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "survivorship_unclear")
        XCTAssertEqual(card.reason, "The record does not show whether someone outlived the person who died.")
    }

    /// An heir who dies from 1998 on with no spouse and no child entered: the form can't enter the
    /// first holder's own parents, but an heir's brother or sister is another child of the holder,
    /// so the nearest-degree rule gives the share to the surviving sibling.
    func testAnHeirWithNoSpouseOrChildPassesTheShareToTheSurvivingSibling() async throws {
        let eras = try await FamilySession.electionEras()
        var e = OwnFamilyEntry()
        e.rename(OwnFamilyEntry.holderID, to: "Parent")
        e.tract = "Home tract"
        e.share = "1/1"
        e.death = "2010-05-01"
        addHeir(&e, "Child 1", .died, "2012-06-01")
        addHeir(&e, "Child 2", .alive, "2015-01-01")
        for child in ["Child 1", "Child 2"] {
            e.addChildLink()
            e.relink(e.children.last!.id, child: id(e, child), parent: OwnFamilyEntry.holderID)
            e.answer(e.children.last!.id, eligible: true)
        }
        XCTAssertTrue(e.submittable)
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let result = await session.startOwn(e, eras: eras)
        XCTAssertEqual(result, .shown)

        let first = try await shares(session, asOf: "2010-05-01")
        XCTAssertEqual(first, ["Child 1": "1/2", "Child 2": "1/2"])
        let later = try await shares(session, asOf: "2012-06-01")
        XCTAssertEqual(later, ["Child 2": "1/1"])
        let plan = try XCTUnwrap(session.snapshot?.plans.first { $0.decedent == id(e, "Child 1") })
        XCTAssertEqual(plan.shares.map(\.quote), [Settle.siblingsQuote])
    }

    /// The web's "refuses the same spouse in two marriages before working out shares" (cbe14c6).
    func testTheSameSpouseInTwoMarriagesIsRefusedBeforeWorkingOutShares() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        let wife = id(e, "Spouse")
        e.rename(wife, to: "Wife")
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        e.marriages[0].sex = "M"
        e.addMarriage()
        e.marry(e.marriages[1].id, spouse: wife)
        e.marriages[1].sex = "F"

        // The page's words since 7ca398b: the two people in the marriage, the partner first.
        let message = "Parent and Wife are in more than one marriage row. Enter each marriage once."
        XCTAssertEqual(e.duplicateMarriage, message)
        XCTAssertFalse(e.electionNeeded(eras: eras), "no election is asked")
        XCTAssertEqual(e.check(electionEras: eras), .message(message))
        var empty = e
        empty.tract = ""
        XCTAssertFalse(empty.complete)
        XCTAssertTrue(empty.submittable, "the press reports it even with a field empty, as the page does")
        XCTAssertEqual(empty.check(electionEras: eras), .message(message))
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let result = await session.startOwn(e, eras: eras)
        XCTAssertEqual(result, .message(message))
        XCTAssertFalse(FileManager.default.fileExists(atPath: root.path), "nothing reaches the engine")

        e.marriages[0].sex = "F"
        e.removeMarriage(e.marriages[1].id)
        XCTAssertNil(e.duplicateMarriage)
        XCTAssertTrue(e.electionNeeded(eras: eras))
    }

    /// The web's "keeps the widow election while the death date is retyped" (3c02e6c).
    func testTheWidowsElectionStaysWhileADateIsRetyped() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        e.election = "dower"
        e.death = "1950-05-0"
        XCTAssertFalse(e.electionNeeded(eras: eras))
        e.death = "1950-05-02"
        XCTAssertTrue(e.electionNeeded(eras: eras))
        XCTAssertEqual(e.election, "dower")
        // The same while the widow's evidence date is cleared and typed again.
        let wife = index(e, "Spouse")
        for day in ["", "2", "2015-01-0", "2015-01-01"] { e.heirs[wife].day = day }
        XCTAssertEqual(e.election, "dower")

        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let shown = await session.startOwn(e, eras: eras)
        XCTAssertEqual(shown, .shown)
        XCTAssertEqual(session.moment?.asOf.description, "1950-05-02")
    }

    /// The web's "keeps the widow election when a non-qualifying spouse changes" (ca7bef9, b3da83e).
    func testTheWidowsElectionStaysWhenASpouseWhoNeverQualifiedChanges() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        let wife = index(e, "Spouse")
        e.rename(e.heirs[wife].id, to: "Wife")
        e.heirs[wife].day = "1960-01-01"
        addHeir(&e, "Husband", .died, "1940-01-01")
        e.addMarriage()
        e.marry(e.marriages[1].id, spouse: id(e, "Husband"))
        e.marriages[1].sex = "M"

        e.election = "dower"
        e.heirs[index(e, "Husband")].day = "1945-01-01"
        XCTAssertEqual(e.election, "dower")
        e.death = "1950-06-01"
        XCTAssertEqual(e.election, "dower")

        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let shown = await session.startOwn(e, eras: eras)
        XCTAssertEqual(shown, .shown)
        XCTAssertEqual(session.moment?.asOf.description, "1950-06-01")
    }

    /// The web's "clears the widow election when the spouse changes" (b3da83e).
    func testTheWidowsElectionClearsWhenTheSpouseChanges() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        addHeir(&e, "Second spouse", .alive, "1951-01-01")
        addHeir(&e, "Other spouse", .died, "1949-01-01")
        e.addMarriage()
        e.marry(e.marriages[1].id, spouse: id(e, "Other spouse"))
        e.marriages[1].sex = "F"
        e.election = "dower"

        e.marry(e.marriages[0].id, spouse: id(e, "Second spouse"))
        XCTAssertFalse(e.electionNeeded(eras: eras))
        e.marriages[0].sex = "F"
        XCTAssertTrue(e.electionNeeded(eras: eras))
        XCTAssertEqual(e.election, "")
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        guard case .refused(let card)? = await session.startOwn(e, eras: eras) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "election_unknown")
    }

    /// The web's "clears the widow election when a different spouse qualifies" (b3da83e).
    func testTheWidowsElectionClearsWhenADifferentSpouseQualifies() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        let firstWife = index(e, "Spouse")
        e.rename(e.heirs[firstWife].id, to: "First wife")
        addHeir(&e, "Second spouse", .died, "1949-01-01")
        let second = index(e, "Second spouse")
        e.addMarriage()
        e.marry(e.marriages[1].id, spouse: e.heirs[second].id)
        e.marriages[1].sex = "F"

        e.election = "dower"
        e.tract = "Updated tract"
        e.rename(e.heirs[firstWife].id, to: "First wife renamed")
        XCTAssertEqual(e.election, "dower")

        e.heirs[firstWife].day = "1949-01-01"
        e.heirs[firstWife].evidence = .died
        XCTAssertFalse(e.electionNeeded(eras: eras))
        e.heirs[second].evidence = .alive
        e.heirs[second].day = "1951-01-01"
        XCTAssertTrue(e.electionNeeded(eras: eras))
        XCTAssertEqual(e.election, "")
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        guard case .refused(let card)? = await session.startOwn(e, eras: eras) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "election_unknown")
    }

    /// The marriage calls only, in order.
    private func marriages(_ calls: OwnFamilyEntry.Calls) -> [StoreEntry.Call] {
        calls.entries.filter {
            if case .marriage = $0 { return true }
            return false
        }
    }

    /// The web's "Married to" (9af67cf): a new row is married to the first holder, a marriage to
    /// an heir is sent with that heir, and the first holder's own death counts only their marriages.
    func testAMarriageToAnHeirIsSentWithThatHeirAndLeftOutOfTheFirstHoldersDeath() {
        var e = webFamily()
        e.answer(e.children[0].id, eligible: true)
        addHeir(&e, "Child's widow", .alive, "2015-01-01")
        e.addMarriage()
        let row = e.marriages[1].id
        XCTAssertEqual(e.marriages[1].partner, OwnFamilyEntry.holderID, "a new row is married to the first holder")
        e.marry(row, partner: id(e, "Child"))
        e.marry(row, spouse: id(e, "Child's widow"))
        e.marriages[1].sex = "F"
        XCTAssertEqual(e.status(eras: [])?.spouses.map(\.id), [id(e, "Spouse")])
        guard case .ready(let calls) = e.check(electionEras: []) else { return XCTFail("did not check") }
        XCTAssertEqual(marriages(calls), [
            .marriage(a: OwnFamilyEntry.holderID, b: id(e, "Spouse")),
            .marriage(a: id(e, "Child"), b: id(e, "Child's widow")),
        ])
    }

    /// The web's duplicate check (7ca398b): the two people in a marriage, in either order. One
    /// person can be in two marriages to different people, such as a widow of two husbands.
    func testAMarriageIsEnteredTwiceOnlyWhenTheSameTwoPeopleAreInIt() {
        var e = webFamily()
        addHeir(&e, "Second husband", .died, "2005-01-01")
        e.addMarriage()
        e.marry(e.marriages[1].id, partner: id(e, "Second husband"))
        e.marry(e.marriages[1].id, spouse: id(e, "Spouse"))
        e.marriages[1].sex = "F"
        XCTAssertNil(e.duplicateMarriage, "a widow of two husbands is in two marriages")
        e.addMarriage()
        e.marry(e.marriages[2].id, partner: id(e, "Spouse"))
        e.marry(e.marriages[2].id, spouse: id(e, "Second husband"))
        XCTAssertEqual(
            e.duplicateMarriage, "Spouse and Second husband are in more than one marriage row. Enter each marriage once.")
        e.removeMarriage(e.marriages[2].id)
        e.rename(OwnFamilyEntry.holderID, to: "")
        e.addMarriage()
        e.marry(e.marriages[2].id, spouse: id(e, "Spouse"))
        XCTAssertEqual(
            e.duplicateMarriage, "First holder and Spouse are in more than one marriage row. Enter each marriage once.",
            "an unnamed first holder is the page's \"First holder\"")
    }

    /// The page's "Choose the same sex for <name> in each marriage." (7ca398b).
    func testASpouseInTwoMarriagesHasTheSameSexInBoth() {
        var e = webFamily()
        e.answer(e.children[0].id, eligible: true)
        addHeir(&e, "Second husband", .died, "2005-01-01")
        e.addMarriage()
        e.marry(e.marriages[1].id, partner: id(e, "Second husband"))
        e.marry(e.marriages[1].id, spouse: id(e, "Spouse"))
        e.marriages[1].sex = "M"
        XCTAssertEqual(e.check(electionEras: []), .message("Choose the same sex for Spouse in each marriage."))
        e.marriages[1].sex = "F"
        guard case .ready = e.check(electionEras: []) else { return XCTFail("the same sex did not check") }
    }

    /// The page's "A marriage needs two different people." (9af67cf).
    func testAMarriageNeedsTwoDifferentPeople() {
        var e = webFamily()
        e.answer(e.children[0].id, eligible: true)
        e.marry(e.marriages[0].id, partner: id(e, "Spouse"))
        XCTAssertEqual(e.check(electionEras: []), .message("A marriage needs two different people."))
    }

    /// Removing an heir removes the marriages they are in on either side, as the page does.
    func testRemovingAnHeirRemovesEveryMarriageTheyAreIn() {
        var e = webFamily()
        addHeir(&e, "Child's widow", .alive, "2015-01-01")
        e.addMarriage()
        e.marry(e.marriages[1].id, partner: id(e, "Child"))
        e.marry(e.marriages[1].id, spouse: id(e, "Child's widow"))
        e.removeHeir(id(e, "Child"))
        XCTAssertEqual(e.marriages.map(\.spouse), [id(e, "Spouse")])
    }

    /// The web's 2c8c1f7: an heir's marriage entered twice doesn't hide the first holder's widow
    /// or the election question, though the form still stops before working out shares.
    func testAnHeirsMarriageEnteredTwiceLeavesTheFirstHoldersElectionAsked() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        addHeir(&e, "Child's wife", .alive, "1960-01-01")
        for _ in 0..<2 {
            e.addMarriage()
            let row = e.marriages[e.marriages.count - 1].id
            e.marry(row, partner: id(e, "Child"))
            e.marry(row, spouse: id(e, "Child's wife"))
            e.marriages[e.marriages.count - 1].sex = "F"
        }
        let message = "Child and Child's wife are in more than one marriage row. Enter each marriage once."
        XCTAssertEqual(e.duplicateMarriage, message)
        XCTAssertTrue(e.electionNeeded(eras: eras))
        XCTAssertEqual(e.check(electionEras: eras), .message(message))
    }

    /// The web's 40ef0b5: a second row whose spouse is chosen before its "Married to" gives the
    /// first holder two widows for a moment. The answer comes back once the row is the heir's.
    func testTheWidowsElectionStaysWhileASecondRowIsTheFirstHoldersForAMoment() async throws {
        let eras = try await FamilySession.electionEras()
        var e = webFamily()
        e.death = "1950-05-01"
        e.answer(e.children[0].id, eligible: true)
        e.election = "dower"
        addHeir(&e, "Child's wife", .alive, "1960-01-01")
        e.addMarriage()
        let row = e.marriages[1].id
        e.marry(row, spouse: id(e, "Child's wife"))
        e.marriages[1].sex = "F"
        XCTAssertFalse(e.electionNeeded(eras: eras), "two widows: the engine refuses two_spouses")
        e.marry(row, partner: id(e, "Child"))
        XCTAssertTrue(e.electionNeeded(eras: eras))
        XCTAssertEqual(e.election, "dower")
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let shown = await session.startOwn(e, eras: eras)
        XCTAssertEqual(shown, .shown)
    }

    /// The eras the app reads with election_eras are the shipped rules-only store's Rule nodes that
    /// need one, as the engine's export of that store lists them.
    func testTheElectionErasAreTheStoresRules() async throws {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "export", withExtension: nil), "no export folder")
            .appendingPathComponent("rules-only.json")
        let export = try XCTUnwrap(try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        let store = try XCTUnwrap(export["store"] as? [String: Any])
        let nodes = try XCTUnwrap(store["nodes"] as? [[String: Any]])
        let want = nodes.filter { node in
            ((node["labels"] as? [String]) ?? []).contains("Rule")
                && ((node["properties"] as? [String: Any])?["requires_election"] as? Bool) == true
        }.compactMap { node -> OwnFamilyEntry.ElectionEra? in
            guard let dates = node["dates"] as? [String: Any], let start = dates["start"] as? String else { return nil }
            return OwnFamilyEntry.ElectionEra(start: start, end: dates["end_before"] as? String)
        }.sorted { $0.start < $1.start }
        XCTAssertFalse(want.isEmpty, "the store has no era that needs an election")
        let got = try await FamilySession.electionEras()
        XCTAssertEqual(got, want)

        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        XCTAssertNil(session.electionEras)
        await session.readElectionEras()
        XCTAssertEqual(session.electionEras, want)
        XCTAssertFalse(session.electionErasFailed)
    }

    /// A widow's election reaches the engine. What each answer gives is the engine's, from running
    /// this family through the Python engine: Unknown is election_unknown, a child's part halves the
    /// land with the child, and dower leaves the child the land.
    func testAWidowsElectionGoesToTheEngine() async throws {
        let eras = try await FamilySession.electionEras()
        XCTAssertTrue(widowAndChild("").electionNeeded(eras: eras))
        XCTAssertFalse(widowAndChild("").electionNeeded(eras: []), "no era needs it")
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        guard case .refused(let card)? = await session.startOwn(widowAndChild(""), eras: eras) else {
            return XCTFail("not refused")
        }
        XCTAssertEqual(card.code, "election_unknown")
        let childPart = await session.startOwn(widowAndChild("child_part"), eras: eras)
        XCTAssertEqual(childPart, .shown)
        let halves = try await shares(session)
        XCTAssertEqual(halves, ["a widow": "1/2", "a child": "1/2"])
        let dower = await session.startOwn(widowAndChild("dower"), eras: eras)
        XCTAssertEqual(dower, .shown)
        let whole = try await shares(session)
        XCTAssertEqual(whole, ["a child": "1/1"])
    }

    /// The court example keeps the 1899 split and stops at Rachel Norman Reed's death.
    func testTheCourtExampleGetsTheExportsOwners() async throws {
        let export = try Export.load("reed-v-norman")
        let names = Dictionary(uniqueKeysWithValues: export.facts.people.map { ($0.id, $0.name) })
        let asOf = try XCTUnwrap(export.facts.people.first { $0.id == "jj-reed" }?.died_to)
        let rows = try XCTUnwrap(export.expected[asOf])
        var entry = OwnFamilyEntry()
        entry.fill(from: try XCTUnwrap(CourtExample.read()))
        let eras = try await FamilySession.electionEras()
        XCTAssertTrue(entry.electionNeeded(eras: eras))
        entry.election = "child_part"
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let shown = await session.startOwn(entry, eras: eras)
        XCTAssertEqual(shown, .shown)
        let got = try await shares(session, asOf: asOf)
        XCTAssertEqual(got, Dictionary(uniqueKeysWithValues: rows.map { (names[$0.owner]!, "\($0.num)/\($0.den)") }))
        XCTAssertEqual(session.moment?.asOf.description, asOf)
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.moments.map(\.id), [OwnFamilyEntry.holderID, "rachel-norman-reed"])
        XCTAssertEqual(snapshot.moments.map(\.refusalCodes), [nil, ["no_heirs_in_scope"]])
        session.selected = try XCTUnwrap(snapshot.moments.firstIndex { $0.id == "rachel-norman-reed" })
        let read = try await session.worksheet()
        let worksheet = try XCTUnwrap(read)
        let heirDeathEnd = try XCTUnwrap(export.facts.people.first { $0.id == "rachel-norman-reed" }?.died_to)
        XCTAssertEqual(worksheet.asOf, heirDeathEnd)
        XCTAssertEqual(worksheet.owners.first { $0.id == "rachel-norman-reed" }?.share, got["Rachel Norman Reed"])
        XCTAssertEqual(worksheet.owners.first { $0.id == "rachel-norman-reed" }?.missing, [
            "Rachel Norman Reed's death is not worked out: No spouse or descendant of this person is entered here. "
                + "Add them to work out this death.",
            "Confirm the estate record and heirs.",
        ])
    }

    /// The court example with both 1920 deaths worked out: Rachel Norman Reed's death is a 1920
    /// range and J. C. Reed's falls inside it on 1920-06-01. The family opens on the range's last
    /// day, as the page does (vectors/opening-and-status.json), not on J. C. Reed's day, where
    /// Rachel Norman Reed's death leaves the owners unclear.
    private func overlappingRanges(share: String? = nil) throws -> OwnFamilyEntry {
        var entry = OwnFamilyEntry()
        entry.fill(from: try XCTUnwrap(CourtExample.read()))
        entry.election = "child_part"
        if let share { entry.share = share }
        let jc = index(entry, "J. C. Reed")
        entry.heirs[jc].evidence = .died
        entry.heirs[jc].day = "1920-06-01"
        addHeir(&entry, "a daughter of Rachel Norman Reed", .alive, "1923-01-27")
        addHeir(&entry, "a son of J. C. Reed", .alive, "1923-01-27")
        for (child, parent) in [("a daughter of Rachel Norman Reed", "Rachel Norman Reed"), ("a son of J. C. Reed", "J. C. Reed")] {
            entry.addChildLink()
            entry.relink(entry.children.last!.id, child: id(entry, child), parent: id(entry, parent))
            entry.answer(entry.children.last!.id, eligible: true)
        }
        return entry
    }

    func testAnOverlappingRangeOpensOnItsLastDay() async throws {
        let eras = try await FamilySession.electionEras()
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let shown = await session.startOwn(try overlappingRanges(), eras: eras)
        XCTAssertEqual(shown, .shown)
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.moments.map(\.id), [OwnFamilyEntry.holderID, "rachel-norman-reed", "jc-reed"])
        XCTAssertTrue(snapshot.moments.allSatisfy(\.settled))
        // The last death in the list is J. C. Reed's, and on its day Rachel Norman Reed's is unclear.
        XCTAssertFalse(try XCTUnwrap(snapshot.moments.last).unclearRanges.isEmpty)
        XCTAssertEqual(session.moment?.id, "rachel-norman-reed")
        XCTAssertEqual(session.moment?.asOf.description, "1920-12-31")
        XCTAssertEqual(session.moment?.unclearRanges, [])
        let got = try await shares(session, asOf: "1920-12-31")
        XCTAssertEqual(got, ["a daughter of Rachel Norman Reed": "1/2", "a son of J. C. Reed": "1/2"])
    }

    /// The form checks the owners on the date the family opens on before showing it. With a first
    /// share of 1/9223372036854775807 every death settles, but each owner's share on 1920-12-31
    /// does not fit 64 bits. J. C. Reed's day, the last in the list, is unclear and reads no owners,
    /// so a check there would let the family through.
    func testAnOverlappingRangeChecksTheOpeningSharesFit() async throws {
        let eras = try await FamilySession.electionEras()
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        guard case .refused(let card)? = await session.startOwn(try overlappingRanges(share: "1/9223372036854775807"), eras: eras)
        else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "share_arithmetic_out_of_range")
        // The opening date. 1899-12-31 overflows too, so only the date tells the two checks apart.
        XCTAssertEqual(card.detail, "a share of \(OwnFamilyEntry.tractID) on 1920-12-31 does not fit in 64 bits")
        XCTAssertFalse(session.isOwn)
    }

    func testTheFirstDeathWithoutHeirsStopsTheForm() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        var entry = fromEmpty()
        entry.heirs = []
        entry.marriages = []
        entry.children = []
        guard case .refused(let card)? = await session.startOwn(entry, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "no_heirs_in_scope")
        XCTAssertEqual(card.reason, "No spouse or descendant of this person is entered here. Add them to work out this death.")
        XCTAssertTrue(card.fix.isEmpty)
        XCTAssertNil(session.snapshot)
        XCTAssertFalse(session.isOwn)
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: root.path), [])
    }

    func testRefusedOwnStoreRetriesAndReportsIfItRemains() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("own-refused-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        var removals: [URL] = []
        let session = FamilySession(workRoot: root) { url in
            removals.append(url)
            throw CocoaError(.fileWriteNoPermission)
        }
        var entry = fromEmpty()
        entry.heirs = []
        entry.marriages = []
        entry.children = []

        guard case .refused(let card)? = await session.startOwn(entry, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "no_heirs_in_scope")
        let directory = try XCTUnwrap(removals.first)
        XCTAssertEqual(removals, [directory, directory])
        XCTAssertTrue(FileManager.default.fileExists(atPath: directory.appendingPathComponent("own-family.rl").path))
        XCTAssertEqual(session.cleanupNotice, "Facts entered last time could not be cleared from this phone.")
    }

    func testReplacingAnOwnStoreRetriesAndReportsIfItRemains() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("own-replaced-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        var removals: [URL] = []
        let session = FamilySession(workRoot: root) { url in
            removals.append(url)
            throw CocoaError(.fileWriteNoPermission)
        }
        let shown = await session.startOwn(fromEmpty(), eras: [])
        XCTAssertEqual(shown, .shown)
        let directory = try XCTUnwrap(FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: nil).first)

        await session.backToCourt()
        XCTAssertFalse(session.isOwn)
        XCTAssertEqual(session.stage, .ready(.verified))
        XCTAssertEqual(removals, [directory, directory])
        XCTAssertTrue(FileManager.default.fileExists(atPath: directory.appendingPathComponent("own-family.rl").path))
        XCTAssertEqual(session.cleanupNotice, "Facts entered last time could not be cleared from this phone.")
    }

    /// The from-empty family, worked out on the phone, gets the engine's era and owners, read by
    /// name, and its worksheet prints the engine's assumptions for each death.
    func testAnEnteredFamilyGetsTheEnginesShares() async throws {
        let v = try vector()
        var names: [String: String] = [:]
        for step in v.steps where step.call == "add_person" { names[step.args.id!] = step.args.name! }
        // The holdings step right after the settle: the home tract once x has settled. The vector's
        // later steps enter a second family on another tract.
        guard let at = v.steps.firstIndex(where: { $0.call == "settle" }), case .text(let era)? = v.steps[at].expect["era"],
            let last = v.steps[(at + 1)...].first(where: { $0.call == "holdings" }),
            case .map(let owners)? = last.expect["owners"]
        else { return XCTFail("the vector has no settle and holdings") }

        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let result = await session.startOwn(fromEmpty(), eras: [])
        XCTAssertEqual(result, .shown)
        XCTAssertTrue(session.isOwn)
        XCTAssertFalse(session.canEdit)
        XCTAssertEqual(session.engineLine, "RELATE 1.5.0 / RULES VERIFIED ON THIS PHONE")
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.tractName, "the home place")
        XCTAssertEqual(snapshot.plans.map(\.eraID), [era])
        let moment = try XCTUnwrap(session.moment)
        XCTAssertEqual(moment.asOf.description, "2010-05-01")
        let db = try XCTUnwrap(session.database)
        let rows = try await db.read { tx in try StoreHoldings.owners(of: "tract", asOf: "2010-05-01", in: tx) }
        XCTAssertEqual(
            Dictionary(uniqueKeysWithValues: rows.map { ($0.name, "\($0.num)/\($0.den)") }),
            Dictionary(uniqueKeysWithValues: owners.map { (names[$0.key]!, $0.value) }))

        let read = try await session.worksheet()
        let sheet = try XCTUnwrap(read)
        let privacy = "Private. This lists your family's owners. Share it only with your lawyer."
        XCTAssertTrue(sheet.own)
        XCTAssertEqual(sheet.text.components(separatedBy: "\n").first, privacy)
        let ownPDF = try XCTUnwrap(PDFDocument(data: sheet.pdf()))
        let firstPage = try XCTUnwrap(ownPDF.page(at: 0)?.string)
        XCTAssertTrue(firstPage.split(whereSeparator: \.isWhitespace).joined(separator: " ").hasPrefix(privacy))
        XCTAssertTrue(sheet.text.contains(Worksheet.deeds))
        let plan = try XCTUnwrap(snapshot.plans.first)
        for step in sheet.owners.flatMap(\.lines).flatMap(\.steps) {
            XCTAssertEqual(step.assumptions, plan.assumptions)
        }
        XCTAssertTrue(sheet.text.contains(Settle.linkAssumption(child: "child 1", parent: "decedent")))

        await session.backToCourt()
        XCTAssertFalse(session.isOwn)
        XCTAssertEqual(session.stage, .ready(.verified))
        XCTAssertEqual(session.engineLine, "RELATE 1.5.0 / VERIFIED ON THIS PHONE")
        XCTAssertTrue(session.canEdit)
        let readCourt = try await session.worksheet()
        let court = try XCTUnwrap(readCourt)
        XCTAssertFalse(court.own)
        XCTAssertFalse(court.text.contains(privacy))
        let courtPDF = try XCTUnwrap(PDFDocument(data: court.pdf()))
        XCTAssertFalse(try XCTUnwrap(courtPDF.string).contains(privacy))
        XCTAssertFalse(court.text.contains(Worksheet.deeds))
    }

    /// The engine's own refusal stops it: the card carries the catalog's words, the family shown
    /// stays, and the refused copy is gone from the phone.
    func testAnEngineRefusalLeavesTheFamilyShown() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        await session.open()
        let tract = try XCTUnwrap(session.snapshot?.tract)
        var e = fromEmpty()
        // The spouse is also entered as a child of the first holder: one line of descent.
        e.addChildLink()
        let link = e.children.last!.id
        e.relink(link, child: e.marriages[0].spouse, parent: OwnFamilyEntry.holderID)
        e.answer(link, eligible: true)
        guard case .refused(let card)? = await session.startOwn(e, eras: []) else {
            return XCTFail("the engine did not refuse")
        }
        XCTAssertEqual(card.code, "married_in_line")
        XCTAssertEqual(card.reason, session.refusals?.entry("married_in_line")?.reason)
        XCTAssertFalse(card.fix.isEmpty)
        XCTAssertFalse(session.isOwn)
        XCTAssertEqual(session.snapshot?.tract, tract)
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: root.path).count, 1, "the refused copy stayed")
    }

    /// Shares that settle but whose owners do not fit 64 bits stop with
    /// share_arithmetic_out_of_range, and the family shown before stays exactly as it was.
    func testOwnersPastSixtyFourBitsStopAndKeepTheFamilyShown() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        await session.open()
        let first = await session.startOwn(fromEmpty(), eras: [])
        XCTAssertEqual(first, .shown)
        let tract = try XCTUnwrap(session.snapshot?.tractName)
        let plans = try XCTUnwrap(session.snapshot?.plans.map(\.eraID))
        let links = session.ownLinks
        let owners = try await ownersByName(session)
        let kept = try FileManager.default.contentsOfDirectory(atPath: root.path).sorted()

        guard case .refused(let card)? = await session.startOwn(pastSixtyFourBits(), eras: []) else {
            return XCTFail("not refused")
        }
        XCTAssertEqual(card.code, "share_arithmetic_out_of_range")
        XCTAssertEqual(card.reason, session.refusals?.entry("share_arithmetic_out_of_range")?.reason)
        XCTAssertTrue(session.isOwn)
        XCTAssertEqual(session.snapshot?.tractName, tract)
        XCTAssertEqual(session.snapshot?.plans.map(\.eraID), plans)
        XCTAssertEqual(session.ownLinks, links)
        let after = try await ownersByName(session)
        XCTAssertEqual(after, owners)
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: root.path).sorted(), kept, "the refused copy stayed")
    }

    private func ownersByName(_ session: FamilySession) async throws -> [String: String] {
        let db = try XCTUnwrap(session.database)
        let asOf = try XCTUnwrap(session.moment).asOf.description
        let rows = try await db.read { tx in try StoreHoldings.owners(of: "tract", asOf: asOf, in: tx) }
        return Dictionary(uniqueKeysWithValues: rows.map { ($0.name, "\($0.num)/\($0.den)") })
    }

    /// The first refusal is the one the engine gives first: a death range that runs backwards
    /// stops at the first holder's call, ahead of an heir's date that is not a day.
    func testARefusalComesAtItsOwnCallInTheEnginesOrder() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        var e = fromEmpty()
        e.death = "2010-05-01 to 2010-04-30"
        e.heirs[0].day = "2010-02-30"
        guard case .refused(let first)? = await session.startOwn(e, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(first.code, "bad_date_range")
        e.death = "2010-05-01"
        guard case .refused(let late)? = await session.startOwn(e, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(late.code, "bad_value")
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: root.path), [], "a refused copy stayed")
    }

    /// The launch replay of the court family holds every other action until its family is shown:
    /// a family worked out during it would be replaced by the court family while still labelled
    /// as the entered one.
    func testAFamilyCannotBeStartedWhileTheCourtFamilyOpens() async throws {
        let (court, courtRoot) = session()
        defer { try? FileManager.default.removeItem(at: courtRoot) }
        await court.open()
        let courtTract = try XCTUnwrap(court.snapshot?.tractName)

        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        var during: FamilySession.OwnResult?? = .none
        session.afterOpenReplayForTests = { [self] in
            during = .some(await session.startOwn(fromEmpty(), eras: []))
        }
        await session.open()
        XCTAssertEqual(during, .some(nil), "a family was worked out while the court family opened")
        XCTAssertFalse(session.isOwn)
        XCTAssertEqual(session.snapshot?.tractName, courtTract)
        XCTAssertEqual(session.stage, .ready(.verified))
        XCTAssertFalse(session.busy)

        // Once the court family is shown, the same family works out.
        let after = await session.startOwn(fromEmpty(), eras: [])
        XCTAssertEqual(after, .shown)
        XCTAssertTrue(session.isOwn)
    }

    func testALinkNotAnsweredYesStopsWithTheWebsWords() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        var e = fromEmpty()
        e.answer(e.children[0].id, eligible: nil)
        guard case .refused(let card)? = await session.startOwn(e, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, "inheritance_unconfirmed")
        XCTAssertEqual(card.reason, "This person isn't confirmed as able to inherit from this parent.")
        XCTAssertEqual(
            card.fix,
            "Link them only if they're a birth child of this parent, not adopted out, not born outside the marriage"
                + " without proof, and not the parent's killer. The engine can't check these facts, so it doesn't work"
                + " out shares through this link.")
        XCTAssertFalse(FileManager.default.fileExists(atPath: root.path), "nothing was copied")
        e.share = "x"
        let message = await session.startOwn(e, eras: [])
        XCTAssertEqual(message, .message(OwnFamilyEntry.shareMessage))
    }

    func testAnsweringNoStopsTheOwnFamilyWithCatalogueCopy() async throws {
        let (session, root) = session()
        defer { try? FileManager.default.removeItem(at: root) }
        let code = "child_not_eligible"
        let copy = try XCTUnwrap(try Refusals.load().entry(code))
        var e = fromEmpty()
        e.answer(e.children[0].id, eligible: false)
        guard case .refused(let card)? = await session.startOwn(e, eras: []) else { return XCTFail("not refused") }
        XCTAssertEqual(card.code, code)
        XCTAssertEqual(card.reason, copy.reason)
        XCTAssertEqual(card.fix, copy.fix)
        XCTAssertNil(session.snapshot)
        XCTAssertFalse(FileManager.default.fileExists(atPath: root.path), "nothing was copied")
    }
}
