/// One edit after deaths have settled, ported from `Graph.edit`, `_edit`, `_apply`, `_move_dates`,
/// `add_person`, `add_child`, `add_marriage` and `deaths_ordered` in `src/everyheir/engine.py`.
///
/// The app runs one write transaction per edit, as the engine does: read `deaths`, run
/// `clear_derived`, apply the change (its guard reads, then its write), read `deaths` again,
/// settle again every death that was settled before, in that order, and commit or roll back as
/// ``replay(before:after:settle:)`` decides. This file holds every decision between those reads
/// and writes, with the engine's codes and sentences; the reads happen through closures, at the
/// point where the engine makes them.
public enum Edit {
    /// A [from, to] pair of days, as a change carries a date range.
    public struct DateRange: Equatable, Sendable {
        public let from: CivilDate
        public let to: CivilDate

        public init(from: CivilDate, to: CivilDate) {
            self.from = from
            self.to = to
        }
    }

    /// A date a `move_dates` change names, or leaves as it is. Set to nil, it removes the date.
    public enum Field<Value: Equatable & Sendable>: Equatable, Sendable {
        case keep
        case set(Value?)
    }

    public struct Person: Equatable, Sendable {
        public let id: String
        public let name: String
        public let born: DateRange?
        public let died: DateRange?
        public let aliveOn: CivilDate?
        public let sex: String?
        public let spouseElection: String?

        public init(
            id: String, name: String, born: DateRange? = nil, died: DateRange? = nil,
            aliveOn: CivilDate? = nil, sex: String? = nil, spouseElection: String? = nil
        ) {
            self.id = id
            self.name = name
            self.born = born
            self.died = died
            self.aliveOn = aliveOn
            self.sex = sex
            self.spouseElection = spouseElection
        }
    }

    public struct MoveDates: Equatable, Sendable {
        public let id: String
        public let born: Field<DateRange>
        public let died: Field<DateRange>
        public let aliveOn: Field<CivilDate>

        public init(
            id: String, born: Field<DateRange> = .keep, died: Field<DateRange> = .keep,
            aliveOn: Field<CivilDate> = .keep
        ) {
            self.id = id
            self.born = born
            self.died = died
            self.aliveOn = aliveOn
        }
    }

    /// The change kinds `Graph.edit` takes. `unknown` keeps a kind the engine would refuse.
    public enum Change: Equatable, Sendable {
        case addPerson(Person)
        case addChild(child: String, parent: String)
        case addMarriage(a: String, b: String)
        case moveDates(MoveDates)
        case unknown(String)
    }

    // MARK: - Guards, in the engine's order

    static let sexes: Set<String> = ["F", "M"]
    static let elections: Set<String> = ["child_part", "dower", "none"]

    /// `_check_range`: a range whose start is after its end.
    public static func checkRange(_ label: String, _ range: DateRange?) -> Reason? {
        guard let range, range.from > range.to else { return nil }
        return Reason("bad_date_range", "\(label) range \(range.from) to \(range.to) runs backwards")
    }

    /// The checks `add_person` makes before its write. The write itself can still be refused
    /// by the store as ``duplicatePerson(_:)``.
    public static func checkPerson(_ p: Person) -> Reason? {
        if let reason = checkRange("birth", p.born) ?? checkRange("death", p.died) { return reason }
        if let born = p.born, let died = p.died, born.from > died.to {
            return Reason("bad_date_range", "\(p.name) is born after they died")
        }
        if let alive = p.aliveOn, let died = p.died, alive > died.to {
            return Reason("bad_date_range", "\(p.name) is recorded alive after their death")
        }
        if let sex = p.sex, !sexes.contains(sex) {
            return Reason("bad_value", "sex must be F, M or unrecorded, not \(repr(sex))")
        }
        if let election = p.spouseElection, !elections.contains(election) {
            return Reason("bad_value", "unknown election \(repr(election))")
        }
        return nil
    }

    /// The store's uniqueness constraint refused a second person with this id.
    public static func duplicatePerson(_ id: String) -> Reason {
        Reason("duplicate_person", "a person with id \(repr(id)) exists")
    }

    /// The `guard_add_child` row; no row means one of the two ids is not entered.
    public struct ChildGuard: Equatable, Sendable {
        public let cycle: Bool
        public let bornBeforeParent: Bool
        public let alreadyLinked: Bool
        /// The link would put a married couple in one line of descent.
        public let marriedInLine: Bool

        public init(cycle: Bool, bornBeforeParent: Bool, alreadyLinked: Bool, marriedInLine: Bool) {
            self.cycle = cycle
            self.bornBeforeParent = bornBeforeParent
            self.alreadyLinked = alreadyLinked
            self.marriedInLine = marriedInLine
        }
    }

