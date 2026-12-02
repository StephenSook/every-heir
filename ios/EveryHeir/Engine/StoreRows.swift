import EveryHeirCore
import Foundation
import Relate

/// The rows the bundled settle statements return, decoded from the store and turned into the
/// core's types. Column names are the statements' own (snake case).

/// A DATE value read as the core's calendar date.
struct StoreDate: Decodable, CypherValueConvertible, Sendable {
    let civil: CivilDate

    init(_ civil: CivilDate) { self.civil = civil }

    init(cypherValue: CypherValue) throws(RelateError) {
        guard case .date(let d) = cypherValue,
            let year = Int(exactly: d.year), let month = Int(exactly: d.month), let day = Int(exactly: d.day),
            let civil = CivilDate(year: year, month: month, day: day)
        else { throw RelateError.decoding("not a calendar date: \(cypherValue)") }
        self.civil = civil
    }

    func cypherValue() -> CypherValue {
        .date(CypherValue.Date(year: Int64(civil.year), month: Int64(civil.month), day: Int64(civil.day)))
    }

    /// Never called: the Relate decoder reads a CypherValueConvertible through
    /// `init(cypherValue:)`.
    init(from decoder: any Decoder) throws {
        throw DecodingError.dataCorrupted(
            .init(codingPath: decoder.codingPath, debugDescription: "a DATE is read from the store only"))
    }
}

/// The `death_context` row.
struct DeathContextRow: Decodable, Sendable {
    struct EraRow: Decodable, Sendable {
        let id: String
        let title: String
        let start: StoreDate
        let end_before: StoreDate?
        let verified: Bool
        let problems: [String]
        let person_checked: Bool
        let person_problems: [String]
        let gap_code: String?
        let gap_reason: String?
        let descendants: String?
        let spouse_mode: String?
        let floor_num: Int?
        let floor_den: Int?
        let requires_election: Bool?
        let applies_to: String?
        let unsettled_line_counts: [Int]?

        func era() throws -> Era {
            var spouse: SpouseRule?
            if let mode = spouse_mode {
                guard let floor_num, let floor_den, let requires_election, let applies_to else {
                    throw RelateError.decoding("rule era \(id) has a spouse mode without its fields")
                }
                spouse = SpouseRule(
                    mode: mode, floorNum: floor_num, floorDen: floor_den,
                    requiresElection: requires_election, appliesTo: applies_to,
                    unsettledLineCounts: unsettled_line_counts ?? [])
            }
            return Era(
                id: id, title: title, start: start.civil, endBefore: end_before?.civil,
                verified: verified, problems: problems, personChecked: person_checked,
                personProblems: person_problems, gapCode: gap_code, gapReason: gap_reason ?? "",
                descendants: descendants, spouse: spouse)
        }
    }

    let id: String
    let name: String
    let died_from: StoreDate?
    let died_to: StoreDate?
    let election: String?
    let settled: Bool
    let eras: [EraRow]

    func context() throws -> DeathContext {
        DeathContext(
            id: id, name: name, diedFrom: died_from?.civil, diedTo: died_to?.civil,
            election: election, settled: settled, eras: try eras.map { try $0.era() })
    }
}

/// A `spouses` row.
struct SpouseRow: Decodable, Sendable {
    let id: String
    let name: String
    let sex: String?
    let status: String

    var kin: Kin { Kin(id: id, name: name, status: status, sex: sex) }
}

/// A `descendants` row.
struct DescendantRow: Decodable, Sendable {
    let id: String
    let name: String
    let parent: String?
    let depth: Int
    let status: String
    let birth_unrecorded: Bool

    var kin: Kin {
        Kin(id: id, name: name, status: status, parent: parent, depth: depth, birthUnrecorded: birth_unrecorded)
    }
}

/// A `survivorship_rule` row.
struct SurvivorshipRow: Decodable, Sendable {
    struct Quote: Decodable, Sendable {
        let text: String
        let url: String
    }
    let id: String
    let start: StoreDate
    let end_before: StoreDate?
    let cite: String
    let verified: Bool
    let problems: [String]
    let person_checked: Bool
    let person_problems: [String]
    let quote: Quote

    var rule: SurvivorshipRule {
        SurvivorshipRule(
            id: id, start: start.civil, endBefore: end_before?.civil, cite: cite, verified: verified,
            problems: problems, personChecked: person_checked, personProblems: person_problems,
            quoteText: quote.text, quoteURL: quote.url)
    }
}

/// The one-column `over` row of `descent_over_bound` and `chain_over_bound`.
struct OverRow: Decodable, Sendable {
    let over: Bool
}

/// The `sum_shares` row: the exact sum of a death's written shares, as digit strings.
struct SumRow: Decodable, Sendable {
    let num: String
    let den: String
}

/// A `holdings` row: one owner of a tract at a date.
struct OwnerRow: Decodable, Equatable, Sendable {
    let owner: String
    let name: String
    let num: String
    let den: String
    let paths: Int
    let died_unsettled: Bool
}
