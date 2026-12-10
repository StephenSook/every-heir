/// The settle of one death on land outside Georgia, ported from `settleState` and its helpers in
/// `web/src/engine/state-settle.ts`, the page's port of `StateGraph._settle` in
/// `src/everyheir/states/engine.py`: the same checks in the same order, the same splits, the same
/// codes, sentences and quote ids. Like ``Settle``, it reads no store and runs no Cypher. The
/// caller runs the bundled statements and hands their rows in through ``Reads``, each read made
/// only where the page makes it. Writing the shares, summing them and the chain bound stay with
/// the caller, inside the same write transaction.
public enum StateSettle {
    /// The states that need seven calendar dates between the death and a day the heir is known
    /// alive: Python's 120-hour test, since the dates have no times.
    public static let sevenDayStates: Set<String> = ["NY", "NC", "SC", "TX", "VA"]
    /// An election that changes the ordinary outright shares.
    static let elections: Set<String> = ["child_part", "dower"]
    static let descendantsQuote = Settle.descendantsQuote
    static let spouseAlone = Settle.spouseAlone
    static let spouseWithDescendants = Settle.spouseWithDescendants

    // MARK: - The rows the reads return

    /// The `death_context` row: only the fields the state settle reads. `eraCount` is how many
    /// rule eras in this state's graph touch the death range.
    public struct Context: Equatable, Sendable {
        public let name: String
        public let diedFrom: CivilDate?
        public let diedTo: CivilDate?
        public let settled: Bool
        public let election: String?
        public let eraCount: Int

        public init(
            name: String, diedFrom: CivilDate?, diedTo: CivilDate?, settled: Bool, election: String?, eraCount: Int
        ) {
            self.name = name
            self.diedFrom = diedFrom
            self.diedTo = diedTo
            self.settled = settled
            self.election = election
            self.eraCount = eraCount
        }
    }

    /// A `held_tracts` or `fl_settled_homesteads` row: a tract and its homestead answers.
    public struct TractFacts: Equatable, Sendable {
        public let tract: String
        public let yes: [String]?
        public let no: [String]?
        /// `fl_settled_homesteads` names the settled death the tract reaches.
        public let person: String?

        public init(tract: String, yes: [String]?, no: [String]?, person: String? = nil) {
            self.tract = tract
            self.yes = yes
            self.no = no
            self.person = person
        }
    }

    /// The `person_evidence` and `alabama_person_evidence` rows of the person who died.
    public struct Evidence: Equatable, Sendable {
        public let complete: Bool?
        public let specialRightsResolved: Bool?
        public let alabamaParentsComplete: Bool?
        public let alabamaSurvivalConfirmed: Bool?

        public init(
            complete: Bool?, specialRightsResolved: Bool?, alabamaParentsComplete: Bool? = nil,
            alabamaSurvivalConfirmed: Bool? = nil
        ) {
            self.complete = complete
            self.specialRightsResolved = specialRightsResolved
            self.alabamaParentsComplete = alabamaParentsComplete
            self.alabamaSurvivalConfirmed = alabamaSurvivalConfirmed
        }
    }

    /// A `person_dates` row: the dates the survival checks read.
    public struct Dates: Equatable, Sendable {
        public let bornTo: CivilDate?
        public let diedFrom: CivilDate?
        public let aliveOn: CivilDate?

        public init(bornTo: CivilDate?, diedFrom: CivilDate?, aliveOn: CivilDate?) {
            self.bornTo = bornTo
            self.diedFrom = diedFrom
            self.aliveOn = aliveOn
        }
    }

    /// An `fl_descendants` row.
    public struct FloridaDescendant: Equatable, Sendable {
        public let ofSpouse: Bool
        public let ofDecedent: Bool
        public let spouseComplete: Bool?
        public let bornTo: CivilDate?
        public let diedTo: CivilDate?
        public let diedFrom: CivilDate?
        public let aliveOn: CivilDate?

        public init(
            ofSpouse: Bool, ofDecedent: Bool, spouseComplete: Bool?, bornTo: CivilDate?, diedTo: CivilDate?,
            diedFrom: CivilDate?, aliveOn: CivilDate?
        ) {
            self.ofSpouse = ofSpouse
            self.ofDecedent = ofDecedent
            self.spouseComplete = spouseComplete
            self.bornTo = bornTo
            self.diedTo = diedTo
            self.diedFrom = diedFrom
            self.aliveOn = aliveOn
        }
    }

