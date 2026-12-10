import EveryHeirCore
import Foundation
import XCTest

@testable import EveryHeir

/// "Land in another state" as the sheet changes it: the same calls the sheet makes, then the family
/// worked out on the phone. The families are invented for these tests, as the state vectors are;
/// none is a real family. Each expected answer is the Python engine's for the same facts.
final class StateLandEntryTests: XCTestCase {
    private let holder = OwnFamilyEntry.holderID

    /// The tract's result on the date the sheet opens on.
    private func workOut(_ entry: OwnFamilyEntry, _ land: StateLandEntry) async throws -> StateWorksheet.Tract.Result {
        guard case .ready(let calls) = entry.check(electionEras: []) else {
            XCTFail("the form did not check: \(entry.check(electionEras: []))")
            throw CancellationError()
        }
        guard case .family(let family, let asOf) = land.family(entry, calls: calls) else {
            XCTFail("the state answers did not build a family")
            throw CancellationError()
        }
        let sheet = try await StateWorksheet.read(family, asOf: asOf)
        return try XCTUnwrap(sheet.tracts.first).result
    }

    private func codes(_ result: StateWorksheet.Tract.Result) -> [String] {
        if case .stopped(let stop, _) = result { return stop.codes }
        return []
    }

    private func shares(_ result: StateWorksheet.Tract.Result) -> [String: String] {
        guard case .owners(let owners, _, _) = result else { return [:] }
        return Dictionary(uniqueKeysWithValues: owners.map { ($0.id, $0.share) })
    }

    /// An heir added the way the sheet adds one, with its evidence.
    private func addHeir(_ name: String, alive day: String, to entry: inout OwnFamilyEntry) -> String {
        entry.addHeir()
        let id = entry.heirs.last!.id
        entry.rename(id, to: name)
        entry.heirs[entry.heirs.count - 1].evidence = .alive
        entry.heirs[entry.heirs.count - 1].day = day
        return id
    }

    private func marry(_ spouse: String, to entry: inout OwnFamilyEntry) {
        entry.addMarriage()
        let id = entry.marriages.last!.id
        entry.marry(id, spouse: spouse)
        entry.marriages[entry.marriages.count - 1].sex = "F"
    }

    private func link(child: String, parent: String, in entry: inout OwnFamilyEntry) {
        entry.addChildLink()
        let id = entry.children.last!.id
        entry.relink(id, child: child, parent: parent)
        entry.answer(id, eligible: true)
    }

    private func holderEntry(died: String) -> OwnFamilyEntry {
        var entry = OwnFamilyEntry()
        entry.rename(holder, to: "Holder")
        entry.tract = "Home tract"
        entry.share = "1/1"
        entry.death = died
        return entry
    }

    // MARK: - The first holder as a child (Codex review, finding 1)

    func testTheChildPickerOffersTheFirstHolder() {
        var entry = holderEntry(died: "2026-01-01")
        _ = addHeir("Parent", alive: "2026-12-01", to: &entry)
        XCTAssertTrue(StateFamilySheet.childOptions(entry).contains { $0.0 == holder && $0.1 == "Holder" })
    }

    /// Python gives al_estate_value_required for this family, since a parent survives. Removing the
    /// link to the parent takes the holder's estate answers, the parents answer among them, so the
    /// spouse can't take the tract on an answer given about the linked parent: Python then stops on
    /// state_survivorship_unconfirmed, and on al_parents_unconfirmed once only the rights and
    /// survival answers are given again.
    func testAnAlabamaHolderWithALivingParentStopsOnTheEstateValue() async throws {
        var entry = holderEntry(died: "2026-01-01")
        let spouse = addHeir("Spouse", alive: "2026-12-01", to: &entry)
        let parent = addHeir("Parent", alive: "2026-12-01", to: &entry)
        marry(spouse, to: &entry)
        link(child: holder, parent: parent, in: &entry)
        var land = StateLandEntry()
        land.setState("AL", entry: entry)
        land.born = [holder: "1940", spouse: "1945", parent: "1915"]
        land.complete[holder] = true
        land.rights[holder] = true
        land.parents[holder] = true
        land.survival[holder] = true
        let linked = try await workOut(entry, land)
        XCTAssertEqual(codes(linked), ["al_estate_value_required"])

        // Remove the link. It takes every complete-list answer and the holder's estate answers;
        // the complete list is given again, and nothing else.
        let old = entry
        land.removeChildLink(entry.children[0].id, in: &entry)
        land.follow(from: old, to: entry)
        XCTAssertNil(land.parents[holder])
        XCTAssertNil(land.rights[holder])
        XCTAssertNil(land.survival[holder])
        land.complete[holder] = true
        let unlinked = try await workOut(entry, land)
        XCTAssertEqual(codes(unlinked), ["state_survivorship_unconfirmed"])

        land.rights[holder] = true
        land.survival[holder] = true
        let unanswered = try await workOut(entry, land)
        XCTAssertEqual(codes(unanswered), ["al_parents_unconfirmed"])
    }

