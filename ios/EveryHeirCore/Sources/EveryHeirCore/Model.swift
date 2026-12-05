/// One spouse or descendant row, as the shared reads (`spouses`, `descendants`) return it.
public struct Kin: Equatable, Sendable {
    public let id: String
    public let name: String
    /// `survives`, `predeceased`, `simultaneous`, `unclear`, `born_after` or `birth_unclear`.
    public let status: String
    public let parent: String?
    public let depth: Int
    public let sex: String?
    public let birthUnrecorded: Bool
    /// A spouse's recorded birth range, as the `spouses` read returns it (`born_from`,
    /// `born_to`): the refusal for a spouse born after the death names it. Nil for descendants.
    public let bornFrom: CivilDate?
    public let bornTo: CivilDate?

    public init(
        id: String, name: String, status: String, parent: String? = nil, depth: Int = 0,
        sex: String? = nil, birthUnrecorded: Bool = false, bornFrom: CivilDate? = nil,
        bornTo: CivilDate? = nil
    ) {
        self.id = id
        self.name = name
        self.status = status
        self.parent = parent
        self.depth = depth
        self.sex = sex
        self.birthUnrecorded = birthUnrecorded
        self.bornFrom = bornFrom
        self.bornTo = bornTo
    }

    func with(status: String) -> Kin {
        Kin(id: id, name: name, status: status, parent: parent, depth: depth, sex: sex,
            birthUnrecorded: birthUnrecorded, bornFrom: bornFrom, bornTo: bornTo)
    }
}

/// An era's spouse rule, as the store's rule node holds it.
public struct SpouseRule: Equatable, Sendable {
    public let mode: String
    public let floorNum: Int
    public let floorDen: Int
    public let requiresElection: Bool
    /// `widow` or `either`.
    public let appliesTo: String
    public let unsettledLineCounts: [Int]
    /// The era's quote that names its floor fraction (`one-fifth`), when the era quotes that
    /// clause apart from its child's-part sentence. death_context.cypher reads it from the store.
    public let floorQuote: String?

    public init(
        mode: String, floorNum: Int, floorDen: Int, requiresElection: Bool, appliesTo: String,
        unsettledLineCounts: [Int], floorQuote: String? = nil
    ) {
        self.mode = mode
        self.floorNum = floorNum
        self.floorDen = floorDen
        self.requiresElection = requiresElection
        self.appliesTo = appliesTo
        self.unsettledLineCounts = unsettledLineCounts
        self.floorQuote = floorQuote
    }
}

/// A rule era, with every field the settle reads (contract request R4).
public struct Era: Equatable, Sendable {
    public let id: String
    public let title: String
    public let start: CivilDate
    public let endBefore: CivilDate?
    public let verified: Bool
    public let problems: [String]
    public let personChecked: Bool
    public let personProblems: [String]
    public let gapCode: String?
    public let gapReason: String
    public let descendants: String?
    public let spouse: SpouseRule?
    /// The ids of the quotes the era holds, as death_context returns them. Which rules the era
    /// covers follows from them: `nearest-degree` and `after-born-children` among them.
    public let quoteIDs: [String]

    public init(
        id: String, title: String, start: CivilDate, endBefore: CivilDate?, verified: Bool,
        problems: [String], personChecked: Bool, personProblems: [String], gapCode: String?,
        gapReason: String, descendants: String?, spouse: SpouseRule?, quoteIDs: [String]
    ) {
        self.id = id
        self.title = title
        self.start = start
        self.endBefore = endBefore
        self.verified = verified
        self.problems = problems
        self.personChecked = personChecked
        self.personProblems = personProblems
        self.gapCode = gapCode
        self.gapReason = gapReason
        self.descendants = descendants
        self.spouse = spouse
        self.quoteIDs = quoteIDs
    }
}

/// The dated rule for two deaths whose order the record cannot show (O.C.G.A. 53-10-2 and any
/// other the store holds).
public struct SurvivorshipRule: Equatable, Sendable {
    public let id: String
    public let start: CivilDate
    public let endBefore: CivilDate?
    public let cite: String
    public let verified: Bool
    public let problems: [String]
    public let personChecked: Bool
    public let personProblems: [String]
    public let quoteText: String
    public let quoteURL: String

    public init(
        id: String, start: CivilDate, endBefore: CivilDate?, cite: String, verified: Bool,
        problems: [String], personChecked: Bool, personProblems: [String], quoteText: String,
        quoteURL: String
    ) {
        self.id = id
        self.start = start
        self.endBefore = endBefore
        self.cite = cite
        self.verified = verified
        self.problems = problems
        self.personChecked = personChecked
        self.personProblems = personProblems
        self.quoteText = quoteText
        self.quoteURL = quoteURL
    }

    func covers(from diedFrom: CivilDate, to diedTo: CivilDate) -> Bool {
        start <= diedFrom && (endBefore.map { diedTo < $0 } ?? true)
    }
}

/// A quote's cite, text and url, as `quotes_cited` returns them: the words a settle quotes in an
/// assumption (the after-born and half-blood rules).
public struct QuoteText: Equatable, Sendable {
    public let cite: String
    public let text: String
    public let url: String

    public init(cite: String, text: String, url: String) {
        self.cite = cite
        self.text = text
        self.url = url
    }
}

/// One person's recorded dates, as `person_dates` returns them.
public struct PersonDates: Equatable, Sendable {
    public let bornTo: CivilDate?
    public let diedFrom: CivilDate?
    public let aliveOn: CivilDate?

    public init(bornTo: CivilDate?, diedFrom: CivilDate?, aliveOn: CivilDate?) {
        self.bornTo = bornTo
        self.diedFrom = diedFrom
        self.aliveOn = aliveOn
    }
}

/// One death, as `death_context` returns it, with the eras whose dates touch it.
public struct DeathContext: Equatable, Sendable {
    public let id: String
    public let name: String
    public let diedFrom: CivilDate?
    public let diedTo: CivilDate?
    /// The surviving spouse's election in this estate: `child_part`, `dower`, `none` or nil.
    public let election: String?
    public let settled: Bool
    public let eras: [Era]

    public init(
        id: String, name: String, diedFrom: CivilDate?, diedTo: CivilDate?, election: String?,
        settled: Bool, eras: [Era]
    ) {
        self.id = id
        self.name = name
        self.diedFrom = diedFrom
        self.diedTo = diedTo
        self.election = election
        self.settled = settled
        self.eras = eras
    }
}

/// A refusal reason: a stable lowercase code and the engine's sentence.
public struct Reason: Equatable, Sendable {
    public let code: String
    public let message: String

    public init(_ code: String, _ message: String) {
        self.code = code
        self.message = message
    }
}

/// One heir's share of one estate, before it is written.
public struct PlannedShare: Equatable, Sendable {
    public let heir: String
    public let share: Rational
    /// The quote id the share rests on (`spouse-and-descendants`, `spouse-alone`,
    /// `children-first-degree`).
    public let quote: String
}

/// A death the core can settle: the shares to write, in order, and what was assumed.
public struct Plan: Equatable, Sendable {
    public let decedent: String
    public let eraID: String
    public let shares: [PlannedShare]
    public let assumptions: [String]
    public let personChecked: Bool
}

public enum Outcome<Value: Equatable & Sendable>: Equatable, Sendable {
    case ok(Value)
    case refused([Reason])
}