    private static func descentLine(_ ids: [String], proposed: (String, String)? = nil) -> String {
        zip(ids, ids.dropFirst()).map { child, parent in
            let verb = proposed?.0 == child && proposed?.1 == parent ? "would be" : "is"
            return "\(repr(child)) \(verb) a child of \(repr(parent))"
        }.joined(separator: ", and ")
    }

    public static func checkChild(
        child: String, parent: String, guard row: ChildGuard?,
        cyclePath: () throws -> [String], marriedLinkPath: () throws -> [String]
    ) rethrows -> Reason? {
        guard let row else {
            return Reason("unknown_person", "\(repr(child)) or \(repr(parent)) has not been entered")
        }
        if row.cycle {
            let ids = child == parent ? [child, parent] : try cyclePath()
            let line = descentLine(ids, proposed: (child, parent))
            return Reason("cycle", "\(repr(child)) would become their own ancestor: \(line)")
        }
        if row.bornBeforeParent {
            return Reason("child_born_before_parent", "\(repr(child)) is born before \(repr(parent))")
        }
        if row.alreadyLinked {
            return Reason("already_linked", "\(repr(child)) is already a child of \(repr(parent))")
        }
        if row.marriedInLine {
            let line = descentLine(try marriedLinkPath(), proposed: (child, parent))
            return Reason(
                "married_in_line", "linking \(repr(child)) to \(repr(parent)) would put a married couple in one line: \(line)")
        }
        return nil
    }

    /// Read the path only when the marriage guard finds a line of descent.
    public static func checkMarriage<E: Error>(
        a: String, b: String, countPeople: () throws(E) -> Int, inLine: () throws(E) -> Bool,
        path: () throws(E) -> [String]
    ) throws(E) -> Reason? {
        if a == b { return Reason("bad_value", "a person cannot marry themselves") }
        if try countPeople() != 2 {
            return Reason("unknown_person", "\(repr(a)) or \(repr(b)) has not been entered")
        }
        if try inLine() {
            let line = descentLine(try path())
            return Reason("married_in_line", "\(repr(a)) and \(repr(b)) are in one line of descent: \(line)")
        }
        return nil
    }

    /// The `person_dates` row.
    public struct PersonDates: Equatable, Sendable {
        public let name: String
        public let bornFrom: CivilDate?
        public let bornTo: CivilDate?
        public let diedFrom: CivilDate?
        public let diedTo: CivilDate?
        public let aliveOn: CivilDate?

        public init(
            name: String, bornFrom: CivilDate?, bornTo: CivilDate?, diedFrom: CivilDate?,
            diedTo: CivilDate?, aliveOn: CivilDate?
        ) {
            self.name = name
            self.bornFrom = bornFrom
            self.bornTo = bornTo
            self.diedFrom = diedFrom
            self.diedTo = diedTo
            self.aliveOn = aliveOn
        }
    }

    /// Someone whose death is recorded as simultaneous with this person's, as `guard_dates`
    /// returns them. A simultaneous death always has its dates: entering one needs them, and
    /// moving them away is refused.
    public struct Together: Equatable, Sendable {
        public let id: String
        public let diedFrom: CivilDate
        public let diedTo: CivilDate
        public let aliveOn: CivilDate?

        public init(id: String, diedFrom: CivilDate, diedTo: CivilDate, aliveOn: CivilDate?) {
            self.id = id
            self.diedFrom = diedFrom
            self.diedTo = diedTo
            self.aliveOn = aliveOn
        }
    }

    /// The `guard_dates` row.
    public struct DatesGuard: Equatable, Sendable {
        public let bornBeforeParent: Bool
        public let together: [Together]

        public init(bornBeforeParent: Bool, together: [Together]) {
            self.bornBeforeParent = bornBeforeParent
            self.together = together
        }
    }

    /// The dates `set_dates` writes. Nil removes a date.
    public struct NewDates: Equatable, Sendable {
        public let bornFrom: CivilDate?
        public let bornTo: CivilDate?
        public let diedFrom: CivilDate?
        public let diedTo: CivilDate?
        public let aliveOn: CivilDate?
    }