    /// Heir, marriage and child-link rows added and taken away before anything is chosen change
    /// nothing the estate answers were given about, as on the page.
    func testBlankRowsLeaveTheEstateAnswers() async throws {
        var entry = holderEntry(died: "2026-01-01")
        let spouse = addHeir("Spouse", alive: "2026-12-01", to: &entry)
        marry(spouse, to: &entry)
        var land = StateLandEntry()
        land.setState("SC", entry: entry)
        land.born = [holder: "1940", spouse: "1945"]
        land.complete[holder] = true
        land.rights[holder] = true

        func change(_ edit: (inout OwnFamilyEntry) -> Void) {
            let old = entry
            edit(&entry)
            land.follow(from: old, to: entry)
            XCTAssertEqual(land.rights[holder], true)
        }
        change { $0.addHeir() }
        change { $0.addMarriage() }
        change { $0.addChildLink() }
        change { $0.removeChildLink($0.children.last!.id) }
        change { $0.removeMarriage($0.marriages.last!.id) }
        change { $0.removeHeir($0.heirs.last!.id) }
        let result = try await workOut(entry, land)
        XCTAssertEqual(shares(result), [spouse: "1/1"])
    }

    // MARK: - Answers a change takes away (Codex review, finding 2)

    /// Florida: a No to the homestead question goes with the death date it answered.
    func testAFloridaHomesteadAnswerGoesWhenTheDeathDateChanges() async throws {
        var entry = holderEntry(died: "2024-06-01")
        let spouse = addHeir("Spouse", alive: "2025-01-01", to: &entry)
        let child = addHeir("Child", alive: "2025-01-01", to: &entry)
        marry(spouse, to: &entry)
        link(child: child, parent: holder, in: &entry)
        link(child: child, parent: spouse, in: &entry)
        var land = StateLandEntry()
        land.setState("FL", entry: entry)
        land.born = [holder: "1950", spouse: "1951", child: "1980"]
        land.complete = [holder: true, spouse: true]
        land.homestead[holder] = false
        let before = try await workOut(entry, land)
        XCTAssertEqual(shares(before), [spouse: "1/1"])

        let old = entry
        land.setDeath("2024-06-02", in: &entry)
        land.follow(from: old, to: entry)
        XCTAssertNil(land.homestead[holder])
        let after = try await workOut(entry, land)
        XCTAssertEqual(codes(after), ["fl_homestead_unknown"])
    }

    /// A Yes about South Carolina's usual shares is not an answer about Virginia's.
    func testSouthCarolinaToVirginiaTakesTheUsualSharesAnswer() async throws {
        var entry = holderEntry(died: "2026-01-01")
        let spouse = addHeir("Spouse", alive: "2026-12-01", to: &entry)
        marry(spouse, to: &entry)
        var land = StateLandEntry()
        land.setState("SC", entry: entry)
        land.born = [holder: "1940", spouse: "1945"]
        land.complete[holder] = true
        land.rights[holder] = true
        let southCarolina = try await workOut(entry, land)
        XCTAssertEqual(shares(southCarolina), [spouse: "1/1"])

        land.setState("VA", entry: entry)
        XCTAssertNil(land.rights[holder])
        let virginia = try await workOut(entry, land)
        XCTAssertEqual(codes(virginia), ["va_ordinary_shares_unconfirmed"])
    }

