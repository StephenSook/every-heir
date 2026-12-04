import EveryHeirCore
import Foundation
import Relate
import XCTest

@testable import EveryHeir

@MainActor
final class OwnFamilyGenerationTests: XCTestCase {
    private struct Vectors: Decodable {
        let label: String
        let cases: [String: Vector]
    }

    private struct Vector: Decodable {
        let entries: [Entry]
        let settled: [Settlement]
        let owners: [String: [String: String]]
        /// Each settled death's quote ids, keyed by the death and then the heir.
        let quotes: [String: [String: String]]
        let unclear: [String: [String]]?
        let assumptions: [String: [String]]
    }

    private struct CourtExport: Decodable {
        struct Death: Decodable {
            let person: String
            let assumptions: [String]?
        }

        let deaths: [Death]
    }

    private struct Entry: Decodable {
        enum Call: String, Decodable {
            case person = "add_person"
            case holding = "add_holding"
            case child = "add_child"
            case marriage = "add_marriage"
        }

        struct Args: Decodable {
            let id: String?
            let name: String?
            let born: [String]?
            let died: [String]?
            let spouse_election: String?
            let alive_on: String?
            let sex: String?
            let a: String?
            let b: String?
            let person: String?
            let tract: String?
            let tract_name: String?
            let num: Int64?
            let den: Int64?
            let child: String?
            let parent: String?
        }

        let call: Call
        let args: Args
    }

    private struct Settlement: Decodable, Equatable {
        let person: String
        let era: String?
        let shares: [String: String]?
        let refused_codes: [String]?
    }

    func testCourtExampleKeepsTheHeirsDeathRange() async throws {
        let vector = try XCTUnwrap(load().cases["court_example_reed"])
        let heirID = "rachel-norman-reed"
        let dates = try XCTUnwrap(vector.entries.first { $0.args.id == heirID }?.args.died)
        let election = try XCTUnwrap(vector.entries.first { $0.args.id == "jj-reed" }?.args.spouse_election)
        var form = OwnFamilyEntry()
        form.fill(from: try XCTUnwrap(CourtExample.read()))
        form.election = election
        let eras = try await FamilySession.electionEras()
        func deathRange(_ calls: OwnFamilyEntry.Calls) throws -> Edit.DateRange {
            try XCTUnwrap(calls.entries.compactMap { call -> Edit.DateRange? in
                guard case .person(let person) = call, person.id == heirID else { return nil }
                return person.died
            }.first)
        }
        guard case .ready(let calls) = form.check(electionEras: eras) else {
            return XCTFail("the court example did not produce entries")
        }
        let range = try deathRange(calls)
        XCTAssertEqual([range.from.description, range.to.description], dates)

        let session = try await submit(form, eras: eras)
        XCTAssertEqual(session.snapshot?.moments.last?.asOf.description, dates.last)
        for (date, expected) in vector.owners {
            let owners = try await read(session, asOf: date)
            XCTAssertEqual(owners, expected, date)
        }
        let date = "1920-06-01"
        let expected = try XCTUnwrap(vector.unclear?[date])
        let database = try XCTUnwrap(session.database)
        let ids = try await database.read { tx in
            try tx.run(BundledCypher.statement(named: "holdings_unclear", [
                "tract": .string(OwnFamilyEntry.tractID), "as_of": .string(date),
            ])).decode(UnclearRow.self).map(\.id)
        }
        XCTAssertEqual(ids, expected, date)
        XCTAssertEqual(ids, [heirID], date)
        let read = try await session.worksheet(asOf: try XCTUnwrap(CivilDate(iso: date)))
        let sheet = try XCTUnwrap(read)
        XCTAssertEqual(sheet.asOfRefusal?.card.code, "as_of_unclear", date)
        XCTAssertTrue(sheet.owners.isEmpty, date)

        var overlapping = form
        overlapping.death = date
        XCTAssertEqual(overlapping.status(eras: eras)?.spouses.first { $0.id == heirID }?.status, .unclear)

        var edited = form
        let heir = try XCTUnwrap(edited.heirs.firstIndex { $0.id == heirID })
        edited.heirs[heir].day = date
        guard case .ready(let editedCalls) = edited.check(electionEras: eras) else {
            return XCTFail("the edited example did not produce entries")
        }
        let exact = try deathRange(editedCalls)
        XCTAssertEqual([exact.from.description, exact.to.description], [date, date])
    }