    /// A `va_nonshared_descendants` row: a descendant of the person who died outside the
    /// spouse's line.
    public struct OutsideDescendant: Equatable, Sendable {
        public let spouseComplete: Bool?
        public let bornTo: CivilDate?
        public let diedFrom: CivilDate?
        public let aliveOn: CivilDate?

        public init(spouseComplete: Bool?, bornTo: CivilDate?, diedFrom: CivilDate?, aliveOn: CivilDate?) {
            self.spouseComplete = spouseComplete
            self.bornTo = bornTo
            self.diedFrom = diedFrom
            self.aliveOn = aliveOn
        }
    }

    /// An `alabama_parents` row.
    public struct Parent: Equatable, Sendable {
        public let name: String
        public let diedTo: CivilDate?
        public let diedFrom: CivilDate?
        public let aliveOn: CivilDate?

        public init(name: String, diedTo: CivilDate?, diedFrom: CivilDate?, aliveOn: CivilDate?) {
            self.name = name
            self.diedTo = diedTo
            self.diedFrom = diedFrom
            self.aliveOn = aliveOn
        }
    }

    /// The reads the settle makes, each only where the page makes it.
    public struct Reads {
        public var deathContext: () throws -> Context?
        public var heldTracts: () throws -> [TractFacts]
        /// `person_evidence`, with `alabama_person_evidence` added on Alabama land.
        public var evidence: () throws -> Evidence
        /// `descent_over_bound`'s `over` column for one person.
        public var descentOverBound: (String) throws -> Bool
        public var spouses: () throws -> [Kin]
        public var descendants: () throws -> [Kin]
        public var personDates: (String) throws -> Dates
        /// `fl_descendants` for the spouse's id.
        public var floridaDescendants: (String) throws -> [FloridaDescendant]
        /// `va_nonshared_descendants` for the spouse's id.
        public var outsideDescendants: (String) throws -> [OutsideDescendant]
        public var alabamaParents: () throws -> [Parent]

        public init(
            deathContext: @escaping () throws -> Context?,
            heldTracts: @escaping () throws -> [TractFacts],
            evidence: @escaping () throws -> Evidence,
            descentOverBound: @escaping (String) throws -> Bool,
            spouses: @escaping () throws -> [Kin],
            descendants: @escaping () throws -> [Kin],
            personDates: @escaping (String) throws -> Dates,
            floridaDescendants: @escaping (String) throws -> [FloridaDescendant],
            outsideDescendants: @escaping (String) throws -> [OutsideDescendant],
            alabamaParents: @escaping () throws -> [Parent]
        ) {
            self.deathContext = deathContext
            self.heldTracts = heldTracts
            self.evidence = evidence
            self.descentOverBound = descentOverBound
            self.spouses = spouses
            self.descendants = descendants
            self.personDates = personDates
            self.floridaDescendants = floridaDescendants
            self.outsideDescendants = outsideDescendants
            self.alabamaParents = alabamaParents
        }
    }

    // MARK: - What the settle returns

    /// One heir's share and the statute line it rests on, by quote id.
    public struct Share: Equatable, Sendable {
        public let heir: String
        public let share: Rational
        public let quote: String
    }

    /// A settled death: its era, its shares, and the method lines (by quote id, in the page's
    /// order) that say how a descendants' share divides.
    public struct Death: Equatable, Sendable {
        public let person: String
        public let era: String
        public let shares: [Share]
        public let methodQuotes: [String]
    }

    /// The page's `throw refusal(...)`: one or more codes for the death, with their sentences.
    struct Stop: Error {
        let reasons: [Reason]
        init(_ code: String, _ message: String) { reasons = [Reason(code, message)] }
        init(reasons: [Reason]) { self.reasons = reasons }
    }

    // MARK: - The settle

    /// Settle the death of `x` on `state`'s land under `eras`, the state's rule eras from
    /// ``StateRules``. A read that fails throws; a refusal is returned.
    public static func settle(state: String, x: String, eras: [StateEra], reads: Reads) throws -> Outcome<Death> {
        do {
            return .ok(try settleOrStop(state: state, x: x, eras: eras, reads: reads))
        } catch let stop as Stop {
            return .refused(stop.reasons)
        }
    }

