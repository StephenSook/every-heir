import EveryHeirCore
import Foundation

/// The state answers on "Land in another state": the land's state and, for land outside Georgia,
/// the facts the state rules read, as the page's state-family-fields.tsx asks them. The family
/// itself (people, marriages, child links, the inheritance question) is an ``OwnFamilyEntry``,
/// checked the same way as "Start your own family".
struct StateLandEntry: Equatable, Sendable {
    var state = "GA"
    /// A birth year or date for each person, by row id.
    var born: [String: String] = [:]
    /// "Are all of X's children, grandchildren and later generations listed?"
    var complete: [String: Bool] = [:]
    /// "Does X's estate record show that nothing changes the usual land shares?"
    var rights: [String: Bool] = [:]
    /// Alabama: every parent who could inherit is entered, each with a child link.
    var parents: [String: Bool] = [:]
    /// Alabama: the estate record shows each surviving heir lived at least five days.
    var survival: [String: Bool] = [:]
    /// Florida: was this tract the person's homestead at death.
    var homestead: [String: Bool] = [:]

    /// The states whose engine reads the usual-shares answer (state-family-fields.tsx
    /// `usualShareStates`).
    static let usualShareStates: Set<String> = ["NC", "SC", "TX", "VA", "AL"]

    var otherState: Bool { state != "GA" }
    var asksUsualShares: Bool { Self.usualShareStates.contains(state) }

    static let birthMessage = "Enter each birth as a year, such as 1950, or as YYYY-MM-DD."

    /// The people who died: the first holder and each heir whose evidence is a death.
    static func deceased(_ entry: OwnFamilyEntry) -> [(id: String, name: String)] {
        [(OwnFamilyEntry.holderID, entry.name(OwnFamilyEntry.holderID) ?? "")]
            + entry.heirs.filter { $0.evidence == .died }.map { ($0.id, $0.name.trimmingCharacters(in: .whitespaces)) }
    }

    /// state-family-fields.tsx `birthSpan`: a year is its first to its last day.
    static func birthSpan(_ text: String) -> Edit.DateRange? {
        let value = text.trimmingCharacters(in: .whitespaces)
        if value.count == 4, let year = Int(value), year > 0 {
            return Edit.DateRange(
                from: CivilDate(year: year, month: 1, day: 1)!, to: CivilDate(year: year, month: 12, day: 31)!)
        }
        guard let day = OwnFamilyEntry.day(value) else { return nil }
        return Edit.DateRange(from: day, to: day)
    }

    enum Built: Equatable, Sendable {
        case family(StateWorksheet.Family, asOf: String)
        case message(String)
        case refused(String)
    }

    /// The worksheet's family from the checked calls, with this land's state and answers, as the
    /// page's OwnFamilyForm builds its StateFamily, and the date it opens on: the last recorded
    /// death.
    func family(_ entry: OwnFamilyEntry, calls: OwnFamilyEntry.Calls) -> Built {
        if let stop = calls.stop { return .refused(stop) }
        if otherState, born.values.contains(where: { !$0.trimmingCharacters(in: .whitespaces).isEmpty && Self.birthSpan($0) == nil }) {
            return .message(Self.birthMessage)
        }
        let deceased = Set(Self.deceased(entry).map(\.id))
        var people: [StateWorksheet.Family.Person] = []
        var holdings: [StateWorksheet.Family.Holding] = []
        var children: [(child: String, parent: String)] = []
        var marriages: [(a: String, b: String)] = []
        for call in calls.entries {
            switch call {
            case .person(let p):
                let birth = otherState ? born[p.id].flatMap(Self.birthSpan) : nil
                people.append(
                    StateWorksheet.Family.Person(
                        id: p.id, name: p.name, born: birth ?? p.born, died: p.died, aliveOn: p.aliveOn, sex: p.sex,
                        spouseElection: p.spouseElection,
                        descendantsComplete: otherState ? complete[p.id] : nil,
                        specialRightsResolved: otherState ? rights[p.id] : nil,
                        alabamaParentsComplete: state == "AL" ? parents[p.id] : nil,
                        alabamaSurvivalConfirmed: state == "AL" ? survival[p.id] : nil))
            case .holding(let h):
                let answers = state == "FL"
                    ? homestead.filter { deceased.contains($0.key) }.sorted { $0.key < $1.key }.map {
                        StateWorksheet.Family.Homestead(person: $0.key, answer: $0.value)
                    } : []
                holdings.append(
                    StateWorksheet.Family.Holding(
                        person: h.person, tract: h.tract, tractName: h.tractName, num: h.num, den: h.den, state: state,
                        homestead: answers))
            case .marriage(let a, let b):
                marriages.append((a, b))
            case .child(let child, let parent):
                children.append((child, parent))
            }
        }
        guard let span = entry.deathSpan else { return .message(OwnFamilyEntry.deathMessage) }
        let ends = [span.to] + entry.heirs.filter { $0.evidence == .died }.map { $0.diedTo ?? $0.day }
        return .family(
            StateWorksheet.Family(people: people, children: children, marriages: marriages, holdings: holdings, deaths: nil),
            asOf: ends.max() ?? span.to)
    }
}
