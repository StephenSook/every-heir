/// The settle of one death, ported from `Graph._settle` and its helpers in
/// `src/everyheir/engine.py`: the same checks in the same order, the same split, the same codes
/// and sentences. The phone runs it in two steps around its own reads, as the engine does:
/// ``era(for:development:descentOverBound:)`` on the `death_context` row (it runs the
/// `descent_over_bound` read through the closure, at the engine's point), then, only if that
/// passes, ``plan(context:era:spouses:descendants:development:reads:)`` on the `spouses`
/// and `descendants` rows, which makes its later reads (survivorship rules, person dates, the
/// relative reads and quotes) through ``Reads`` where the engine makes them. Writing the shares, summing them in Cypher and the chain bound stay
/// with the caller, inside the same write transaction.
public enum Settle {
    /// How many CHILD_OF steps the descendant reads follow down from a decedent (the engine's
    /// `DESCENT_BOUND`). A death with anyone further down is refused, never cut off silently.
    public static let descentBound = 30
    /// How many PASSED_TO steps the holdings reads follow from a tract's first holder (the
    /// engine's `CHAIN_BOUND`). A settle that would make a longer chain is refused.
    public static let chainBound = 30
    public static let spouseWithDescendants = "spouse-and-descendants"
    public static let spouseAlone = "spouse-alone"
    public static let descendantsQuote = "children-first-degree"
    public static let outOfRange = "share_arithmetic_out_of_range"

    public enum Failure: Error, Equatable, Sendable {
        /// The engine raises here too (a ValueError): an era whose spouse takes has no spouse rule.
        case eraHasNoSpouseRule(String)
        /// The engine raises here too (a ZeroDivisionError): a spouse floor with denominator 0.
        case spouseFloorInvalid(String)
    }

    // MARK: - Step 1: the death and its era

    /// The era this death settles under, or why it cannot settle. `descentOverBound` runs the
    /// `descent_over_bound` read (its `over` column) and is called only once the death has a
    /// date and is not settled yet, as the engine asks it: before the era and the family reads.
    public static func era<E: Error>(
        for ctx: DeathContext, development: Bool, descentOverBound: () throws(E) -> Bool
    ) throws(E) -> Outcome<Era> {
        guard let diedFrom = ctx.diedFrom, let diedTo = ctx.diedTo else {
            return .refused([Reason("no_death_date", "\(ctx.name) has no recorded date of death")])
        }
        if ctx.settled {
            return .refused([Reason("already_settled", "\(ctx.name)'s death is already settled")])
        }
        if try descentOverBound() {
            return .refused([descentTooDeep(ctx.name)])
        }
        let span = diedFrom == diedTo ? "\(diedFrom)" : "\(diedFrom) to \(diedTo)"
        guard let found = ctx.eras.first else {
            return .refused([Reason("no_era", "no rule era has been entered for a death on \(span)")])
        }
        if ctx.eras.count > 1 {
            let ids = codePointSorted(ctx.eras.map(\.id)).joined(separator: ", ")
            return .refused([
                Reason("era_span", "the death date range \(span) crosses rule eras (\(ids))")
            ])
        }
        guard found.start <= diedFrom && (found.endBefore.map { diedTo < $0 } ?? true) else {
            return .refused([
                Reason("era_span", "the death date range \(span) runs outside \(found.id)")
            ])
        }
        if let gap = found.gapCode {
            return .refused([Reason(gap, "\(span) falls in \(found.title): \(found.gapReason)")])
        }
        if !found.verified {
            let problems = joinedOr(found.problems, "not verified")
            return .refused([
                Reason("unverified_era", "rule era \(found.id) is not verified: \(problems)")
            ])
        }
        if !found.personChecked && !development {
            let problems = joinedOr(found.personProblems, "no recorded check")
            return .refused([
                Reason(
                    "not_person_checked",
                    "rule era \(found.id) has no recorded check that still counts: \(problems)")
            ])
        }
        return .ok(found)
    }

    // MARK: - Step 2: the family and the split

