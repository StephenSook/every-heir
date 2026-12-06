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
        /// The rule's quoted words: a share's `quote` names one of these by id.
        let quotes: [QuoteRow]
        /// The quote that names the era's floor fraction, if the era quotes it apart.
        let floor_quote: String?

        func era() throws -> Era {
            var spouse: SpouseRule?
            if let mode = spouse_mode {
                guard let floor_num, let floor_den, let requires_election, let applies_to else {
                    throw RelateError.decoding("rule era \(id) has a spouse mode without its fields")
                }
                spouse = SpouseRule(
                    mode: mode, floorNum: floor_num, floorDen: floor_den,
                    requiresElection: requires_election, appliesTo: applies_to,
                    unsettledLineCounts: unsettled_line_counts ?? [], floorQuote: floor_quote)
            }
            return Era(
                id: id, title: title, start: start.civil, endBefore: end_before?.civil,
                verified: verified, problems: problems, personChecked: person_checked,
                personProblems: person_problems, gapCode: gap_code, gapReason: gap_reason ?? "",
                descendants: descendants, spouse: spouse, quoteIDs: quotes.map(\.id))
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

/// One quote of a rule era, as `death_context` returns it.
struct QuoteRow: Decodable, Equatable, Sendable {
    let id: String
    let text: String
    let url: String
}

/// A `quotes_cited` row: a quote a settled share cites, with the engine's display fields. `text`
/// is the source's words as scanned; `reading_text` joins the scan's line-break hyphens (the
/// engine's one rule; the app does not change either); `cite` is the section, used verbatim.
struct CitedQuoteRow: Decodable, Equatable, Sendable {
    let era: String
    let id: String
    let cite: String
    let text: String
    let reading_text: String
    let url: String
}

/// A `spouses` row. The birth range names a spouse born after the death in its refusal.
struct SpouseRow: Decodable, Sendable {
    let id: String
    let name: String
    let sex: String?
    let born_from: StoreDate?
    let born_to: StoreDate?
    let status: String

    var kin: Kin {
        Kin(id: id, name: name, status: status, sex: sex, bornFrom: born_from?.civil, bornTo: born_to?.civil)
    }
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

/// A `remote_kin` row: a relative reached by one path up to a common ancestor and one down.
struct RemoteKinRow: Decodable, Sendable {
    let id: String
    let name: String
    let status: String
    let up_path: [String]
    let down_path: [String]
    let birth_unrecorded: Bool

    var kin: RemoteKin {
        RemoteKin(id: id, name: name, status: status, up: up_path, down: down_path, birthUnrecorded: birth_unrecorded)
    }
}

/// The one-column `over` row of `descent_over_bound`, `kin_over_bound` and `chain_over_bound`.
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

// MARK: - The edit path's reads

/// A `deaths` row: every person with a date of death, in date order.
struct DeathListRow: Decodable, Sendable {
    let id: String
    let name: String
    let settled: Bool

    var row: Edit.DeathRow { Edit.DeathRow(id: id, name: name, settled: settled) }
}

/// The `guard_add_child` row.
struct ChildGuardRow: Decodable, Sendable {
    let cycle: Bool
    let born_before_parent: Bool
    let already_linked: Bool
    let married_in_line: Bool

    var check: Edit.ChildGuard {
        Edit.ChildGuard(
            cycle: cycle, bornBeforeParent: born_before_parent, alreadyLinked: already_linked,
            marriedInLine: married_in_line)
    }
}

/// The `guard_add_marriage` row.
struct MarriageGuardRow: Decodable, Sendable {
    let married_in_line: Bool
}

/// The `count_people` row.
struct CountRow: Decodable, Sendable {
    let n: Int
}

/// An `election_eras` row: a rule era that needs the widow's election, its dates as text. `end`
/// is nil for an era still in force.
struct ElectionEraRow: Decodable, Sendable {
    let start: String
    let end: String?
}

/// The `person_dates` row.
struct PersonDatesRow: Decodable, Sendable {
    let name: String
    let born_from: StoreDate?
    let born_to: StoreDate?
    let died_from: StoreDate?
    let died_to: StoreDate?
    let alive_on: StoreDate?

    var dates: Edit.PersonDates {
        Edit.PersonDates(
            name: name, bornFrom: born_from?.civil, bornTo: born_to?.civil, diedFrom: died_from?.civil,
            diedTo: died_to?.civil, aliveOn: alive_on?.civil)
    }

    /// The dates the after-born rule reads.
    var settleDates: PersonDates {
        PersonDates(bornTo: born_to?.civil, diedFrom: died_from?.civil, aliveOn: alive_on?.civil)
    }
}

/// The `guard_dates` row.
struct DatesGuardRow: Decodable, Sendable {
    struct Other: Decodable, Sendable {
        let id: String
        let died_from: StoreDate
        let died_to: StoreDate
        let alive_on: StoreDate?
    }
    let born_before_parent: Bool
    let together: [Other]

    var check: Edit.DatesGuard {
        Edit.DatesGuard(
            bornBeforeParent: born_before_parent,
            together: together.map {
                Edit.Together(id: $0.id, diedFrom: $0.died_from.civil, diedTo: $0.died_to.civil, aliveOn: $0.alive_on?.civil)
            })
    }
}

// MARK: - The screens' reads

/// A `tract_holders` row: who held the tract before any death passed it on.
struct TractHolderRow: Decodable, Equatable, Sendable {
    let person: String
    let num: String
    let den: String
}

/// A `holdings_unclear` row: a person whose death range straddles the date, so the date cannot
/// say whether the share has passed on.
struct UnclearRow: Decodable, Equatable, Sendable {
    let id: String
    let name: String
}

/// The `family` row: the people and the parent links, read from the store.
struct FamilyRow: Decodable, Sendable {
    struct PersonRow: Decodable, Equatable, Sendable {
        let id: String
        let name: String
        let born_from: StoreDate?
        let born_to: StoreDate?
        let died_from: StoreDate?
        let died_to: StoreDate?
        let alive_on: StoreDate?

        var deathRange: Edit.DateRange? {
            guard let from = died_from?.civil, let to = died_to?.civil else { return nil }
            return Edit.DateRange(from: from, to: to)
        }

        static func == (a: PersonRow, b: PersonRow) -> Bool {
            a.id == b.id && a.name == b.name && a.born_from?.civil == b.born_from?.civil
                && a.born_to?.civil == b.born_to?.civil
                && a.died_from?.civil == b.died_from?.civil && a.died_to?.civil == b.died_to?.civil
                && a.alive_on?.civil == b.alive_on?.civil
        }
    }

    struct LinkRow: Decodable, Equatable, Sendable {
        let child: String
        let parent: String
    }

    let people: [PersonRow]
    let children: [LinkRow]
}