    func testThreeGenerationsMatchTheSharedVector() async throws {
        let (session, _) = try await verify("three_generations")
        XCTAssertEqual(session.moment?.asOf.description, "2005-06-01")
    }

    func testAnHeirWhoDiedFirstMatchesTheSharedVector() async throws {
        let (session, vector) = try await verify("heir_died_first")
        XCTAssertEqual(session.moment?.asOf.description, "2001-03-01")
        let owners = try await read(session, asOf: "2005-06-01")
        XCTAssertEqual(owners, try XCTUnwrap(vector.owners["2001-03-01"]))
    }

    func testSameDayHeirsMatchTheSharedVector() async throws {
        let (session, _) = try await verify("same_day_heirs")
        XCTAssertEqual(session.moment?.asOf.description, "2001-03-01")
        let snapshot = try XCTUnwrap(session.snapshot)
        session.selected = try XCTUnwrap(snapshot.moments.firstIndex { $0.id == "b" })
        XCTAssertEqual(session.moment?.asOf.description, "2005-06-01")
        let read = try await session.worksheet()
        let sheet = try XCTUnwrap(read)
        XCTAssertEqual(sheet.owners.first { $0.id == "b" }?.missing, [
            "child b's death is not worked out: The record does not show whether someone outlived the person who died.",
            "Confirm the estate record and heirs.",
        ])
    }

    func testADeathIn2026MatchesTheSharedVector() async throws {
        let (session, _) = try await verify("death_in_2026")
        XCTAssertEqual(session.moment?.asOf.description, "2026-06-01")
    }