    /// The reads the settle makes partway through, each only where the engine makes it. The
    /// caller runs them: on the store inside its transaction, or from a test's recorded rows.
    public struct Reads {
        /// The `survivorship_rule` rows for the death's dates.
        public var survivorship: () throws -> [SurvivorshipRule]
        /// One person's `person_dates` row.
        public var personDates: (String) throws -> PersonDates
        /// `kin_over_bound`'s `over` column.
        public var kinOverBound: () throws -> Bool
        /// The `remote_kin` rows.
        public var remoteKin: () throws -> [RemoteKin]
        /// One of the era's quotes by id, as `quotes_cited` returns it.
        public var quote: (String) throws -> QuoteText

        public init(
            survivorship: @escaping () throws -> [SurvivorshipRule],
            personDates: @escaping (String) throws -> PersonDates,
            kinOverBound: @escaping () throws -> Bool,
            remoteKin: @escaping () throws -> [RemoteKin],
            quote: @escaping (String) throws -> QuoteText
        ) {
            self.survivorship = survivorship
            self.personDates = personDates
            self.kinOverBound = kinOverBound
            self.remoteKin = remoteKin
            self.quote = quote
        }
    }

    /// "Survived 120 hours or more after birth": with only birth and life dates, a child is
    /// shown alive that long when a day it was alive (or its death day) is at least seven days
    /// after its latest possible birth day (the engine's `AFTER_BIRTH_DAYS`).
    public static let afterBirthDays = 7

    public static func plan(
        context ctx: DeathContext, era: Era, spouses spouseRows: [Kin], descendants descendantRows: [Kin],
        development: Bool, reads: Reads
    ) throws -> Outcome<Plan> {
        let x = ctx.id
        let name = ctx.name
        guard let diedFrom = ctx.diedFrom, let diedTo = ctx.diedTo else {
            return .refused([Reason("no_death_date", "\(name) has no recorded date of death")])
        }
        var spouses = spouseRows
        var descendants = descendantRows

        // People whose death order with this one the record cannot show, first seen first.
        var togetherOrder: [String] = []
        var together: [String: Kin] = [:]
        for kin in spouses + descendants where kin.status == "simultaneous" {
            if together[kin.id] == nil { togetherOrder.append(kin.id) }
            together[kin.id] = kin
        }
        var survivorship: SurvivorshipRule?
        if !together.isEmpty {
            switch survivorshipRule(
                name: name, diedFrom: diedFrom, diedTo: diedTo,
                others: togetherOrder.map { together[$0]!.name }, rules: try reads.survivorship(),
                development: development)
            {
            case .refused(let reasons): return .refused(reasons)
            case .ok(let rule): survivorship = rule
            }
            spouses = spouses.map { together[$0.id] != nil ? $0.with(status: "predeceased") : $0 }
            descendants = descendants.map {
                together[$0.id] != nil ? $0.with(status: "predeceased") : $0
            }
        }
        var afterBornLines: [String] = []
        if era.quoteIDs.contains(afterBornQuote) {
            (descendants, afterBornLines) = try afterBorn(context: ctx, descendants: descendants, reads: reads)
        }

        let (spouse, reasons) = checkFamily(
            era: era, name: name, election: ctx.election, spouses: spouses,
            descendants: descendants, decedent: x)
        if !reasons.isEmpty { return .refused(reasons) }
        let dyingTogether = togetherOrder.map { together[$0]!.name }

        let children = childrenByParent(descendants)
        let hasLines = !liveLines(x, children).isEmpty
        if spouse == nil && !hasLines && byDegree(era) {
            return try settleByDegree(
                context: ctx, era: era, survivorship: survivorship, dyingTogether: dyingTogether,
                development: development, reads: reads)
        }
        let takes = spouse != nil && spouseTakes(era, election: ctx.election, hasLines: hasLines)
        let planned = try planShares(
            era: era, decedent: x, spouse: takes ? spouse : nil, descendants: descendants)
        if let refusal = checkShares(planned, name) { return .refused([refusal]) }

        var names: [String: String] = [:]
        for kin in spouses + descendants { names[kin.id] = kin.name }
        let unrecorded = Set(descendants.filter(\.birthUnrecorded).map(\.id))
        var assumptions = planned.filter { unrecorded.contains($0.heir) }.map {
            "\(names[$0.heir]!)'s birth date is not recorded; treated as born before \(name) died"
        }
        // Every child link a share passes through, each once, in the order the plan reaches
        // them. Python's dict keeps the last row per id and keeps a nil parent, so this map
        // stores `.some(nil)` rather than dropping the key; an empty parent means the decedent,
        // as Python's `or x` reads it.
        var parentOf: [String: String?] = [:]
        for kin in descendants { parentOf[kin.id] = .some(kin.parent) }
        var linked: [(child: String, parent: String)] = []
        for part in planned {
            var at = part.heir
            while let up = parentOf[at], at != x {
                let link = (child: at, parent: up.flatMap { $0.isEmpty ? nil : $0 } ?? x)
                if !linked.contains(where: { $0 == link }) { linked.append(link) }
                at = link.parent
            }
        }
        assumptions += linked.map { linkAssumption(child: names[$0.child]!, parent: names[$0.parent] ?? name) }
        assumptions += afterBornLines
        if let spouse {
            assumptions.insert(
                "\(spouse.name) is treated as married to \(name) at the death, as entered", at: 0)
        }
        if let survivorship {
            assumptions += survivorshipLines(survivorship, together: dyingTogether, decedent: name)
        }
        if let spouse, !takes {
            if ctx.election == "dower" {
                assumptions.append(
                    "\(spouse.name) took dower, so she has no share of the fee; the land is"
                        + " subject to her dower")
            } else {
                assumptions.append(
                    "the record shows \(spouse.name) made no election of a child's part, so she"
                        + " has no share of the fee")
            }
        }
        return .ok(
            Plan(
                decedent: x, eraID: era.id, shares: planned, assumptions: assumptions,
                personChecked: era.personChecked && (survivorship?.personChecked ?? true)))
    }

