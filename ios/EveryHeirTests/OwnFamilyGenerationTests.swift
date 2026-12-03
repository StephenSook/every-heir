import Foundation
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
            let died: [String]?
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
        XCTAssertEqual(sheet.owners.first { $0.id == "b" }?.status, "Estate unsettled")
        XCTAssertEqual(sheet.missing, [
            "child b's death is not worked out: The record does not show whether someone outlived the person who died."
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

        let session = await submit(later)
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
        let session = await submit(entry)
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
        for (index, entry) in vector.entries.enumerated() {
            if entry.call == .person, let id = entry.args.id, let sex = entry.args.sex { sexes[id] = sex }
            let args = entry.args
            switch entry.call {
            case .person:
                let id = try XCTUnwrap(args.id)
                let name = try XCTUnwrap(args.name)
                if id == holder {
                    form.holder = name
                    let dates = try XCTUnwrap(args.died)
                    form.death = dates.first == dates.last ? try XCTUnwrap(dates.first) : dates.joined(separator: " to ")
                } else if let dates = args.died {
                    let day = try XCTUnwrap(dates.first)
                    XCTAssertEqual(dates, [day, day])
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
                // The form records a marriage to the first holder by its spouse alone.
                let pair = [try XCTUnwrap(args.a), try XCTUnwrap(args.b)]
                XCTAssertTrue(pair.contains(holder))
                let spouse = try XCTUnwrap(pair.first { $0 != holder })
                form.marriages.append(.init(id: "marriage-\(index)", spouse: spouse, sex: sexes[spouse] ?? ""))
            case .holding:
                continue
            }
        }
        return (form, holder)
    }

    private func newSession() -> FamilySession {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("own-generations-\(UUID().uuidString)")
        addTeardownBlock { try? FileManager.default.removeItem(at: root) }
        return FamilySession(workRoot: root)
    }

    private func submit(_ form: OwnFamilyEntry) async -> FamilySession {
        let session = newSession()
        let result = await session.startOwn(form, eras: [])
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