    static func settleOrStop(state: String, x: String, eras: [StateEra], reads: Reads) throws -> Death {
        guard let context = try reads.deathContext() else {
            throw Stop("unknown_person", "this person has not been entered")
        }
        guard let diedFrom = context.diedFrom, let diedTo = context.diedTo else {
            throw Stop("no_death_date", "\(context.name) has no death date")
        }
        if context.settled { throw Stop("already_settled", "\(context.name)'s death is settled") }
        let covering = eras.filter { era in
            era.start <= diedFrom.description && (era.endBefore.map { diedTo.description < $0 } ?? true)
        }
        guard let era = covering.first else {
            throw Stop("state_era_unavailable", "no dated rule covers the full death date range")
        }
        if context.eraCount > 1 { throw Stop("era_span", "the death date range crosses rule eras") }
        if let gap = era.gapCode { throw Stop(gap, era.gapReason) }
        if !era.verified { throw Stop("unverified_era", "the rule did not pass its source checks") }
        if !era.personChecked {
            throw Stop("not_person_checked", "the rule has no recorded person check that still counts")
        }
        let tracts = try reads.heldTracts()
        if tracts.isEmpty { throw Stop("bad_value", "\(context.name) holds no tract in this state") }
        if state == "FL" { for tract in tracts { try homestead(x, tract) } }
        let evidence = try reads.evidence()
        let ctx = Facts(
            id: x, name: context.name, diedFrom: diedFrom, diedTo: diedTo, election: context.election,
            specialRightsResolved: evidence.specialRightsResolved,
            alabamaParentsComplete: state == "AL" ? evidence.alabamaParentsComplete : nil,
            alabamaSurvivalConfirmed: state == "AL" ? evidence.alabamaSurvivalConfirmed : nil)
        if evidence.complete != true {
            throw Stop(
                "state_descendants_incomplete",
                "the record does not confirm a complete list of \(ctx.name)'s descendants")
        }
        try checkDepth(reads, x, ctx.name)
        let spouses = try reads.spouses()
        let descendants = try reads.descendants()
        try checkSurvival(state, ctx, spouses + descendants, reads)
        let reasons = Settle.familyReasons(
            name: ctx.name, spouses: spouses, descendants: descendants, afterBorn: false)
        if !reasons.isEmpty { throw Stop(reasons: reasons) }
        let surviving = spouses.filter { $0.status == "survives" }

        let planned = try plan(state, ctx, surviving.first, descendants, reads)
        let shares = try planned.map { try checked(ctx, $0) }
        let quoteIDs = Set(era.quotes.map(\.id))
        if shares.contains(where: { !quoteIDs.contains($0.quote) }) {
            throw Stop("unverified_era", "the rule lacks a required quote")
        }
        // The method lines StateGraph._settle adds to its assumptions, in their order.
        var methodQuotes: [String] = []
        let divided: Set<String> = [descendantsQuote, "descendants-multiple-lines", "descendants-with-spouse"]
        if shares.contains(where: { divided.contains($0.quote) }) {
            for id in state == "TX" ? ["per-capita", "representation"] : ["representation"] {
                guard quoteIDs.contains(id) else { throw Stop("unverified_era", "the rule lacks a required quote") }
                methodQuotes.append(id)
            }
        }
        return Death(person: x, era: era.id, shares: shares, methodQuotes: methodQuotes)
    }

    /// The facts the planners read about the person who died.
    struct Facts {
        let id: String
        let name: String
        let diedFrom: CivilDate
        let diedTo: CivilDate
        let election: String?
        let specialRightsResolved: Bool?
        let alabamaParentsComplete: Bool?
        let alabamaSurvivalConfirmed: Bool?
    }

    /// The page's `checkedShare`: a share above 0 and at most 1 that fits 64-bit integers.
    static func checked(_ ctx: Facts, _ share: Share) throws -> Share {
        if share.share <= .zero || share.share > .one {
            throw Stop(
                "share_out_of_bounds",
                "a share in \(ctx.name)'s estate is not above 0 and at most 1, so the era's rule values cannot be right")
        }
        if !share.share.fitsInt64 { throw Stop(Settle.outOfRange, Settle.outOfRangeReason(ctx.name).message) }
        return share
    }

    // MARK: - Florida homestead