    /// The engine's `_finish` checks on a plan before anything is written: the shares sum to
    /// exactly 1, each is above 0 and at most 1, and each fits 64-bit integers.
    static func checkShares(_ planned: [PlannedShare], _ name: String) -> Reason? {
        if planned.map(\.share).sum() != .one {
            return notOne(name)
        }
        if !planned.allSatisfy({ $0.share > .zero && $0.share <= .one }) {
            return Reason(
                "share_out_of_bounds",
                "a share in \(name)'s estate is not above 0 and at most 1, so the era's rule"
                    + " values cannot be right")
        }
        if !planned.allSatisfy(\.share.fitsInt64) {
            return outOfRangeReason(name)
        }
        return nil
    }

    /// The engine's `survivorship_lines`: how a simultaneous-death rule treats each person who
    /// died with the decedent.
    public static func survivorshipLines(_ rule: SurvivorshipRule, together: [String], decedent: String) -> [String] {
        together.map { kin in
            "no evidence shows whether \(kin) or \(decedent) died first, so under"
                + " \(rule.cite) \(kin) is treated"
                + " as dying before \(decedent) in \(decedent)'s estate: \"\(rule.quoteText)\""
                + " (\(rule.quoteURL))"
        }
    }

    /// The engine's `_before_anniversary`: is `day` before the `months`-month anniversary of
    /// `start`? Past the last date a date can hold, every date is before it.
    static func beforeAnniversary(_ day: CivilDate, _ start: CivilDate, months: Int) -> Bool {
        guard let anniversary = start.adding(months: months) else { return true }
        return day < anniversary
    }

