import EveryHeirCore
import Foundation

/// A family a person enters on "Start your own family", as the web's OwnFamilyForm takes it: the
/// same fields, the same checks with the same words, and the same calls in the same order (the
/// first holder, their holding, each heir, each marriage, each child link, then the first
/// holder's death settled and the owners read on its last day).
struct OwnFamilyEntry: Equatable, Sendable {
    enum Evidence: String, Equatable, Sendable {
        case alive
        case died
    }

    struct Heir: Equatable, Sendable, Identifiable {
        let id: String
        var name = ""
        var evidence: Evidence?
        /// The evidence date, YYYY-MM-DD.
        var day = ""
    }

    struct Marriage: Equatable, Sendable, Identifiable {
        let id: String
        var spouse = ""
        /// "F", "M", or empty until chosen.
        var sex = ""
    }

    struct ChildLink: Equatable, Sendable, Identifiable {
        let id: String
        var child = ""
        var parent = ""
        /// The answer to the inheritance question: nil until chosen.
        var eligible: Bool?
    }

    /// A rule era that needs the widow's election, as election_eras reads it.
    struct ElectionEra: Equatable, Sendable {
        let start: String
        let end: String?
    }

    /// The person and tract ids the web uses.
    static let holderID = "first-holder"
    static let tractID = "tract"

    var holder = ""
    var tract = ""
    var share = ""
    var death = "" { didSet { askElectionIfSpousesChanged() } }
    var heirs: [Heir] = [] { didSet { askElectionIfSpousesChanged() } }
    var marriages: [Marriage] = [] { didSet { askElectionIfSpousesChanged() } }
    var children: [ChildLink] = []
    /// The widow's election: empty for Unknown, or child_part, dower, none.
    var election = "" { didSet { electionAnsweredFor = spouseKey } }
    /// The spouses the election was answered for.
    private var electionAnsweredFor: [SpouseKey] = []
    private var made = 0

    /// One chosen spouse as the web keys its election select (da52dee on lane/web): the spouse,
    /// the spouse's sex, and whether the spouse survives the death, the same test that decides
    /// whether the election is asked.
    struct SpouseKey: Equatable, Sendable {
        let spouse: String
        let sex: String
        let surviving: Bool
    }

    /// Each marriage with a spouse chosen, in order.
    var spouseKey: [SpouseKey] {
        let span = deathSpan
        return marriages.filter { !$0.spouse.isEmpty }.map { m in
            SpouseKey(
                spouse: m.spouse, sex: m.sex,
                surviving: span.map { span in heirs.contains { $0.id == m.spouse && survives($0, span.to) } } ?? false)
        }
    }

    /// A change to any chosen spouse, their sex or their survival asks the widow's election again,
    /// as the web's select resets when its key changes. Changing back does not bring the old
    /// answer back. Names and the tract do not touch it.
    private mutating func askElectionIfSpousesChanged() {
        if spouseKey != electionAnsweredFor { election = "" }
    }

    static let namesMessage = "Enter a name or role for each person and a name for the tract."
    static let deathMessage = "Enter the death date as YYYY-MM-DD, or join two dates with \"to\"."
    static let shareMessage = "Enter the share as a fraction, such as 1/1."
    /// The phone's evidence date is typed, where the web's is a date input that only takes a
    /// date, so this line is the phone's own.
    static let dayMessage = "Enter each evidence date as YYYY-MM-DD."
    static let failedMessage = "The family could not be worked out. Your entered facts are still here."

    // MARK: - Rows

    mutating func addHeir() {
        made += 1
        heirs.append(Heir(id: "heir-\(made)"))
    }

    mutating func addMarriage() {
        made += 1
        marriages.append(Marriage(id: "marriage-\(made)"))
    }

    mutating func addChildLink() {
        made += 1
        children.append(ChildLink(id: "link-\(made)"))
    }

    /// Removing an heir removes their marriages and child links, as the web does.
    mutating func removeHeir(_ id: String) {
        heirs.removeAll { $0.id == id }
        marriages.removeAll { $0.spouse == id }
        children.removeAll { $0.child == id || $0.parent == id }
    }

    /// A changed name clears the inheritance answer on every link that names the person.
    mutating func rename(_ id: String, to name: String) {
        if id == Self.holderID {
            holder = name
        } else if let i = heirs.firstIndex(where: { $0.id == id }) {
            heirs[i].name = name
        }
        for i in children.indices where children[i].child == id || children[i].parent == id {
            children[i].eligible = nil
        }
    }

