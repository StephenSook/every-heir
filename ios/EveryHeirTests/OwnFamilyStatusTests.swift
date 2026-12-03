import XCTest

@testable import EveryHeir

/// The web's own-family-status.test.ts (b3da83e on lane/web), case for case: who outlived the
/// first holder, which descendants the queries reach, and when the widow's election is asked.
final class OwnFamilyStatusTests: XCTestCase {
    private typealias Heir = OwnFamilyEntry.Heir
    private typealias Marriage = OwnFamilyEntry.Marriage
    private typealias ChildLink = OwnFamilyEntry.ChildLink
    private typealias Status = OwnFamilyStatus.Status
    private typealias Descendant = OwnFamilyStatus.Descendant
    private typealias Spouse = OwnFamilyStatus.Spouse

    private let wife = Heir(id: "wife", evidence: .alive, day: "1960-01-01")
    private let child = Heir(id: "child", evidence: .died, day: "1951-01-01")
    private let grandchild = Heir(id: "grandchild", evidence: .alive, day: "1960-01-01")
    private var childLink: ChildLink { link("holder", "child") }
    private var grandchildLink: ChildLink { link("child", "grandchild") }

    private func link(_ parent: String, _ child: String) -> ChildLink {
        ChildLink(id: "\(parent)-\(child)", child: child, parent: parent)
    }

    private func with(_ heir: Heir, id: String? = nil, day: String) -> Heir {
        Heir(id: id ?? heir.id, name: heir.name, evidence: heir.evidence, day: day)
    }

    private func status(
        heirs: [Heir]? = nil, marriages: [Marriage]? = nil, children: [ChildLink]? = nil, eraNeedsElection: Bool = true
    ) -> OwnFamilyStatus.Result {
        OwnFamilyStatus.of(
            decedent: "holder", death: ("1950-01-01", "1950-12-31"), eraNeedsElection: eraNeedsElection,
            heirs: heirs ?? [wife, child], marriages: marriages ?? [Marriage(id: "marriage-wife", spouse: "wife", sex: "F")],
            children: children ?? [childLink])
    }

    func testHidesTheElectionWhenAnUnclearChildHasASurvivingChild() {
        let result = status(heirs: [wife, with(child, day: "1950-06-01"), grandchild], children: [childLink, grandchildLink])
        XCTAssertFalse(result.electionNeeded)
        XCTAssertEqual(result.descendants, [Descendant(id: "child", parent: "holder", depth: 1, status: .unclear)])
    }

    func testClassifiesAChildByTheDayTheyDied() {
        for (day, want, electionNeeded): (String, Status, Bool) in [
            ("1949-12-31", .predeceased, false),
            ("1950-01-01", .unclear, false),
            ("1950-06-01", .unclear, false),
            ("1950-12-31", .unclear, false),
            ("1951-01-01", .survives, true),
        ] {
            let result = status(heirs: [wife, with(child, day: day)])
            XCTAssertEqual(result.descendants, [Descendant(id: "child", parent: "holder", depth: 1, status: want)], day)
            XCTAssertEqual(result.electionNeeded, electionNeeded, day)
        }
    }

    func testClassifiesASpouseByTheDayTheyWereKnownAlive() {
        for (day, want, electionNeeded): (String, Status, Bool) in [
            ("1960-01-01", .survives, true),
            ("1950-06-01", .unclear, false),
        ] {
            let result = status(heirs: [with(wife, day: day), child])
            XCTAssertEqual(result.spouses, [Spouse(id: "wife", sex: "F", status: want)], day)
            XCTAssertEqual(result.electionNeeded, electionNeeded, day)
        }
    }

    func testFollowsTheGrandchildLinkOnlyIfTheChildDiedFirst() {
        for (day, reached) in [("1949-12-31", true), ("1951-01-01", false)] {
            let result = status(heirs: [wife, with(child, day: day), grandchild], children: [childLink, grandchildLink])
            XCTAssertEqual(
                Array(result.descendants.dropFirst()),
                reached ? [Descendant(id: "grandchild", parent: "child", depth: 2, status: .survives)] : [], day)
            XCTAssertTrue(result.electionNeeded, day)
        }
    }