    /// The engine's `_after_born`: each child born after the death counts as a child in being at
    /// it when the record shows the birth before the ten-month anniversary of the earliest
    /// possible death day and the child alive at least seven days after the latest possible
    /// birth day. Conception before the death is assumed, and the line says so.
    static func afterBorn(context ctx: DeathContext, descendants: [Kin], reads: Reads) throws -> ([Kin], [String]) {
        guard descendants.contains(where: { $0.status == "born_after" && $0.depth == 1 }) else {
            return (descendants, [])
        }
        let name = ctx.name
        // A day the decedent was alive inside the death range moves the earliest death day.
        let own = try reads.personDates(ctx.id)
        guard let earliest = [ctx.diedFrom, own.aliveOn].compactMap({ $0 }).max() else {
            return (descendants, [])
        }
        var out: [Kin] = []
        var lines: [String] = []
        var cited: QuoteText?
        for kin in descendants {
            guard kin.status == "born_after" && kin.depth == 1 else {
                out.append(kin)
                continue
            }
            let dates = try reads.personDates(kin.id)
            let aliveUntil = [dates.diedFrom, dates.aliveOn].compactMap { $0 }.max()
            if let bornTo = dates.bornTo, beforeAnniversary(bornTo, earliest, months: 10), let aliveUntil,
                aliveUntil.dayNumber - bornTo.dayNumber >= afterBirthDays
            {
                out.append(kin.with(status: "survives"))
                let quote = try cited ?? reads.quote(afterBornQuote)
                cited = quote
                lines.append(
                    "\(kin.name) was born after \(name) died. The record shows the birth before the"
                        + " ten-month anniversary of the death and \(kin.name) alive at least seven days"
                        + " after the birth, so 120 hours of life with every date on one clock, and"
                        + " conception before the death is assumed, which a family has no field to"
                        + " record. So under \(quote.cite) \(kin.name) is treated as a child in being at"
                        + " the death: \"\(quote.text)\" (\(quote.url))")
            } else {
                out.append(kin)
            }
        }
        return (out, lines)
    }

    /// The engine's `_settle_by_degree`: a death that left no spouse and no line of descent.
    /// kin_over_bound is asked first, so no relative past the reads is cut off.
    static func settleByDegree(
        context ctx: DeathContext, era: Era, survivorship found: SurvivorshipRule?, dyingTogether earlier: [String],
        development: Bool, reads: Reads
    ) throws -> Outcome<Plan> {
        let x = ctx.id
        let name = ctx.name
        if try reads.kinOverBound() { return .refused([kinTooDeep(name)]) }
        var rows = try reads.remoteKin()
        var simultaneous: [String: String] = [:]
        for r in rows where r.status == "simultaneous" { simultaneous[r.id] = r.name }
        var together = codePointSorted(Array(simultaneous.keys)).map { (id: $0, name: simultaneous[$0]!) }
        if !together.isEmpty {
            // Whichever died first, the same shares: then no simultaneous-death rule is needed.
            let first = rows.map { $0.status == "simultaneous" ? $0.with(status: "predeceased") : $0 }
            let after = rows.map { $0.status == "simultaneous" ? $0.with(status: "survives") : $0 }
            if planByDegree(decedent: x, who: name, rows: first) == planByDegree(decedent: x, who: name, rows: after) {
                rows = first
                together = []
            }
        }
        var survivorship = found
        var dying = earlier
        if !together.isEmpty {
            if survivorship == nil {
                guard let diedFrom = ctx.diedFrom, let diedTo = ctx.diedTo else {
                    return .refused([Reason("no_death_date", "\(name) has no recorded date of death")])
                }
                switch survivorshipRule(
                    name: name, diedFrom: diedFrom, diedTo: diedTo, others: together.map(\.name),
                    rules: try reads.survivorship(), development: development)
                {
                case .refused(let reasons): return .refused(reasons)
                case .ok(let rule): survivorship = rule
                }
            }
            rows = rows.map { $0.status == "simultaneous" ? $0.with(status: "predeceased") : $0 }
            dying += together.map(\.name)
        }
        let degreePlan: DegreePlan
        switch planByDegree(decedent: x, who: name, rows: rows) {
        case .refused(let reasons): return .refused(reasons)
        case .plan(let plan): degreePlan = plan
        }
        let planned = degreePlan.shares
        if let refusal = checkShares(planned, name) { return .refused([refusal]) }

        var names: [String: String] = [:]
        for r in rows { names[r.id] = r.name }
        names[x] = name
        var assumptions = planned.filter { degreePlan.paths[$0.heir]!.birthUnrecorded }.map {
            "\(names[$0.heir]!)'s birth date is not recorded; treated as born before \(name) died"
        }
        var linked: [ChildLink] = []
        for part in planned {
            let path = degreePlan.paths[part.heir]!
            var links = zip(path.up, path.up.dropFirst()).map { ChildLink(child: $0, parent: $1) }
            links += zip(path.down, path.down.dropFirst()).map { ChildLink(child: $1, parent: $0) }
            linked += links.filter { !linked.contains($0) }
        }
        assumptions += linked.map { kinLinkAssumption(child: names[$0.child]!, parent: names[$0.parent]!) }
        assumptions += planned.filter { $0.quote == parentsQuote }.map {
            "\(names[$0.heir]!) is treated as not having lost the right to inherit from \(name) by"
                + " abandoning \(name) as a minor child, which a family has no field to record"
        }
        if era.quoteIDs.contains(halfBloodQuote) {
            var pairs: [(head: String, other: String)] = []
            for h in degreePlan.halfBlood where !pairs.contains(where: { $0 == (h.head, h.other) }) {
                pairs.append((h.head, h.other))
            }
            if !pairs.isEmpty {
                let half = try reads.quote(halfBloodQuote)
                for pair in pairs {
                    assumptions.append(
                        "\(names[pair.head]!) has one parent in common with \(names[pair.other]!) in the"
                            + " record; under \(half.cite) the half-blood are treated equally with the"
                            + " whole-blood, so the share is the same either way: \"\(half.text)\""
                            + " (\(half.url))")
                }
            }
        }
        if let survivorship {
            assumptions += survivorshipLines(survivorship, together: dying, decedent: name)
        }
        return .ok(
            Plan(
                decedent: x, eraID: era.id, shares: planned, assumptions: assumptions,
                personChecked: era.personChecked && (survivorship?.personChecked ?? true)))
    }

