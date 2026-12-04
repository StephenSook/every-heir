import EveryHeirCore
import Foundation

/// The facts a person enters on "Start your own family". The form checks them in the web's order.
/// It sends all facts before any death settles.
struct OwnFamilyEntry: Equatable, Sendable {
    enum Evidence: String, Equatable, Sendable {
        case alive
        case died
    }

    struct Heir: Equatable, Sendable, Identifiable {
        let id: String
        var name = ""
        var evidence: Evidence? {
            didSet { if evidence != .died { diedTo = nil } }
        }
        /// The evidence date or the first day of the recorded death range.
        var day = "" {
            didSet { diedTo = nil }
        }
        /// The last day of a death range when it differs from the first.
        var diedTo: String?

        var dateText: String {
            guard let diedTo, diedTo != day else { return day }
            return "between \(day) and \(diedTo)"
        }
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
    var death = "" { didSet { followQualifyingWidows() } }
    var heirs: [Heir] = [] { didSet { followQualifyingWidows() } }
    var marriages: [Marriage] = [] { didSet { followQualifyingWidows() } }
    var children: [ChildLink] = []
    /// The widow's election: empty for Unknown, or child_part, dower, none.
    var election = ""
    /// The last qualifying widows the form saw; never empty once set.
    private var lastWidowKey: [String] = []
    private var made = 0

    /// The qualifying widows, as the web keys the widow's election (ca7bef9 and 3c02e6c on
    /// lane/web): the chosen spouses who are female and survive the death, by id. Empty while the
    /// death date is unfinished or a spouse is in two marriages.
    private var widowKey: [String] {
        (status(eras: [])?.spouses ?? []).filter { $0.sex == "F" && $0.status == .survives }.map(\.id).sorted()
    }