    /// A changed child or parent clears that link's answer.
    mutating func relink(_ id: String, child: String? = nil, parent: String? = nil) {
        guard let i = children.firstIndex(where: { $0.id == id }) else { return }
        if let child { children[i].child = child }
        if let parent { children[i].parent = parent }
        children[i].eligible = nil
    }

    mutating func answer(_ id: String, eligible: Bool?) {
        guard let i = children.firstIndex(where: { $0.id == id }) else { return }
        children[i].eligible = eligible
    }

    /// A changed spouse clears the spouse's sex, as the web does. The widow's election, which was
    /// the earlier spouse's to make, clears with it (see `askElectionIfSpousesChanged`).
    mutating func marry(_ id: String, spouse: String) {
        guard let i = marriages.firstIndex(where: { $0.id == id }) else { return }
        marriages[i].spouse = spouse
        marriages[i].sex = ""
    }

    mutating func removeMarriage(_ id: String) { marriages.removeAll { $0.id == id } }

    mutating func removeChildLink(_ id: String) { children.removeAll { $0.id == id } }

    /// The form filled from the court family's example, replacing what was entered, as the web's
    /// "Try the 1899 court death" does. Each child is linked to the first holder and answered yes,
    /// because the 1899 court record treats each child in the example as the holder's heir. The
    /// widow's election is left for the person to answer. Row ids continue from this form's own.
    mutating func fill(from example: CourtExample) {
        var made = made
        let marriages = example.marriages.map { m -> Marriage in
            made += 1
            return Marriage(id: "marriage-\(made)", spouse: m.spouse, sex: m.sex)
        }
        let children = example.children.map { child -> ChildLink in
            made += 1
            return ChildLink(id: "link-\(made)", child: child, parent: Self.holderID, eligible: true)
        }
        var next = OwnFamilyEntry()
        next.made = made
        next.holder = example.holder
        next.tract = example.tract
        next.share = example.share
        next.death = example.death
        next.heirs = example.heirs
        next.marriages = marriages
        next.children = children
        // Unknown, answered for these spouses: a later change to them asks it again.
        next.election = ""
        self = next
    }

    // MARK: - What the form shows

    struct Option: Equatable, Sendable {
        let id: String
        let label: String
    }

    /// The people a picker offers, by name, with "(n)" after a name two people share.
    func options(includeHolder: Bool) -> [Option] {
        let people = [(Self.holderID, holder)] + heirs.map { ($0.id, $0.name) }
        let named = people.dropFirst(includeHolder ? 0 : 1).filter { !trim($0.1).isEmpty }
        return named.enumerated().map { i, person in
            let name = trim(person.1)
            let shared = named.filter { trim($0.1) == name }.count > 1
            return Option(id: person.0, label: shared ? "\(name) (\(i + 1))" : name)
        }
    }

    func name(_ id: String) -> String? {
        id == Self.holderID ? trim(holder) : heirs.first { $0.id == id }.map { trim($0.name) }
    }

    /// The inheritance question for a link, the engine's own words.
    func question(_ link: ChildLink) -> String {
        Self.eligibilityQuestion(child: name(link.child) ?? "this child", parent: name(link.parent) ?? "this parent")
    }

    static func eligibilityQuestion(child: String, parent: String) -> String {
        "Is \(child) a birth child able to inherit from \(parent): not adopted out, not born outside the marriage"
            + " without proof, not the parent's killer?"
    }

    static let ineligible = "inheritance_unconfirmed"

    /// The death date, or two dates joined with "to", as the first and last possible day.
    var deathSpan: (from: String, to: String)? {
        let text = trim(death)
        let pattern = #"^(\d{4}-\d{2}-\d{2})(?:\s+to\s+(\d{4}-\d{2}-\d{2}))?$"#
        guard let match = text.range(of: pattern, options: .regularExpression), match == text.startIndex..<text.endIndex
        else { return nil }
        let parts = text.components(separatedBy: .whitespaces).filter { !$0.isEmpty }
        return (parts[0], parts.count == 3 ? parts[2] : parts[0])
    }

    /// Whether the widow's election matters, as the web decides it: a rule era needing it spans
    /// the death, a wife married to the first holder survives them, and a child line survives.
    func electionNeeded(eras: [ElectionEra]) -> Bool {
        guard let span = deathSpan,
            eras.contains(where: { $0.start <= span.from && ($0.end.map { span.to < $0 } ?? true) })
        else { return false }
        return spouseKey.contains { $0.sex == "F" && $0.surviving } && childLineSurvives(span.to)
    }

    private func survives(_ heir: Heir, _ day: String) -> Bool { heir.day > day }