    /// The engine's `kin_link_assumption`: what a nearest-degree share assumes about each
    /// CHILD_OF link of its path.
    public static func kinLinkAssumption(child: String, parent: String) -> String {
        "\(child) is treated as a birth child of \(parent): not adopted out, and not born outside"
            + " the marriage without proof, as entered."
    }

    /// The engine's `_kin_too_deep`: asked before the relative reads.
    public static func kinTooDeep(_ name: String) -> Reason {
        Reason(
            "descent_too_deep",
            "\(name) has a relative more than \(descentBound) generations up, or more than"
                + " \(descentBound) down from a common ancestor, more than the relative reads follow")
    }

    /// The engine's `link_assumption`: what a settled share assumes about one child link. The
    /// family has no field for adoption, birth outside the marriage or a killer, so it is stated.
    public static func linkAssumption(child: String, parent: String) -> String {
        "\(child) is treated as a birth child able to inherit from \(parent): not adopted out,"
            + " not born outside the marriage without proof, not the parent's killer, as entered."
    }

    /// A child link as entered: `child` is a child of `parent`.
    public struct ChildLink: Equatable, Sendable {
        public let child: String
        public let parent: String

        public init(child: String, parent: String) {
            self.child = child
            self.parent = parent
        }
    }

    /// The child links of one share's line of descent, from the person who gave it (`from`) down
    /// to the heir (`to`), top first, as the web's `childLineAssumptions` finds them. Empty when
    /// `to` is `from` or is not below `from` (a spouse).
    public static func childLinks(from: String, to: String, links: [ChildLink]) -> [ChildLink] {
        var visited: Set<String> = []
        func line(_ child: String) -> [ChildLink]? {
            if child == from { return [] }
            guard visited.insert(child).inserted else { return nil }
            for link in links where link.child == child {
                if let earlier = line(link.parent) { return earlier + [link] }
            }
            return nil
        }
        return line(to) ?? []
    }