    static func homestead(_ person: String, _ facts: TractFacts) throws {
        if facts.yes?.contains(person) == true {
            throw Stop("fl_homestead", "\(facts.tract) was \(person)'s homestead")
        }
        if facts.no?.contains(person) != true {
            throw Stop(
                "fl_homestead_unknown", "the record does not say if \(facts.tract) was \(person)'s homestead")
        }
    }

    /// The page's `checkFloridaTransfers`: the trial writes reach tracts already settled on, so
    /// check each newly reached tract (the `fl_settled_homesteads` rows) before the death commits.
    public static func checkFloridaTransfers(_ rows: [TractFacts]) -> Reason? {
        for row in rows {
            do {
                try homestead(row.person ?? "", row)
            } catch let stop as Stop {
                return stop.reasons.first
            } catch {
                return nil
            }
        }
        return nil
    }

    // MARK: - Survival

    static func checkDepth(_ reads: Reads, _ x: String, _ name: String) throws {
        if try reads.descentOverBound(x) {
            throw Stop("descent_too_deep", "\(name) has a descendant more than 30 generations down")
        }
    }

    static func lastAlive(_ aliveOn: CivilDate?, _ diedFrom: CivilDate?) -> CivilDate? {
        [aliveOn, diedFrom].compactMap { $0 }.max()
    }

    static func days(_ later: CivilDate, _ earlier: CivilDate) -> Int { later.dayNumber - earlier.dayNumber }

    /// Port of StateGraph._al_survival_confirmed. The estate record confirms the five-day rule.
    /// The dates must still span five weekdays, counted from the day after the last death date.
    static func alabamaSurvivalConfirmed(_ ctx: Facts, _ aliveOn: CivilDate?, _ diedFrom: CivilDate?) -> Bool {
        guard ctx.alabamaSurvivalConfirmed == true, let last = lastAlive(aliveOn, diedFrom), last > ctx.diedTo
        else { return false }
        let total = days(last, ctx.diedTo)
        let first = weekday(of: ctx.diedTo)
        var weekdays = (total / 7) * 5
        if total % 7 > 0 {
            for i in 1...(total % 7) where (first + i) % 7 < 5 { weekdays += 1 }
        }
        return weekdays >= 5
    }

    /// The weekday of a date, Monday 0 to Sunday 6, as Python's `weekday()` and the page's
    /// `(getUTCDay() + 6) % 7` count it. Counted from a known Monday, 2024-01-01.
    static func weekday(of day: CivilDate) -> Int {
        let monday = CivilDate(year: 2024, month: 1, day: 1)!.dayNumber
        return ((day.dayNumber - monday) % 7 + 7) % 7
    }

    static func checkSurvival(_ state: String, _ ctx: Facts, _ kin: [Kin], _ reads: Reads) throws {
        for relative in kin {
            let descendant = relative.parent != nil
            if descendant && relative.status == "born_after" {
                throw Stop("state_heir_class_unmodeled", "\(relative.name) was born after \(ctx.name) died")
            }
            if relative.status == "simultaneous" {
                throw Stop(
                    "state_survivorship_unconfirmed",
                    "the record cannot order the deaths of \(relative.name) and \(ctx.name)")
            }
            if relative.status != "survives" { continue }
            let dates = try reads.personDates(relative.id)
            if descendant && dates.bornTo == nil {
                throw Stop("birth_unclear", "\(relative.name)'s birth date is unrecorded")
            }
            if state == "AL" && !alabamaSurvivalConfirmed(ctx, dates.aliveOn, dates.diedFrom) {
                throw Stop(
                    "state_survivorship_unconfirmed",
                    "the record does not establish five days of survival under Ala. Code § 43-8-43 for"
                        + " \(relative.name) after \(ctx.name)'s death")
            }
            if sevenDayStates.contains(state), let last = lastAlive(dates.aliveOn, dates.diedFrom),
                days(last, ctx.diedTo) < 7
            {
                throw Stop(
                    "state_survivorship_unconfirmed",
                    "the recorded dates do not establish 120 hours of survival for \(relative.name) after"
                        + " \(ctx.name)'s death")
            }
        }
    }

    // MARK: - The splits