    /// The widow's election keeps its answer until the set of qualifying widows changes from one
    /// set to a different one, as the web's does: a spouse who never qualified, a moved death date
    /// that keeps the same widow, names and the tract leave it, and a moment with no qualifying
    /// widow (a date being retyped) leaves it too.
    private mutating func followQualifyingWidows() {
        let key = widowKey
        guard !key.isEmpty else { return }
        if !lastWidowKey.isEmpty && lastWidowKey != key { election = "" }
        lastWidowKey = key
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

    /// A changed spouse clears the spouse's sex, as the web does, in one change: a moment with the
    /// new spouse and the old sex would count as a different widow. The widow's election is asked
    /// again once a different widow qualifies (see `followQualifyingWidows`).
    mutating func marry(_ id: String, spouse: String) {
        guard let i = marriages.firstIndex(where: { $0.id == id }) else { return }
        var marriage = marriages[i]
        marriage.spouse = spouse
        marriage.sex = ""
        marriages[i] = marriage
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
        next.election = ""
        if next.lastWidowKey.isEmpty { next.lastWidowKey = lastWidowKey }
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

    static let inheritanceUnconfirmed = "inheritance_unconfirmed"
    static let childNotEligible = "child_not_eligible"

    /// The death date, or two dates joined with "to", as the first and last possible day.
    var deathSpan: (from: String, to: String)? {
        let text = trim(death)
        let pattern = #"^(\d{4}-\d{2}-\d{2})(?:\s+to\s+(\d{4}-\d{2}-\d{2}))?$"#
        guard let match = text.range(of: pattern, options: .regularExpression), match == text.startIndex..<text.endIndex
        else { return nil }
        let parts = text.components(separatedBy: .whitespaces).filter { !$0.isEmpty }
        return (parts[0], parts.count == 3 ? parts[2] : parts[0])
    }

    /// The same spouse in two marriage rows, in the web's words (cbe14c6 on lane/web): an entry
    /// error, shown beside the marriage rows and on "Work out shares", with no election asked and
    /// nothing sent to the engine. Nil when each spouse is in one marriage.
    var duplicateMarriage: String? {
        var seen: Set<String> = []
        guard let repeated = marriages.first(where: { !$0.spouse.isEmpty && !seen.insert($0.spouse).inserted }),
            let spouse = heirs.first(where: { $0.id == repeated.spouse })
        else { return nil }
        return Self.duplicateMarriageMessage(trim(spouse.name))
    }

    static func duplicateMarriageMessage(_ name: String) -> String {
        "\(name) is in more than one marriage. Enter each marriage once."
    }

    /// Who outlived the first holder and whether the election is asked (`OwnFamilyStatus`), when
    /// the death date is whole and no spouse is in two marriages.
    func status(eras: [ElectionEra]) -> OwnFamilyStatus.Result? {
        guard let span = deathSpan, duplicateMarriage == nil else { return nil }
        let eraNeedsElection = eras.contains { $0.start <= span.from && ($0.end.map { span.to < $0 } ?? true) }
        return OwnFamilyStatus.of(
            decedent: Self.holderID, death: span, eraNeedsElection: eraNeedsElection, heirs: heirs,
            marriages: marriages, children: children)
    }

    /// Whether the widow's election is asked: only when the engine would read the answer.
    func electionNeeded(eras: [ElectionEra]) -> Bool { status(eras: eras)?.electionNeeded ?? false }

    // MARK: - The calls

    /// Every field the web marks required has a value.
    var complete: Bool {
        ![holder, tract, share, death].contains { $0.isEmpty }
            && heirs.allSatisfy { !$0.name.isEmpty && $0.evidence != nil && !$0.day.isEmpty }
            && marriages.allSatisfy { !$0.spouse.isEmpty && !$0.sex.isEmpty }
            && children.allSatisfy { !$0.child.isEmpty && !$0.parent.isEmpty }
    }

    /// Whether "Work out shares" can be pressed: every required field has a value, or a spouse is
    /// in two marriages, which the page reports on the press even with a field still empty.
    var submittable: Bool { complete || duplicateMarriage != nil }

    struct Calls: Equatable, Sendable {
        let entries: [StoreEntry.Call]
        /// The child links as entered, for the worksheet's link sentences.
        let links: [Settle.ChildLink]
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

    /// The web's checks in the web's order, then the calls. A spouse in two marriages is reported
    /// first, before an empty field, as the page reports it. A date in the right shape that is not
    /// a real day is refused as bad_value at its own call, as the engine refuses it there: the
    /// first holder's dates at the first call, an heir's at that heir's call (`Calls.stop`), so a
    /// refusal at an earlier call comes first.
    func check(electionEras: [ElectionEra]) -> Checked {
        if let duplicateMarriage { return .message(duplicateMarriage) }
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
        if children.contains(where: { $0.eligible == false }) { return .refused(Self.childNotEligible) }
        if children.contains(where: { $0.eligible == nil }) { return .refused(Self.inheritanceUnconfirmed) }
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
            guard let day = Self.day(heir.day), let end = Self.day(heir.diedTo ?? heir.day) else {
                stop = "bad_value"
                break
            }
            let sex = marriages.first { $0.spouse == heir.id }?.sex
            entries.append(
                .person(
                    heir.evidence == .alive
                        ? Edit.Person(id: heir.id, name: trim(heir.name), aliveOn: day, sex: sex)
                        : Edit.Person(
                            id: heir.id, name: trim(heir.name), died: Edit.DateRange(from: day, to: end), sex: sex)))
        }
        if stop == nil {
            entries += marriages.map { .marriage(a: Self.holderID, b: $0.spouse) }
            entries += children.map { .child(child: $0.child, parent: $0.parent) }
        }
        return .ready(
            Calls(
                entries: entries, links: children.map { Settle.ChildLink(child: $0.child, parent: $0.parent) }, stop: stop))
    }

    /// A real day, as the engine's `date` takes one: year 0000 is refused.
    static func day(_ text: String) -> CivilDate? {
        guard !text.hasPrefix("0000-"), let day = CivilDate(iso: text), day.description == text else { return nil }
        return day
    }

    private func trim(_ s: String) -> String { s.trimmingCharacters(in: .whitespacesAndNewlines) }
}