    /// The link sentences for one share's line of descent (``childLinks(from:to:links:)``), each
    /// name looked up in `names`, or the id.
    public static func childLine(from: String, to: String, links: [ChildLink], names: [String: String]) -> [String] {
        childLinks(from: from, to: to, links: links).map {
            linkAssumption(child: names[$0.child] ?? $0.child, parent: names[$0.parent] ?? $0.parent)
        }
    }

    /// The engine's `_survivorship_for`.
    static func survivorshipRule(
        name: String, diedFrom: CivilDate, diedTo: CivilDate, others: [String],
        rules: [SurvivorshipRule], development: Bool
    ) -> Outcome<SurvivorshipRule> {
        let span = diedFrom == diedTo ? "\(diedFrom)" : "\(diedFrom) to \(diedTo)"
        let who = codePointSorted(others).joined(separator: ", ")
        let found = rules.filter { $0.covers(from: diedFrom, to: diedTo) }
        guard found.count == 1 else {
            return .refused([
                Reason(
                    "simultaneous_death_rule_unread",
                    "no evidence shows whether \(who) or \(name) died first, and no single"
                        + " simultaneous-death rule has been read for a death on \(span)")
            ])
        }
        let rule = found[0]
        if !rule.verified {
            return .refused([
                Reason(
                    "unverified_survivorship_rule",
                    "rule \(rule.id) is not verified: \(joinedOr(rule.problems, "not verified"))")
            ])
        }
        if !rule.personChecked && !development {
            let problems = joinedOr(rule.personProblems, "no recorded check")
            return .refused([
                Reason(
                    "not_person_checked",
                    "rule \(rule.id) has no recorded check that still counts: \(problems)")
            ])
        }
        return .ok(rule)
    }

    /// The engine's `check_family`: every reason the record cannot be settled under this era.
    /// No reasons means it can be, with the surviving spouse if there is one.
    public static func checkFamily(
        era: Era, name: String, election: String?, spouses: [Kin], descendants: [Kin],
        decedent: String
    ) -> (spouse: Kin?, reasons: [Reason]) {
        var reasons = familyReasons(
            name: name, spouses: spouses, descendants: descendants,
            afterBorn: era.quoteIDs.contains(afterBornQuote))
        if !reasons.isEmpty { return (nil, reasons) }

        let surviving = spouses.filter { $0.status == "survives" }
        let spouse = surviving.first
        let children = childrenByParent(descendants)
        let lines = liveLines(decedent, children)
        if spouse == nil && lines.isEmpty && byDegree(era) {
            // Settled by degree (planByDegree), or refused there.
        } else if spouse == nil && lines.isEmpty {
            reasons.append(
                Reason(
                    "no_heirs_in_scope",
                    "no spouse or descendant survived \(name); other relatives are not covered"))
        } else if spouse == nil
            && !(children[decedent] ?? []).contains(where: { $0.status == "survives" })
        {
            reasons.append(
                Reason(
                    "all_children_predeceased",
                    "every child of \(name) died first and no spouse survived; the statute's"
                        + " nearest-degree rule for that case is not modeled"))
        }
        if let spouse, let rule = era.spouse {
            if rule.appliesTo == "widow" && spouse.sex != "F" {
                reasons.append(
                    Reason(
                        "spouse_not_covered",
                        "this rule era covers widows only; \(spouse.name) is not recorded as one"))
            }
            if rule.requiresElection && !lines.isEmpty && election == nil {
                reasons.append(
                    Reason(
                        "election_unknown",
                        "the record does not say whether \(spouse.name) took dower or a child's part"))
            }
            if !lines.isEmpty && rule.unsettledLineCounts.contains(lines.count)
                && spouseTakes(era, election: election, hasLines: true)
            {
                reasons.append(
                    Reason(
                        "shares_count_unsettled",
                        "\(name) left a spouse and exactly \(lines.count) child lines; whether the"
                            + " statute's count of shares includes the spouse is not settled, and the two"
                            + " readings give different shares"))
            }
        }
        return (spouse, reasons)
    }