    static func floridaSpouseQuote(_ ctx: Facts, _ spouse: Kin, _ reads: Reads) throws -> String {
        try checkDepth(reads, spouse.id, spouse.name)
        let rows = try reads.floridaDescendants(spouse.id)
        let unconfirmed = Stop(
            "fl_descendants_unconfirmed",
            "the record does not establish the descendant facts needed for Fla. Stat. 732.102")
        guard rows.first?.spouseComplete == true else { throw unconfirmed }
        var spouseOnly = false
        var uncertain = false
        var spouseLineUncertain = false
        for row in rows {
            if row.ofDecedent && row.ofSpouse { continue }
            let born = row.bornTo.map { $0 < ctx.diedFrom } ?? false
            let survives = born && [row.aliveOn, row.diedFrom].contains { $0.map { $0 > ctx.diedTo } ?? false }
            if row.ofDecedent {
                if survives { return "spouse-nonshared-decedent" }
                if row.diedTo.map({ $0 >= ctx.diedFrom }) ?? true { uncertain = true }
            } else if survives {
                spouseOnly = true
            } else {
                spouseLineUncertain = true
            }
        }
        if uncertain { throw unconfirmed }
        // One surviving descendant of the spouse alone meets subsection (4), whatever the others'
        // status.
        if spouseOnly { return "spouse-nonshared-spouse" }
        if spouseLineUncertain { throw unconfirmed }
        return spouseWithDescendants
    }

    static func branches(_ descendants: [Kin]) -> [String: [Kin]] { Settle.childrenByParent(descendants) }

    /// Port of by_representation: pool the shares of deceased branches before going down a
    /// generation.
    static func byRepresentation(_ x: String, _ children: [String: [Kin]]) -> [Share] {
        var plan: [Share] = []
        var remainder = Rational.one
        var generation = Settle.liveLines(x, children)
        while !generation.isEmpty {
            let part = remainder.divided(by: generation.count)
            var next: [Kin] = []
            for kin in generation {
                if kin.status == "survives" {
                    plan.append(Share(heir: kin.id, share: part, quote: descendantsQuote))
                    remainder = remainder - part
                } else {
                    next += Settle.liveLines(kin.id, children)
                }
            }
            generation = next
        }
        return plan
    }

    /// Port of by_branch_representation: split at the nearest surviving degree and keep a dead
    /// heir's share in that heir's branch.
    static func byBranchRepresentation(
        _ x: String, _ children: [String: [Kin]], _ amount: Rational, nearestEachBranch: Bool = true
    ) -> [Share] {
        var plan: [Share] = []
        func give(_ parent: String, _ amount: Rational, _ startAtNearest: Bool) {
            var lines = Settle.liveLines(parent, children)
            while startAtNearest && !lines.isEmpty && !lines.contains(where: { $0.status == "survives" }) {
                lines = lines.flatMap { Settle.liveLines($0.id, children) }
            }
            for kin in lines {
                let part = amount.divided(by: lines.count)
                if kin.status == "survives" {
                    plan.append(Share(heir: kin.id, share: part, quote: descendantsQuote))
                } else {
                    give(kin.id, part, nearestEachBranch)
                }
            }
        }
        give(x, amount, true)
        return plan
    }

    static let half = try! Rational(1, 2)
    static let third = try! Rational(1, 3)
    static let twoThirds = try! Rational(2, 3)

