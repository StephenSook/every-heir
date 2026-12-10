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
    /// `usualShareStates`): North Carolina and New York only with a surviving spouse.
    static let usualShareStates: Set<String> = ["NY", "NC", "SC", "TX", "VA", "AL"]

    /// The page's note under the usual-shares question on New York land.
    static let newYorkNote =
        "For New York land, this includes N.Y. EPTL § 5-1.2, which can bar a spouse, for example after a divorce, a final separation judgment against the spouse, abandonment or a failure to support."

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

// MARK: - Answers that stop counting when the facts behind them change

/// The page's rules (state-family-fields.tsx, with the fixes lane's estate-facts rule) for the
/// answers a change to the family takes away, so an answer given about one set of facts is never
/// sent with another. The sheet makes every change through these, and ``follow(from:to:)`` after
/// each change to the family, as the page's effects run after each render.
extension StateLandEntry {
    /// The estate answers: rights, and the two Alabama answers.
    mutating func clearEstateAnswers(_ person: String) {
        rights[person] = nil
        parents[person] = nil
        survival[person] = nil
    }

    var answeredEstate: Set<String> { Set(rights.keys).union(parents.keys).union(survival.keys) }

    /// `stateLandAfterDeathEdit`: a person's death date changed, so their homestead answer and
    /// estate answers go.
    mutating func afterDeathEdit(_ person: String, before: [String]?, after: [String]?) {
        guard before != after else { return }
        homestead[person] = nil
        clearEstateAnswers(person)
    }

    /// The page's `clearCompleteLists`: a changed child link can change anyone's list of descendants.
    mutating func clearCompleteLists() { complete = [:] }

    /// `estateStatesByPerson` for the one tract: from its first holder, every person the land could
    /// reach through a child link answered yes or a marriage, when its state reads the usual-shares
    /// answer.
    static func estateStates(state: String, entry: OwnFamilyEntry) -> [String: Set<String>] {
        guard usualShareStates.contains(state) else { return [:] }
        var found: [String: Set<String>] = [:]
        var pending = [OwnFamilyEntry.holderID]
        var index = 0
        while index < pending.count {
            let person = pending[index]
            index += 1
            if found[person]?.contains(state) == true { continue }
            found[person, default: []].insert(state)
            for link in entry.children where link.parent == person && !link.child.isEmpty && link.eligible == true {
                pending.append(link.child)
            }
            for marriage in entry.marriages {
                if marriage.partner == person && !marriage.spouse.isEmpty { pending.append(marriage.spouse) }
                if marriage.spouse == person && !marriage.partner.isEmpty { pending.append(marriage.partner) }
            }
        }
        return found
    }

    /// `stateLandAfterEstateStateEdit`: a person whose set of states changed loses their estate
    /// answers.
    mutating func afterEstateStateEdit(before: [String: Set<String>], after: [String: Set<String>]) {
        for person in answeredEstate where (before[person] ?? []) != (after[person] ?? []) {
            clearEstateAnswers(person)
        }
    }

    /// The family facts every estate answer was given against (the page's `estateFacts`): each
    /// recorded death and day known alive, every marriage, and every child link with its answer to
    /// the inheritance question. A row still blank changes nothing, and names aren't facts the
    /// answers rest on.
    struct EstateFacts: Equatable, Sendable {
        let lives: [[String]]
        let marriages: [[String]]
        let links: [[String]]
    }

    static func estateFacts(_ entry: OwnFamilyEntry) -> EstateFacts {
        let lives =
            [[OwnFamilyEntry.holderID, "died", entry.death, ""]]
            + entry.heirs.filter { $0.evidence != nil || !$0.day.isEmpty }
            .map { [$0.id, $0.evidence?.rawValue ?? "", $0.day, $0.diedTo ?? ""] }
        let marriages = entry.marriages.filter { !$0.partner.isEmpty && !$0.spouse.isEmpty }
            .map { [$0.partner, $0.spouse, $0.sex] }.sorted { $0.lexicographicallyPrecedes($1) }
        let links = entry.children.filter { !$0.child.isEmpty && !$0.parent.isEmpty }
            .map { [$0.child, $0.parent, $0.eligible.map { $0 ? "yes" : "no" } ?? ""] }
            .sorted { $0.lexicographicallyPrecedes($1) }
        return EstateFacts(lives: lives, marriages: marriages, links: links)
    }

    /// `stateLandAfterEstateFactsEdit`: once the family facts change, every estate answer goes.
    mutating func afterEstateFactsEdit(from old: OwnFamilyEntry, to new: OwnFamilyEntry) {
        guard Self.estateFacts(old) != Self.estateFacts(new) else { return }
        for person in answeredEstate { clearEstateAnswers(person) }
    }

    /// The page's effects after a change to the family: the land's reach and each person's estate
    /// facts are compared with what they were.
    mutating func follow(from old: OwnFamilyEntry, to new: OwnFamilyEntry) {
        afterEstateStateEdit(
            before: Self.estateStates(state: state, entry: old), after: Self.estateStates(state: state, entry: new))
        afterEstateFactsEdit(from: old, to: new)
    }

    /// The State picker (`StateLandFields`): a new state takes the homestead answers, and every
    /// person whose reach changed loses their estate answers.
    mutating func setState(_ next: String, entry: OwnFamilyEntry) {
        let before = Self.estateStates(state: state, entry: entry)
        state = next
        homestead = [:]
        afterEstateStateEdit(before: before, after: Self.estateStates(state: next, entry: entry))
    }

    // MARK: Changes to the family that carry their own clearing

    /// The first holder's death field.
    mutating func setDeath(_ text: String, in entry: inout OwnFamilyEntry) {
        let before = entry.deathSpan.map { [$0.from, $0.to] }
        entry.death = text
        afterDeathEdit(OwnFamilyEntry.holderID, before: before, after: entry.deathSpan.map { [$0.from, $0.to] })
    }

    /// The death span an heir's evidence gives, as the page's `updateEvidence` reads it.
    static func deathSpan(_ heir: OwnFamilyEntry.Heir) -> [String]? {
        heir.evidence == .died ? [heir.day, heir.diedTo ?? heir.day] : nil
    }

    /// An heir's survival evidence or evidence date.
    mutating func updateHeir(
        _ id: String, in entry: inout OwnFamilyEntry, _ change: (inout OwnFamilyEntry.Heir) -> Void
    ) {
        guard let i = entry.heirs.firstIndex(where: { $0.id == id }) else { return }
        let before = Self.deathSpan(entry.heirs[i])
        change(&entry.heirs[i])
        afterDeathEdit(id, before: before, after: Self.deathSpan(entry.heirs[i]))
    }

    /// A child link's child or parent.
    mutating func relink(_ id: String, child: String? = nil, parent: String? = nil, in entry: inout OwnFamilyEntry) {
        entry.relink(id, child: child, parent: parent)
        clearCompleteLists()
    }

    /// Removing a child link with both people chosen.
    mutating func removeChildLink(_ id: String, in entry: inout OwnFamilyEntry) {
        if let link = entry.children.first(where: { $0.id == id }), !link.child.isEmpty, !link.parent.isEmpty {
            clearCompleteLists()
        }
        entry.removeChildLink(id)
    }

    /// Removing an heir takes their answers, and every list of descendants when a link names them.
    mutating func removeHeir(_ id: String, in entry: inout OwnFamilyEntry) {
        if entry.children.contains(where: { $0.child == id || $0.parent == id }) { clearCompleteLists() }
        entry.removeHeir(id)
        born[id] = nil
        complete[id] = nil
        homestead[id] = nil
        clearEstateAnswers(id)
    }
}