    /// The first part of the engine's `check_family`: the reasons about the family itself, before
    /// any era's own rule. The state worksheet runs only this part (state-settle.ts calls the
    /// web's `checkFamily` with no after-born test), so `afterBorn` is false there.
    public static func familyReasons(name: String, spouses: [Kin], descendants: [Kin], afterBorn: Bool) -> [Reason] {
        var reasons: [Reason] = []
        // Spouse by spouse, as the engine checks them: one born after the death, then one whose
        // survival the record cannot show.
        for s in spouses {
            switch s.status {
            case "born_after": reasons.append(spouseBornAfter(s, name))
            case "unclear": reasons.append(unclear(s.name, name))
            default: break
            }
        }
        let surviving = spouses.filter { $0.status == "survives" }
        if surviving.count > 1 {
            let who = surviving.map(\.name).joined(separator: ", ")
            reasons.append(Reason("two_spouses", "more than one spouse survived \(name): \(who)"))
        }

        var seen: [String: Int] = [:]
        for kin in descendants { seen[kin.id, default: 0] += 1 }
        for id in codePointSorted(Array(seen.keys)) where seen[id]! > 1 {
            let who = descendants.first { $0.id == id }!.name
            reasons.append(
                Reason("two_lines_of_descent", "\(who) descends from \(name) by \(seen[id]!) lines"))
        }
        for kin in descendants {
            switch kin.status {
            case "born_after" where kin.depth == 1 && afterBorn:
                reasons.append(
                    Reason(
                        "posthumous_child",
                        "\(kin.name) was born after \(name) died, and the record does not show the birth"
                            + " before the ten-month anniversary of the death and a day \(kin.name) was alive"
                            + " at least seven days after the birth, the engine's test for 120 hours of life"))
            case "born_after" where kin.depth == 1:
                reasons.append(
                    Reason("posthumous_child", "\(kin.name) was born after \(name) died; not modeled"))
            case "born_after":
                reasons.append(Reason("born_after", "\(kin.name) was born after \(name) died"))
            case "birth_unclear":
                reasons.append(
                    Reason("birth_unclear", "\(kin.name)'s birth date range overlaps \(name)'s death"))
            case "unclear":
                reasons.append(unclear(kin.name, name))
            default:
                break
            }
        }
        return reasons
    }

    /// The engine's `spouse_takes`: does the surviving spouse take a share of the fee?
    public static func spouseTakes(_ era: Era, election: String?, hasLines: Bool) -> Bool {
        guard hasLines, let rule = era.spouse, rule.requiresElection else { return true }
        return election == "child_part"
    }

    /// The engine's `plan_shares`: the spouse's share first, the rest per stirpes down the
    /// live lines.
    public static func planShares(era: Era, decedent: String, spouse: Kin?, descendants: [Kin])
        throws(Failure) -> [PlannedShare]
    {
        let children = childrenByParent(descendants)
        let lines = liveLines(decedent, children)
        var planned: [PlannedShare] = []
        var rest = Rational.one
        if let spouse {
            if lines.isEmpty {
                return [PlannedShare(heir: spouse.id, share: .one, quote: spouseAlone)]
            }
            guard let rule = era.spouse else { throw .eraHasNoSpouseRule(era.id) }
            guard let floor = try? Rational(rule.floorNum, rule.floorDen) else {
                throw .spouseFloorInvalid(era.id)
            }
            let childsPart = Rational.reciprocal(lines.count + 1)
            let share = max(childsPart, floor)
            // When the floor beats a child's part, the share rests on the clause that sets it.
            let quote = (floor > childsPart ? rule.floorQuote : nil) ?? spouseWithDescendants
            planned.append(PlannedShare(heir: spouse.id, share: share, quote: quote))
            rest = rest - share
        }

        func give(_ parent: String, _ amount: Rational) {
            let heirs = liveLines(parent, children)
            for kin in heirs {
                let part = amount.divided(by: heirs.count)
                if kin.status == "survives" {
                    planned.append(PlannedShare(heir: kin.id, share: part, quote: descendantsQuote))
                } else {
                    give(kin.id, part)
                }
            }
        }
        give(decedent, rest)
        return planned
    }