    /// `_move_dates` up to its write. `read` runs `person_dates` (nil when no row); `guardDates`
    /// runs `guard_dates` with the new birth range, and runs only once the dates pass.
    public static func moveDates<E: Error>(
        _ change: MoveDates, read: () throws(E) -> PersonDates?,
        guardDates: (_ bornFrom: CivilDate?, _ bornTo: CivilDate?) throws(E) -> DatesGuard
    ) throws(E) -> Outcome<NewDates> {
        guard let row = try read() else {
            return .refused([Reason("unknown_person", "\(repr(change.id)) has not been entered")])
        }
        let born: (CivilDate?, CivilDate?)
        switch change.born {
        case .keep: born = (row.bornFrom, row.bornTo)
        case .set(let range):
            if let reason = checkRange("birth", range) { return .refused([reason]) }
            born = (range?.from, range?.to)
        }
        let died: (CivilDate?, CivilDate?)
        switch change.died {
        case .keep: died = (row.diedFrom, row.diedTo)
        case .set(let range):
            if let reason = checkRange("death", range) { return .refused([reason]) }
            died = (range?.from, range?.to)
        }
        let aliveOn: CivilDate?
        switch change.aliveOn {
        case .keep: aliveOn = row.aliveOn
        case .set(let day): aliveOn = day
        }
        let name = row.name
        if let bornFrom = born.0, let diedTo = died.1, bornFrom > diedTo {
            return .refused([Reason("bad_date_range", "\(name) is born after they died")])
        }
        if let alive = aliveOn, let diedTo = died.1, alive > diedTo {
            return .refused([Reason("bad_date_range", "\(name) is recorded alive after their death")])
        }
        let found = try guardDates(born.0, born.1)
        if found.bornBeforeParent {
            return .refused([
                Reason(
                    "child_born_before_parent",
                    "the new dates put a child of \(name), or \(name), born before their parent")
            ])
        }
        for other in found.together {
            guard let diedFrom = died.0, let diedTo = died.1 else {
                return .refused([
                    Reason("bad_value", "\(name) died together with \(repr(other.id)) and needs a date")
                ])
            }
            if deathsOrdered((diedFrom, diedTo, aliveOn), (other.diedFrom, other.diedTo, other.aliveOn)) {
                return .refused([
                    Reason(
                        "deaths_ordered",
                        "the new dates show which of \(name) and \(repr(other.id)) died first;"
                            + " their deaths are recorded as simultaneous")
                ])
            }
        }
        return .ok(
            NewDates(bornFrom: born.0, bornTo: born.1, diedFrom: died.0, diedTo: died.1, aliveOn: aliveOn))
    }

    // MARK: - Entering a family before any death settles

    /// `_check_open`, the first check of every entry call: facts are frozen once any death is
    /// settled. `settledCount` is the `settled_count` read.
    public static func checkOpen(settledCount: Int) -> Reason? {
        guard settledCount != 0 else { return nil }
        return Reason("facts_frozen", "a death is already settled; enter the change in a new graph and replay")
    }

    /// A share of a tract, as `add_holding` takes it. The numerator and denominator are decimal
    /// integers (``Rational/wireInteger(_:)``), so the core is the only place they are numbers.
    public struct Holding: Equatable, Sendable {
        public let person: String
        public let tract: String
        public let tractName: String
        public let num: String
        public let den: String

        public init(person: String, tract: String, tractName: String, num: String, den: String) {
            self.person = person
            self.tract = tract
            self.tractName = tractName
            self.num = num
            self.den = den
        }
    }

    /// A `tract_holders` row, its share already read with `wire_int`.
    public struct Holder: Equatable, Sendable {
        public let person: String
        public let share: Rational

        public init(person: String, share: Rational) {
            self.person = person
            self.share = share
        }
    }

    /// `add_holding` up to its write, after ``checkOpen(settledCount:)``, in the engine's order:
    /// the fraction; a part past the store's 64-bit integer; `entered`, the `count_people` read
    /// for the holder; then `holders`, the `tract_holders` read. Each read runs only once the
    /// checks before it pass. Text that is not a decimal integer is refused with the engine's
    /// sentence for a fraction out of range: the engine takes integers and never sees text.
    public static func checkHolding<E: Error>(
        _ h: Holding, entered: () throws(E) -> Bool, holders: () throws(E) -> [Holder]
    ) throws(E) -> Reason? {
        let badValue = Reason("bad_value", "a holding must be a fraction above 0 and at most 1, not \(h.num)/\(h.den)")
        guard let num = try? Rational.wireInteger(h.num), let den = try? Rational.wireInteger(h.den),
            num > 0, num <= den, let share = try? Rational(num, den)
        else { return badValue }
        // The numerator is at most the denominator, so the denominator is the part to check.
        if Int64(exactly: den) == nil {
            return Reason("bad_value", "\(num)/\(den) has a part past \(Int64.max), the most Relate can hold")
        }
        if try !entered() {
            return Reason("unknown_person", "\(repr(h.person)) has not been entered")
        }
        let rows = try holders()
        if rows.contains(where: { $0.person == h.person }) {
            return Reason("duplicate_holding", "\(repr(h.person)) already holds \(repr(h.tract)); enter it once")
        }
        let total = (rows.map(\.share) + [share]).sum()
        if total > .one {
            return Reason("tract_over_one", "\(repr(h.tract)) would be held \(total), more than whole")
        }
        return nil
    }