    func testAnUnclearReachableDescendantBlocksTheElectionEvenWithAnotherLiveLine() {
        let result = status(
            heirs: [wife, child, with(grandchild, day: "1950-06-01")], children: [childLink, link("holder", "grandchild")])
        XCTAssertFalse(result.electionNeeded)
    }

    func testHidesTheElectionWhenASurvivingDescendantIsReachedThroughTwoLines() {
        let otherChild = with(child, id: "other-child", day: "1949-12-31")
        let heirs = [wife, with(child, day: "1949-12-31"), otherChild, grandchild]
        let oneLine = [childLink, grandchildLink, link("holder", otherChild.id)]
        XCTAssertTrue(status(heirs: heirs, children: oneLine).electionNeeded)

        let result = status(heirs: heirs, children: oneLine + [link(otherChild.id, grandchild.id)])
        XCTAssertEqual(result.descendants.filter { $0.id == grandchild.id }.count, 2)
        XCTAssertFalse(result.electionNeeded)
    }

    func testASecondSpouseHasTheStatusTheirEvidenceGives() {
        for (evidence, day, want, electionNeeded): (OwnFamilyEntry.Evidence, String, Status, Bool) in [
            (.alive, "1960-01-01", .survives, false),
            (.alive, "1950-06-01", .unclear, false),
            (.died, "1949-12-31", .predeceased, true),
        ] {
            let result = status(
                heirs: [wife, child, Heir(id: "husband", evidence: evidence, day: day)],
                marriages: [
                    Marriage(id: "marriage-wife", spouse: "wife", sex: "F"),
                    Marriage(id: "marriage-husband", spouse: "husband", sex: "M"),
                ])
            XCTAssertTrue(result.spouses.contains(Spouse(id: "husband", sex: "M", status: want)), "\(evidence) \(day)")
            XCTAssertEqual(result.electionNeeded, electionNeeded, "\(evidence) \(day)")
        }
    }

    func testRequiresAnElectionEraAndAFemaleSurvivor() {
        XCTAssertFalse(status(eraNeedsElection: false).electionNeeded)
        XCTAssertFalse(status(marriages: [Marriage(id: "marriage-wife", spouse: "wife", sex: "M")]).electionNeeded)
    }

    func testThirtyLinksBelowASurvivingChildHideTheElection() {
        XCTAssertFalse(electionNeeded(linksBelowChild: 30))
    }

    func testTwentyNineLinksBelowASurvivingChildKeepTheElection() {
        XCTAssertTrue(electionNeeded(linksBelowChild: 29))
    }

    private func electionNeeded(linksBelowChild: Int) -> Bool {
        // Test fixture: a surviving wife, child, and chain of descendants.
        let descendants = (1...linksBelowChild).map { with(grandchild, id: "descendant-\($0)", day: grandchild.day) }
        let links = descendants.enumerated().map { index, heir in
            link(index == 0 ? child.id : descendants[index - 1].id, heir.id)
        }
        return status(heirs: [wife, child] + descendants, children: [childLink] + links).electionNeeded
    }

    func testVisitsGeneration30AndStopsBeforeGeneration31() {
        let ancestors = (1...30).map { Heir(id: "generation-\($0)", evidence: .died, day: "1949-12-31") }
        let links = ancestors.enumerated().map { i, heir in link(i == 0 ? "holder" : ancestors[i - 1].id, heir.id) }
        let result = status(heirs: [wife] + ancestors + [grandchild], children: links + [link("generation-30", "grandchild")])
        XCTAssertEqual(result.descendants.count, 30)
        XCTAssertEqual(result.descendants.last?.id, "generation-30")
        XCTAssertEqual(result.descendants.last?.depth, 30)
        XCTAssertFalse(result.electionNeeded)
    }

    /// The phone's evidence date is typed. The page's date input stays empty until it holds a whole
    /// date, so a date part-way through being typed counts as no date: unclear.
    func testATypedDateCountsOnceItIsWhole() {
        for day in ["", "1960", "1960-01-0"] {
            XCTAssertEqual(status(heirs: [with(wife, day: day), child]).spouses, [Spouse(id: "wife", sex: "F", status: .unclear)], day)
        }
    }
}