    private func childLineSurvives(_ day: String) -> Bool {
        var seen: Set<String> = [Self.holderID]
        func find(_ parent: String) -> Bool {
            children.contains { link in
                guard link.parent == parent, !seen.contains(link.child) else { return false }
                seen.insert(link.child)
                guard let child = heirs.first(where: { $0.id == link.child }) else { return false }
                return survives(child, day) || (child.evidence == .died && child.day < day && find(child.id))
            }
        }
        return find(Self.holderID)
    }

    // MARK: - The calls

    /// Every field the web marks required has a value.
    var complete: Bool {
        ![holder, tract, share, death].contains { $0.isEmpty }
            && heirs.allSatisfy { !$0.name.isEmpty && $0.evidence != nil && !$0.day.isEmpty }
            && marriages.allSatisfy { !$0.spouse.isEmpty && !$0.sex.isEmpty }
            && children.allSatisfy { !$0.child.isEmpty && !$0.parent.isEmpty }
    }

    struct Calls: Equatable, Sendable {
        let entries: [StoreEntry.Call]
        /// The child links as entered, for the worksheet's link sentences.
        let links: [Settle.ChildLink]
        /// The first holder's death, settled after the entries.
        let decedent: String
        /// The day the owners are read: the last possible day of the death.
        let asOf: String
        /// A refusal at the call after the entries: an heir's date in the right shape that is not
        /// a real day, refused as bad_value at that heir's call, after the calls before it.
        var stop: String? = nil
    }

    enum Checked: Equatable, Sendable {
        /// A field the web marks required is empty: the form cannot be sent.
        case incomplete
        /// A field is wrong, in the web's words.
        case message(String)
        /// A refusal before any call, by code.
        case refused(String)
        case ready(Calls)
    }

    /// The web's checks in the web's order, then the calls. A date in the right shape that is not
    /// a real day is refused as bad_value at its own call, as the engine refuses it there: the
    /// first holder's dates at the first call, an heir's at that heir's call (`Calls.stop`), so a
    /// refusal at an earlier call comes first.
    func check(electionEras: [ElectionEra]) -> Checked {
        guard complete else { return .incomplete }
        if trim(holder).isEmpty || trim(tract).isEmpty || heirs.contains(where: { trim($0.name).isEmpty }) {
            return .message(Self.namesMessage)
        }
        guard let span = deathSpan else { return .message(Self.deathMessage) }
        let sharePattern = #"^(\d+)\s*/\s*(\d+)$"#
        let shareText = trim(share)
        guard shareText.range(of: sharePattern, options: .regularExpression) != nil else {
            return .message(Self.shareMessage)
        }
        let parts = shareText.split(separator: "/").map { trim(String($0)) }
        guard heirs.allSatisfy({ $0.day.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil }) else {
            return .message(Self.dayMessage)
        }
        if children.contains(where: { $0.eligible != true }) { return .refused(Self.ineligible) }
        guard let from = Self.day(span.from), let to = Self.day(span.to) else { return .refused("bad_value") }

        let needed = electionNeeded(eras: electionEras)
        var entries: [StoreEntry.Call] = [
            .person(
                Edit.Person(
                    id: Self.holderID, name: trim(holder), died: Edit.DateRange(from: from, to: to),
                    spouseElection: needed && !election.isEmpty ? election : nil)),
            .holding(
                Edit.Holding(
                    person: Self.holderID, tract: Self.tractID, tractName: trim(tract), num: parts[0], den: parts[1])),
        ]
        var stop: String?
        for heir in heirs {
            guard let day = Self.day(heir.day) else {
                stop = "bad_value"
                break
            }
            let sex = marriages.first { $0.spouse == heir.id }?.sex
            entries.append(
                .person(
                    heir.evidence == .alive
                        ? Edit.Person(id: heir.id, name: trim(heir.name), aliveOn: day, sex: sex)
                        : Edit.Person(
                            id: heir.id, name: trim(heir.name), died: Edit.DateRange(from: day, to: day), sex: sex)))
        }
        if stop == nil {
            entries += marriages.map { .marriage(a: Self.holderID, b: $0.spouse) }
            entries += children.map { .child(child: $0.child, parent: $0.parent) }
        }
        return .ready(
            Calls(
                entries: entries, links: children.map { Settle.ChildLink(child: $0.child, parent: $0.parent) },
                decedent: Self.holderID, asOf: span.to, stop: stop))
    }

    /// A real day, as the engine's `date` takes one: year 0000 is refused.
    static func day(_ text: String) -> CivilDate? {
        guard !text.hasPrefix("0000-"), let day = CivilDate(iso: text), day.description == text else { return nil }
        return day
    }

    private func trim(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }
}