    /// The engine's `live_lines`: children of `parent` who survived, or who died first but
    /// left a surviving line.
    public static func liveLines(_ parent: String, _ children: [String: [Kin]]) -> [Kin] {
        (children[parent] ?? []).filter {
            $0.status == "survives"
                || ($0.status == "predeceased" && !liveLines($0.id, children).isEmpty)
        }
    }

    static func childrenByParent(_ descendants: [Kin]) -> [String: [Kin]] {
        var children: [String: [Kin]] = [:]
        for kin in descendants { children[kin.parent ?? "", default: []].append(kin) }
        return children
    }

    public static func descentTooDeep(_ name: String) -> Reason {
        Reason(
            "descent_too_deep",
            "\(name) has a descendant more than \(descentBound) generations down, more than the"
                + " descendant reads follow")
    }

    /// The engine's `_chain_too_deep`: asked after a death's shares are written, inside its
    /// transaction, when `chain_over_bound` finds a longer chain.
    public static func chainTooDeep(_ name: String) -> Reason {
        Reason(
            "chain_too_deep",
            "settling \(name)'s estate would pass a share through more than \(chainBound)"
                + " deaths in a row from its first holder, more than the holdings reads follow")
    }

    public static func outOfRangeReason(_ name: String) -> Reason {
        Reason(outOfRange, "a share in \(name)'s estate is too small to write exactly in 64-bit integers")
    }

    /// The engine's check on the `sum_shares` row: both digit strings, parsed as `wire_int`
    /// parses them, must be exactly 1. An unreduced total such as 2/2 is not 1 here either.
    public static func sumIsOne(num: String, den: String) throws(Rational.Failure) -> Bool {
        let n = try Rational.wireInteger(num)
        let d = try Rational.wireInteger(den)
        return n == 1 && d == 1
    }

    /// The court check's and the export's outcome for a death after a refused one: it is not
    /// settled at all (`court_check.replay`).
    public static func earlierDeathRefused(_ blocked: String) -> Reason {
        Reason("earlier_death_refused", "not replayed: the death of \(blocked) was refused first")
    }

    public static func notOne(_ name: String) -> Reason {
        Reason("shares_do_not_sum", "the shares for \(name)'s death do not add up to exactly 1")
    }

    static func unclear(_ who: String, _ decedent: String) -> Reason {
        Reason(
            "survivorship_unclear",
            "the record does not show whether \(who) outlived \(decedent): no date places them alive,"
                + " or dead, on a day after \(decedent)'s last possible death day")
    }

    /// The engine's `spouse_born_after` sentence: "on" one birth day, or "between" the range's
    /// ends. Python reads the range only when `born_from` is set and prints a missing end as
    /// `None`; the read sets born_after only when `born_from` is set.
    static func spouseBornAfter(_ spouse: Kin, _ decedent: String) -> Reason {
        let (first, last) = spouse.bornFrom.map { ($0.description, spouse.bornTo?.description ?? "None") }
            ?? ("None", "None")
        let when = first == last ? "on \(first)" : "between \(first) and \(last)"
        return Reason("spouse_born_after", "\(spouse.name) was born \(when), after \(decedent) died")
    }

    static func joinedOr(_ items: [String], _ fallback: String) -> String {
        items.isEmpty ? fallback : items.joined(separator: "; ")
    }

    /// Python's `sorted()` on strings: by Unicode code point.
    static func codePointSorted(_ items: [String]) -> [String] {
        items.sorted(by: codePointLess)
    }

    /// Python's `<` on strings: by Unicode code point.
    static func codePointLess(_ a: String, _ b: String) -> Bool {
        a.unicodeScalars.map(\.value).lexicographicallyPrecedes(b.unicodeScalars.map(\.value))
    }
}