    func testADeathOn2027NewYearsDayIsRefusedAsTheSharedVectorSays() async throws {
        let (session, _) = try await verify("death_on_2027_01_01")
        XCTAssertEqual(session.moment?.asOf.description, "2026-06-01")
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.moments.last?.asOf.description, "2027-01-01")
        XCTAssertEqual(snapshot.moments.last?.refusalCodes, ["no_era"])
    }

    func testAWidowsOneFifthFloorCitesTheOneFifthClauseAsTheSharedVectorSays() async throws {
        let (session, _) = try await verify("widows_floor_1983")
        let plan = try XCTUnwrap(session.snapshot?.plans.first)
        XCTAssertEqual(plan.shares.first { $0.heir == "w" }?.quote, "one-fifth")
    }

    func testASpousesOneFourthFloorMatchesTheSharedVector() async throws {
        let (session, _) = try await verify("spouses_floor_1990")
        let plan = try XCTUnwrap(session.snapshot?.plans.first)
        XCTAssertEqual(plan.shares.first { $0.heir == "w" }?.quote, "spouse-and-descendants")
    }

    func testAFirstHoldersWidowMatchesTheSharedVector() async throws {
        let (session, _) = try await verify("holders_widow")
        let plan = try XCTUnwrap(session.snapshot?.plans.first)
        XCTAssertEqual(plan.shares.first { $0.heir == "w" }?.quote, "spouse-and-descendants")
    }

    /// The heir's widow is married to the heir, so she takes from the heir's death, not the first
    /// holder's.
    func testAnHeirsWidowTakesFromThatHeirAsTheSharedVectorSays() async throws {
        let (session, _) = try await verify("heirs_widow")
        let plans = try XCTUnwrap(session.snapshot?.plans)
        let holder = try XCTUnwrap(plans.first { $0.decedent == OwnFamilyEntry.holderID })
        XCTAssertFalse(holder.shares.contains { $0.heir == "bw" })
        let heir = try XCTUnwrap(plans.first { $0.decedent == "b" })
        XCTAssertEqual(heir.shares.first { $0.heir == "bw" }?.share.description, "1/2")
    }

    func testBothWidowsMatchTheSharedVector() async throws {
        let (session, _) = try await verify("both_widows")
        XCTAssertEqual(session.moment?.asOf.description, "2005-06-01")
    }

    /// An heir's death with no marriage entered settles as if no spouse survived, and the worksheet
    /// says so on that death, in the page's words, before the engine's assumptions.
    func testAnHeirWithNoSpouseEnteredSaysSoOnTheWorksheet() async throws {
        let (session, _) = try await verify("heir_no_spouse_entered")
        let read = try await session.worksheet(asOf: try XCTUnwrap(CivilDate(iso: "2005-06-01")))
        let sheet = try XCTUnwrap(read)
        let steps = sheet.owners.flatMap(\.lines).flatMap(\.steps)
        XCTAssertEqual(
            steps.first { $0.from == "child b" }?.noSpouse,
            "No surviving spouse was entered for child b. This assumes none survived.")
        XCTAssertNil(steps.first { $0.from == "first holder" }?.noSpouse, "never on the first holder's death")
    }

    func testWorksheetAssumptionsMatchEverySharedVector() async throws {
        let vectors = try load()
        let labels = vectors.cases.keys.sorted()
        XCTAssertTrue(labels.contains("widows_dower_1950"))
        // The form takes one date per heir and no birth date. A case where one person has both a
        // death range and an alive date, or a birth date (a spouse born after the death), is
        // checked below the form instead, in FromEmptyTests. Name the skipped cases, so a new one
        // cannot drop out of this test unnoticed.
        let belowForm = labels.filter { label in
            vectors.cases[label]?.entries.contains {
                $0.call == .person && ($0.args.born != nil || ($0.args.died != nil && $0.args.alive_on != nil))
            } ?? false
        }
        XCTAssertEqual(belowForm, ["child_range_starts_first", "spouse_born_after"])
        for label in labels where !belowForm.contains(label) {
            let (session, vector) = try await verify(label)
            let names = try vector.entries.filter { $0.call == .person }.map {
                (try XCTUnwrap($0.args.name), try XCTUnwrap($0.args.id))
            }
            var sheets: [Worksheet] = []
            for date in vector.owners.keys.sorted() {
                let day = try XCTUnwrap(CivilDate(iso: date))
                let read = try await session.worksheet(asOf: day)
                sheets.append(try XCTUnwrap(read, "\(label) on \(date)"))
            }
            // The page's line for a settled death of anyone but the first holder who is in no
            // marriage row (web/src/ui/marriages.ts, noSpouseLines).
            let holder = vector.entries.first { $0.call == .holding }?.args.person
            let married = Set(vector.entries.filter { $0.call == .marriage }.flatMap { [$0.args.a, $0.args.b] }.compactMap { $0 })
            let namesByID = Dictionary(uniqueKeysWithValues: names.map { ($0.1, $0.0) })
            let noSpouse = Dictionary(uniqueKeysWithValues: try vector.settled.filter {
                $0.refused_codes == nil && $0.person != holder && !married.contains($0.person)
            }.map { death in
                (death.person, "No surviving spouse was entered for \(try XCTUnwrap(namesByID[death.person])). This assumes none survived.")
            })
            try assertAssumptions(
                in: sheets, expected: vector.assumptions, noSpouse: noSpouse,
                idsByName: Dictionary(uniqueKeysWithValues: names), label: label)
        }
    }

    func testCourtWorksheetAssumptionsMatchTheBundledExport() async throws {
        let url = try XCTUnwrap(Bundle.main.url(forResource: "reed-v-norman", withExtension: "json"))
        let export = try JSONDecoder().decode(CourtExport.self, from: Data(contentsOf: url))
        let expected = Dictionary(uniqueKeysWithValues: export.deaths.compactMap { death in
            death.assumptions.map { (death.person, $0) }
        })
        XCTAssertFalse(expected.isEmpty)
        let session = newSession()
        await session.open()
        let snapshot = try XCTUnwrap(session.snapshot)
        let read = try await session.worksheet()
        let names = Dictionary(uniqueKeysWithValues: snapshot.people.map { ($0.name, $0.id) })
        // The court family is not one the person entered, so no death there gets the no-spouse line.
        try assertAssumptions(
            in: [XCTUnwrap(read)], expected: expected, noSpouse: [:], idsByName: names, label: "court family")
    }

    func testWorksheetFollowUpsMatchTheOwnerRecord() async throws {
        let (session, _) = try await verify("court_example_reed")
        let unknown = "Confirm whether the owner is living. If deceased, find the death and estate records."
        let estate = "Confirm the estate record and heirs."
        let before = try await session.worksheet()
        let first = try XCTUnwrap(before)
        XCTAssertEqual(first.text.components(separatedBy: "\n").filter { $0 == unknown || $0 == estate }, [unknown])

        session.selected = try XCTUnwrap(session.snapshot?.moments.indices.last)
        let after = try await session.worksheet()
        let last = try XCTUnwrap(after)
        XCTAssertEqual(last.text.components(separatedBy: "\n").filter { $0 == unknown || $0 == estate }, [estate])
        XCTAssertTrue(last.text.contains("Rachel Norman Reed's death is not worked out:"))
    }

    /// Each step's engine assumptions are the expected ones, and its no-spouse line is the one
    /// `noSpouse` names for that death (none when it names none), shown first in the text.
    private func assertAssumptions(
        in sheets: [Worksheet], expected: [String: [String]], noSpouse: [String: String], idsByName: [String: String],
        label: String
    ) throws {
        var seen: Set<String> = []
        for sheet in sheets {
            let steps = sheet.owners.flatMap(\.lines).flatMap(\.steps)
            for step in steps {
                let id = try XCTUnwrap(idsByName[step.from], "\(label): \(step.from)")
                let lines = try XCTUnwrap(expected[id], "\(label): \(id)")
                seen.insert(id)
                XCTAssertEqual(step.assumptions, lines, "\(label): \(id)")
                XCTAssertEqual(step.noSpouse, noSpouse[id], "\(label): \(id) no-spouse line")
                let shown = (noSpouse[id].map { [$0] } ?? []) + lines
                if !shown.isEmpty {
                    let block = shown.map { "      \($0)" }.joined(separator: "\n")
                    XCTAssertTrue(sheet.text.contains("\n\(block)\n"), "\(label): \(id) in the text")
                }
            }
        }
        XCTAssertEqual(seen, Set(expected.keys), label)
    }

    func testARefusalStopsAnotherShareHoldingDeath() async throws {
        let vectors = try load()
        let vector = try XCTUnwrap(vectors.cases["same_day_heirs"])
        let (entry, _) = try form(vector)
        var later = entry
        // Test fixture. Child a also dies later and has a child who can inherit.
        let child = try XCTUnwrap(later.heirs.firstIndex { $0.id == "a" })
        later.heirs[child].evidence = .died
        later.heirs[child].day = "2006-01-01"
        later.heirs.append(.init(id: "a1", name: "grandchild a1", evidence: .alive, day: "2012-01-01"))
        later.children.append(.init(id: "extra-link", child: "a1", parent: "a", eligible: true))

        let session = try await submit(later)
        let snapshot = try XCTUnwrap(session.snapshot)
        XCTAssertEqual(snapshot.plans.map(\.decedent), [OwnFamilyEntry.holderID])
        XCTAssertEqual(snapshot.moments.map(\.id), [OwnFamilyEntry.holderID, "b"])
        let owners = try await read(session, asOf: "2006-01-01")
        XCTAssertEqual(owners, try XCTUnwrap(vector.owners["2005-06-01"]))
    }

    private func verify(_ label: String) async throws -> (FamilySession, Vector) {
        let vectors = try load()
        let vector = try XCTUnwrap(vectors.cases[label])
        let (entry, holder) = try form(vector)
        let session = try await submit(entry)
        let snapshot = try XCTUnwrap(session.snapshot)
        let plans = snapshot.plans.map { plan in
            Settlement(
                person: plan.decedent == OwnFamilyEntry.holderID ? holder : plan.decedent,
                era: plan.eraID,
                shares: Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.share.description) }),
                refused_codes: nil)
        }
        XCTAssertEqual(plans, vector.settled.filter { $0.refused_codes == nil }, label)
        let cited = Dictionary(uniqueKeysWithValues: snapshot.plans.map { plan in
            (plan.decedent == OwnFamilyEntry.holderID ? holder : plan.decedent,
             Dictionary(uniqueKeysWithValues: plan.shares.map { ($0.heir, $0.quote) }))
        })
        XCTAssertEqual(cited, vector.quotes, label)
        XCTAssertEqual(
            snapshot.moments.map { $0.id == OwnFamilyEntry.holderID ? holder : $0.id },
            vector.settled.map(\.person), label)
        XCTAssertEqual(snapshot.moments.map(\.refusalCodes), vector.settled.map(\.refused_codes), label)
        for (date, expected) in vector.owners.sorted(by: { $0.key < $1.key }) {
            let owners = try await read(session, asOf: date)
            XCTAssertEqual(owners, expected, "\(label) on \(date)")
        }
        return (session, vector)
    }

    private func load() throws -> Vectors {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "own-family-vectors", withExtension: "json"))
        let vectors = try JSONDecoder().decode(Vectors.self, from: Data(contentsOf: url))
        XCTAssertEqual(vectors.label, "test fixture, not evidence")
        return vectors
    }

    private func form(_ vector: Vector) throws -> (OwnFamilyEntry, String) {
        let holding = try XCTUnwrap(vector.entries.first { $0.call == .holding }?.args)
        let holder = try XCTUnwrap(holding.person)
        XCTAssertEqual(holding.tract, OwnFamilyEntry.tractID)
        var form = OwnFamilyEntry()
        form.tract = try XCTUnwrap(holding.tract_name)
        form.share = "\(try XCTUnwrap(holding.num))/\(try XCTUnwrap(holding.den))"
        var sexes: [String: String] = [:]
        var election = ""
        for (index, entry) in vector.entries.enumerated() {
            if entry.call == .person, let id = entry.args.id, let sex = entry.args.sex { sexes[id] = sex }
            let args = entry.args
            switch entry.call {
            case .person:
                let id = try XCTUnwrap(args.id)
                let name = try XCTUnwrap(args.name)
                if id == holder {
                    form.holder = name
                    election = args.spouse_election ?? ""
                    let dates = try XCTUnwrap(args.died)
                    form.death = dates.first == dates.last ? try XCTUnwrap(dates.first) : dates.joined(separator: " to ")
                } else if let dates = args.died {
                    // The court example form records the first day of an heir's death range.
                    let day = try XCTUnwrap(dates.first)
                    form.heirs.append(.init(id: id, name: name, evidence: .died, day: day))
                } else {
                    form.heirs.append(.init(id: id, name: name, evidence: .alive, day: try XCTUnwrap(args.alive_on)))
                }
            case .child:
                let parent = try XCTUnwrap(args.parent)
                form.children.append(.init(
                    id: "link-\(index)", child: try XCTUnwrap(args.child),
                    parent: parent == holder ? OwnFamilyEntry.holderID : parent, eligible: true))
            case .marriage:
                // "Married to" is the first holder or an heir; "Surviving spouse" is always an heir.
                let partner = try XCTUnwrap(args.a)
                let spouse = try XCTUnwrap(args.b)
                XCTAssertNotEqual(spouse, holder, "the form's spouse picker offers heirs only")
                form.marriages.append(.init(
                    id: "marriage-\(index)", partner: partner == holder ? OwnFamilyEntry.holderID : partner,
                    spouse: spouse, sex: sexes[spouse] ?? ""))
            case .holding:
                continue
            }
        }
        // The widow's election is answered last, as a person answers it once the widow is entered.
        form.election = election
        return (form, holder)
    }

    private func newSession() -> FamilySession {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("own-generations-\(UUID().uuidString)")
        addTeardownBlock { try? FileManager.default.removeItem(at: root) }
        return FamilySession(workRoot: root)
    }

    private func submit(_ form: OwnFamilyEntry, eras: [OwnFamilyEntry.ElectionEra]? = nil) async throws -> FamilySession {
        let session = newSession()
        // Given eras win. Otherwise a form with an election answer reads the bundled eras.
        let chosen: [OwnFamilyEntry.ElectionEra]
        if let eras {
            chosen = eras
        } else if form.election.isEmpty {
            chosen = []
        } else {
            chosen = try await FamilySession.electionEras()
        }
        let result = await session.startOwn(form, eras: chosen)
        XCTAssertEqual(result, .shown)
        return session
    }

    private func read(_ session: FamilySession, asOf: String) async throws -> [String: String] {
        let database = try XCTUnwrap(session.database)
        let tract = try XCTUnwrap(session.snapshot?.tract)
        let rows = try await database.read { tx in try StoreHoldings.owners(of: tract, asOf: asOf, in: tx) }
        return Dictionary(uniqueKeysWithValues: rows.map { ($0.owner, "\($0.num)/\($0.den)") })
    }
}