    /// North Carolina reads the usual-shares answer only with a surviving spouse, so an answer
    /// given before the marriage was entered goes when it is (the page's estate-facts rule).
    func testAMarriageTakesTheNorthCarolinaUsualSharesAnswer() async throws {
        var entry = holderEntry(died: "2026-01-01")
        let child = addHeir("Child", alive: "2026-12-01", to: &entry)
        let spouse = addHeir("Spouse", alive: "2026-12-01", to: &entry)
        link(child: child, parent: holder, in: &entry)
        var land = StateLandEntry()
        land.setState("NC", entry: entry)
        land.born = [holder: "1940", child: "1970", spouse: "1945"]
        land.complete[holder] = true
        land.rights[holder] = true
        let unmarried = try await workOut(entry, land)
        XCTAssertEqual(shares(unmarried), [child: "1/1"])

        let old = entry
        marry(spouse, to: &entry)
        land.follow(from: old, to: entry)
        XCTAssertNil(land.rights[holder])
        let married = try await workOut(entry, land)
        XCTAssertEqual(codes(married), ["state_special_rights_unresolved"])
    }

    /// New York: EPTL 5-1.2 can bar a spouse, so only a Yes to the usual-shares question lets the
    /// spouse take, as in the engine's ny-spouse-only and ny-spouse-disqualified-parent vectors.
    func testANewYorkSpouseTakesOnlyOnAYesToTheUsualSharesQuestion() async throws {
        var entry = holderEntry(died: "2024-06-01")
        let spouse = addHeir("Spouse", alive: "2025-01-01", to: &entry)
        marry(spouse, to: &entry)
        var land = StateLandEntry()
        land.setState("NY", entry: entry)
        XCTAssertTrue(land.asksUsualShares)
        land.complete[holder] = true
        let unanswered = try await workOut(entry, land)
        XCTAssertEqual(codes(unanswered), ["state_special_rights_unresolved"])
        land.rights[holder] = false
        let no = try await workOut(entry, land)
        XCTAssertEqual(codes(no), ["state_special_rights_unresolved"])
        land.rights[holder] = true
        let yes = try await workOut(entry, land)
        XCTAssertEqual(shares(yes), [spouse: "1/1"])
    }

    func testAChangedChildLinkTakesEveryCompleteListAnswer() {
        var entry = holderEntry(died: "2026-01-01")
        let child = addHeir("Child", alive: "2026-12-01", to: &entry)
        link(child: child, parent: holder, in: &entry)
        var land = StateLandEntry()
        land.setState("TX", entry: entry)
        land.complete = [holder: true, child: true]
        land.relink(entry.children[0].id, parent: child, in: &entry)
        XCTAssertEqual(land.complete, [:])
    }

    // MARK: - Smaller findings (Codex review, findings 3 to 5)

    func testAShareWithNoStatuteLineStopsTheReadInsteadOfShowingAnOriginalHolding() {
        XCTAssertThrowsError(
            try StateWorksheet.statuteLines([("fl-2011", "no-such-quote")], lookup: { _, _ in nil })
        ) { error in
            XCTAssertEqual(error as? StateWorksheet.Failure, .missingQuote("fl-2011/no-such-quote"))
        }
    }

    func testTheTemporaryStoresLiveUnderTheFolderLaunchClearsAndAreRemovedAfterARead() async throws {
        XCTAssertEqual(StateWorksheet.workRoot.deletingLastPathComponent(), FamilySession.defaultWorkRoot)
        var entry = holderEntry(died: "2026-01-01")
        let spouse = addHeir("Spouse", alive: "2026-12-01", to: &entry)
        marry(spouse, to: &entry)
        var land = StateLandEntry()
        land.setState("NY", entry: entry)
        land.complete[holder] = true
        _ = try await workOut(entry, land)
        let left = (try? FileManager.default.contentsOfDirectory(atPath: StateWorksheet.workRoot.path)) ?? []
        XCTAssertEqual(left, [])
    }

    func testAMonthEndsOnItsLastDayUpToDecember9999() throws {
        func died(_ value: String) throws -> Edit.DateRange? {
            let family: [String: Any] = [
                "people": [["id": "a", "name": "A", "died": value]], "children": [], "marriages": [],
                "holdings": [],
            ]
            return try StateWorksheet.Family(vector: family).people[0].died
        }
        XCTAssertEqual(try died("9999-12")?.to.description, "9999-12-31")
        XCTAssertEqual(try died("9999-12")?.from.description, "9999-12-01")
        XCTAssertEqual(try died("2024-02")?.to.description, "2024-02-29")
        XCTAssertEqual(try died("2023-02")?.to.description, "2023-02-28")
        XCTAssertEqual(try died("1950")?.to.description, "1950-12-31")
    }
}