    /// The holding's numerator and denominator as `add_holding` writes them: as given, not
    /// reduced, as the store's 64-bit integers. Nil when a part is not a decimal integer or does
    /// not fit 64 bits.
    public static func holdingParts(_ h: Holding) -> (num: Int64, den: Int64)? {
        guard let num = try? Rational.wireInteger(h.num), let den = try? Rational.wireInteger(h.den),
            let n = Int64(exactly: num), let d = Int64(exactly: den)
        else { return nil }
        return (n, d)
    }

    /// The engine refuses a change kind it does not know.
    public static func unknownKind(_ kind: String) -> Reason {
        Reason("bad_value", "unknown change kind \(repr(kind))")
    }

    /// `deaths_ordered`: do the dates show which of two people died first? Each is
    /// (died from, died to, alive on). One outlived the other when they died, or were alive, on
    /// a later day than the other's last possible death day.
    public static func deathsOrdered(
        _ a: (CivilDate, CivilDate, CivilDate?), _ b: (CivilDate, CivilDate, CivilDate?)
    ) -> Bool {
        func outlived(_ u: (CivilDate, CivilDate, CivilDate?), _ v: (CivilDate, CivilDate, CivilDate?)) -> Bool {
            u.0 > v.1 || (u.2.map { $0 > v.1 } ?? false)
        }
        return outlived(a, b) || outlived(b, a)
    }

    // MARK: - The replay and the decision

    /// A row of the `deaths` read: every person with a date of death, in date order.
    public struct DeathRow: Equatable, Sendable {
        public let id: String
        public let name: String
        public let settled: Bool

        public init(id: String, name: String, settled: Bool) {
            self.id = id
            self.name = name
            self.settled = settled
        }
    }

    /// What an edit did. Not committed: nothing in the store may change; `codes` says why and
    /// `death` names the settled death it would have left unsettled, if that is why. Committed:
    /// `replayed` lists the deaths settled again, in order, and `unsettled` the deaths that were
    /// not settled before the edit, left as they were.
    public struct Result: Equatable, Sendable {
        public let committed: Bool
        public let codes: [String]
        public let message: String
        public let death: String?
        public let replayed: [String]
        public let unsettled: [String]

        public static func refused(_ reason: Reason) -> Result {
            Result(
                committed: false, codes: [reason.code], message: reason.message, death: nil,
                replayed: [], unsettled: [])
        }
    }

    /// `_edit` after the change is applied: settle again, in the order of `after`, every death
    /// that was settled `before`, stopping at the first that no longer settles. `settle` runs one
    /// death's settle inside the edit's transaction and returns nil when it settled, or the
    /// reasons it was refused.
    public static func replay<E: Error>(
        before: [DeathRow], after: [DeathRow], settle: (DeathRow) throws(E) -> [Reason]?
    ) throws(E) -> Result {
        let settledBefore = Set(before.filter(\.settled).map(\.id))
        var replayed: [String] = []
        for death in after where settledBefore.contains(death.id) {
            if let reasons = try settle(death) {
                let why = reasons.map { "\($0.code): \($0.message)" }.joined(separator: "; ")
                return Result(
                    committed: false, codes: reasons.map(\.code),
                    message: "the edit would leave \(death.name)'s settled death unsettled: \(why)",
                    death: death.id, replayed: [], unsettled: [])
            }
            replayed.append(death.id)
        }
        let gone = Settle.codePointSorted(Array(settledBefore.subtracting(after.map(\.id))))
        if let first = gone.first {
            return Result(
                committed: false, codes: ["no_death_date"],
                message: "the edit would remove the settled death of \(gone.joined(separator: ", "))",
                death: first, replayed: [], unsettled: [])
        }
        return Result(
            committed: true, codes: [], message: "", death: nil, replayed: replayed,
            unsettled: after.map(\.id).filter { !settledBefore.contains($0) })
    }

    // MARK: - Python's repr of a string, for the ids the engine quotes in its sentences

    /// `repr(s)` for a `str`: single quotes unless the text holds a single quote and no double
    /// quote; backslash, the chosen quote, tab, newline, carriage return and other control
    /// characters escaped as Python escapes them.
    public static func repr(_ s: String) -> String {
        let quote: Character = s.contains("'") && !s.contains("\"") ? "\"" : "'"
        var out = String(quote)
        for scalar in s.unicodeScalars {
            switch scalar {
            case "\\": out += "\\\\"
            case "\t": out += "\\t"
            case "\n": out += "\\n"
            case "\r": out += "\\r"
            default:
                if Character(scalar) == quote {
                    out += "\\" + String(quote)
                } else if scalar.value < 0x20 || scalar.value == 0x7F {
                    let hex = String(scalar.value, radix: 16)
                    out += "\\x" + (hex.count == 1 ? "0" + hex : hex)
                } else {
                    out.unicodeScalars.append(scalar)
                }
            }
        }
        out.append(quote)
        return out
    }
}