    static func northCarolina(_ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin]) throws -> [Share] {
        if spouse != nil && ctx.specialRightsResolved != true {
            throw Stop("state_special_rights_unresolved", "North Carolina spousal rights")
        }
        let children = branches(descendants)
        let lines = Settle.liveLines(ctx.id, children)
        if lines.isEmpty { throw Stop("state_heir_class_unmodeled", "North Carolina requires parent facts") }
        let multiple = lines.count > 1
        var plan: [Share] = []
        var balance = Rational.one
        if let spouse {
            let part = multiple ? third : half
            plan.append(
                Share(heir: spouse.id, share: part, quote: multiple ? "spouse-multiple-lines" : spouseWithDescendants))
            balance = balance - part
        }
        return plan
            + byRepresentation(ctx.id, children).map {
                Share(
                    heir: $0.heir, share: $0.share * balance,
                    quote: multiple ? "descendants-multiple-lines" : descendantsQuote)
            }
    }

    /// South Carolina, Texas, Virginia and Alabama need the estate record to establish ordinary
    /// outright shares, and refuse an election that changes them.
    static func checkOrdinaryShares(_ ctx: Facts, _ code: String, _ state: String) throws {
        if ctx.specialRightsResolved != true || elections.contains(ctx.election ?? "") {
            throw Stop(
                code, "the estate record does not establish ordinary outright shares for \(ctx.name)'s \(state) land")
        }
    }

    static func anySurvives(_ kin: [Kin]) -> Bool { kin.contains { $0.status == "survives" } }

    static func southCarolina(_ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin]) throws -> [Share] {
        if spouse == nil && !anySurvives(descendants) {
            throw Stop("state_heir_class_unmodeled", "South Carolina requires parent facts")
        }
        try checkOrdinaryShares(ctx, "sc_ordinary_shares_unconfirmed", "South Carolina")
        let children = branches(descendants)
        guard let spouse else { return byBranchRepresentation(ctx.id, children, .one) }
        let plan = byBranchRepresentation(ctx.id, children, half)
        if plan.isEmpty { return [Share(heir: spouse.id, share: .one, quote: spouseAlone)] }
        return [Share(heir: spouse.id, share: half, quote: spouseWithDescendants)] + plan
    }

    static func texas(_ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin]) throws -> [Share] {
        let hasDescendants = anySurvives(descendants)
        if spouse == nil && !hasDescendants {
            throw Stop("state_heir_class_unmodeled", "Tex. Est. Code § 201.001(c)-(h)")
        }
        try checkOrdinaryShares(ctx, "tx_ordinary_shares_unconfirmed", "Texas")
        if spouse != nil && hasDescendants {
            throw Stop(
                "tx_life_estate_possible",
                "Tex. Est. Code § 201.002(b)(3) may give the spouse a life estate in separate land. Community land"
                    + " follows § 201.003.")
        }
        if spouse != nil {
            throw Stop(
                "tx_property_class_required",
                "Tex. Est. Code §§ 201.002(c)-(d) and 201.003(b)(1) can give different shares")
        }
        return byBranchRepresentation(ctx.id, branches(descendants), .one)
    }

    /// Port of StateGraph._has_nonshared_descendant: whether a qualifying descendant of the person
    /// who died is outside the spouse's line, or the reason the record cannot say.
    static func hasNonsharedDescendant(
        _ state: String, _ ctx: Facts, _ spouse: Kin, _ code: String, _ message: String, _ reads: Reads
    ) throws -> Bool {
        try checkDepth(reads, spouse.id, spouse.name)
        let rows = try reads.outsideDescendants(spouse.id)
        if rows.isEmpty { return false }
        if rows[0].spouseComplete == true {
            for row in rows {
                guard let bornTo = row.bornTo, bornTo < ctx.diedFrom else { continue }
                if state == "AL" {
                    if alabamaSurvivalConfirmed(ctx, row.aliveOn, row.diedFrom) { return true }
                    continue
                }
                if let last = lastAlive(row.aliveOn, row.diedFrom), days(last, ctx.diedTo) >= 7 { return true }
            }
        }
        throw Stop(code, message)
    }

    static func virginia(_ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin], _ reads: Reads) throws -> [Share] {
        if spouse == nil && !anySurvives(descendants) {
            throw Stop("state_heir_class_unmodeled", "Va. Code § 64.2-200(A)(3)-(5), (B)-(C)")
        }
        try checkOrdinaryShares(ctx, "va_ordinary_shares_unconfirmed", "Virginia")
        let children = branches(descendants)
        guard let spouse else { return byBranchRepresentation(ctx.id, children, .one, nearestEachBranch: false) }
        let nonshared = try hasNonsharedDescendant(
            "VA", ctx, spouse, "va_descendants_unconfirmed",
            "the record does not establish whether a qualifying descendant of \(ctx.name) is outside"
                + " \(spouse.name)'s line under Va. Code § 64.2-200(A)(1)", reads)
        if !nonshared { return [Share(heir: spouse.id, share: .one, quote: spouseAlone)] }
        return [Share(heir: spouse.id, share: third, quote: spouseWithDescendants)]
            + byBranchRepresentation(ctx.id, children, twoThirds, nearestEachBranch: false).map {
                Share(heir: $0.heir, share: $0.share, quote: "descendants-with-spouse")
            }
    }

    static func alabamaSpouseWithoutDescendants(_ ctx: Facts, _ spouse: Kin, _ reads: Reads) throws -> [Share] {
        let parents = try reads.alabamaParents()
        let possible = parents.filter { parent in parent.diedTo.map { $0 >= ctx.diedFrom } ?? true }
        if possible.contains(where: { alabamaSurvivalConfirmed(ctx, $0.aliveOn, $0.diedFrom) }) {
            throw Stop(
                "al_estate_value_required", "Ala. Code § 43-8-41(2) gives the spouse a dollar amount plus a fraction")
        }
        if !possible.isEmpty {
            throw Stop(
                "state_survivorship_unconfirmed",
                "the record does not establish whether a parent of \(ctx.name) survived for five days under Ala."
                    + " Code § 43-8-43")
        }
        if ctx.alabamaParentsComplete != true {
            throw Stop(
                "al_parents_unconfirmed",
                "the record does not account for every eligible parent of \(ctx.name) under Ala. Code § 43-8-41(1)-(2)")
        }
        return [Share(heir: spouse.id, share: .one, quote: spouseAlone)]
    }

    static func alabama(_ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin], _ reads: Reads) throws -> [Share] {
        let hasDescendants = anySurvives(descendants)
        if spouse == nil && !hasDescendants {
            throw Stop("state_heir_class_unmodeled", "Ala. Code § 43-8-42(2)-(4)")
        }
        try checkOrdinaryShares(ctx, "al_ordinary_shares_unconfirmed", "Alabama")
        guard let spouse else { return byBranchRepresentation(ctx.id, branches(descendants), .one) }
        if !hasDescendants { return try alabamaSpouseWithoutDescendants(ctx, spouse, reads) }
        let nonshared = try hasNonsharedDescendant(
            "AL", ctx, spouse, "al_descendants_unconfirmed",
            "the record does not establish whether \(ctx.name) has surviving issue outside \(spouse.name)'s line"
                + " under Ala. Code § 43-8-41(3)-(4)", reads)
        if !nonshared {
            throw Stop(
                "al_estate_value_required", "Ala. Code § 43-8-41(3) gives the spouse a dollar amount plus a fraction")
        }
        return [Share(heir: spouse.id, share: half, quote: spouseWithDescendants)]
            + byBranchRepresentation(ctx.id, branches(descendants), half)
    }

    static func floridaOrNewYork(
        _ state: String, _ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin], _ reads: Reads
    ) throws -> [Share] {
        // EPTL 5-1.2 can bar the spouse. Only a Yes (nothing changes the usual shares) lets a spouse
        // take: a No doesn't establish a disqualification, so it refuses like no answer.
        if state == "NY" && spouse != nil && ctx.specialRightsResolved != true {
            throw Stop("state_special_rights_unresolved", "New York spousal disqualification (EPTL 5-1.2)")
        }
        if !anySurvives(descendants) {
            guard let spouse else { throw Stop("state_heir_class_unmodeled", "no spouse or descendant survived") }
            return [Share(heir: spouse.id, share: .one, quote: spouseAlone)]
        }
        let children = branches(descendants)
        if state == "NY" {
            if spouse != nil {
                throw Stop(
                    "ny_estate_value_required", "the spouse's dollar entitlement cannot be divided into land shares")
            }
            return byRepresentation(ctx.id, children)
        }
        var plan: [Share] = []
        if let spouse {
            let clause = try floridaSpouseQuote(ctx, spouse, reads)
            plan.append(Share(heir: spouse.id, share: clause == spouseWithDescendants ? .one : half, quote: clause))
            if clause == spouseWithDescendants { return plan }
        }
        func split(_ parent: String, _ amount: Rational) {
            let lines = Settle.liveLines(parent, children)
            if lines.isEmpty { return }
            let part = amount.divided(by: lines.count)
            for kin in lines {
                if kin.status == "survives" {
                    plan.append(Share(heir: kin.id, share: part, quote: descendantsQuote))
                } else {
                    split(kin.id, part)
                }
            }
        }
        split(ctx.id, spouse != nil ? half : .one)
        return plan
    }

    static func plan(_ state: String, _ ctx: Facts, _ spouse: Kin?, _ descendants: [Kin], _ reads: Reads) throws
        -> [Share]
    {
        switch state {
        case "NC": return try northCarolina(ctx, spouse, descendants)
        case "SC": return try southCarolina(ctx, spouse, descendants)
        case "TX": return try texas(ctx, spouse, descendants)
        case "VA": return try virginia(ctx, spouse, descendants, reads)
        case "AL": return try alabama(ctx, spouse, descendants, reads)
        default: return try floridaOrNewYork(state, ctx, spouse, descendants, reads)
        }
    }
}
