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

    /// A marriage between the person under "Married to" (the first holder by default, or any
    /// heir) and the surviving spouse, who is always an heir, as the page's rows are since 9af67cf.
    struct Marriage: Equatable, Sendable, Identifiable {
        let id: String
        var partner = OwnFamilyEntry.holderID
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
    var death = ""
    var heirs: [Heir] = []
    var marriages: [Marriage] = []
    var children: [ChildLink] = []
    /// The answer as last chosen, and the first holder's qualifying widows it was chosen for.
    private var chosenElection = ""
    private var electionFor: [String] = []
    private var made = 0

    /// The widow's election: empty for Unknown, or child_part, dower, none. It is tied to the first
    /// holder's qualifying widows at the moment it was chosen, as the page's is since 40ef0b5. It
    /// reads as Unknown while they are not the first holder's qualifying widows: a different widow,
    /// two widows for a moment, or none while a date is retyped. It comes back when they are again.
    var election: String {
        get { !electionFor.isEmpty && electionFor == widowKey ? chosenElection : "" }
        set {
            chosenElection = newValue
            electionFor = widowKey
        }
    }

    /// The first holder's qualifying widows: their own spouses who are female and survive their
    /// death, by id. Empty while the death date is unfinished or one of those marriages is entered
    /// twice.
    private var widowKey: [String] {
        (status(eras: [])?.spouses ?? []).filter { $0.sex == "F" && $0.status == .survives }.map(\.id).sorted()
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

    /// Removing an heir removes every marriage they are in, on either side, and their child links,
    /// as the web does.
    mutating func removeHeir(_ id: String) {
        heirs.removeAll { $0.id == id }
        marriages.removeAll { $0.spouse == id || $0.partner == id }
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
    /// new spouse and the old sex would count as a different widow. The widow's election reads as
    /// Unknown once a different widow qualifies (see `election`).
    mutating func marry(_ id: String, spouse: String) {
        guard let i = marriages.firstIndex(where: { $0.id == id }) else { return }
        var marriage = marriages[i]
        marriage.spouse = spouse
        marriage.sex = ""
        marriages[i] = marriage
    }

    /// The person under "Married to": the first holder or an heir. The spouse's sex stays, as the
    /// page keeps it.
    mutating func marry(_ id: String, partner: String) {
        guard let i = marriages.firstIndex(where: { $0.id == id }) else { return }
        marriages[i].partner = partner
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

    /// A person's name as the marriage messages give it: an unnamed first holder is "First holder".
    private func personName(_ id: String) -> String {
        id == Self.holderID ? (trim(holder).isEmpty ? "First holder" : trim(holder)) : name(id) ?? ""
    }

    /// The first row whose two people an earlier row already married, in either order, as the
    /// page's `repeatedMarriage` finds it. One person can be in two marriages to different people.
    private static func repeatedMarriage(_ rows: [Marriage]) -> Marriage? {
        var seen: Set<[String]> = []
        return rows.first { row in
            guard !row.partner.isEmpty, !row.spouse.isEmpty else { return false }
            return !seen.insert([row.partner, row.spouse].sorted()).inserted
        }
    }

    /// A marriage entered twice, in the web's words (7ca398b on main): an entry error, shown beside
    /// the marriage rows and on "Work out shares", with nothing sent to the engine. Nil when no two
    /// rows marry the same two people.
    var duplicateMarriage: String? {
        Self.repeatedMarriage(marriages).map {
            "\(personName($0.partner)) and \(personName($0.spouse)) are in more than one marriage row. Enter each marriage once."
        }
    }

    /// The first holder's own marriages: the ones their death counts.
    private var holderMarriages: [Marriage] { marriages.filter { $0.partner == Self.holderID } }

    /// A spouse entered with two different sexes in two marriages, by id, as `sexConflict` finds it.
    private var sexConflict: String? {
        var sexes: [String: String] = [:]
        return marriages.first { row in
            guard !row.spouse.isEmpty, !row.sex.isEmpty else { return false }
            if let known = sexes[row.spouse], known != row.sex { return true }
            sexes[row.spouse] = row.sex
            return false
        }?.spouse
    }

    static let twoPeopleMessage = "A marriage needs two different people."

    /// Who outlived the first holder and whether the election is asked (`OwnFamilyStatus`), from
    /// their own marriages, when the death date is whole and none of those is entered twice.
    /// A duplicate among the heirs' marriages doesn't touch it, as on the page since 2c8c1f7.
    func status(eras: [ElectionEra]) -> OwnFamilyStatus.Result? {
        guard let span = deathSpan, Self.repeatedMarriage(holderMarriages) == nil else { return nil }
        let eraNeedsElection = eras.contains { $0.start <= span.from && ($0.end.map { span.to < $0 } ?? true) }
        return OwnFamilyStatus.of(
            decedent: Self.holderID, death: span, eraNeedsElection: eraNeedsElection, heirs: heirs,
            marriages: holderMarriages, children: children)
    }

    /// Whether the widow's election is asked: only when the engine would read the answer.
    func electionNeeded(eras: [ElectionEra]) -> Bool { status(eras: eras)?.electionNeeded ?? false }

    // MARK: - The calls

    /// Every field the web marks required has a value.
    var complete: Bool {
        ![holder, tract, share, death].contains { $0.isEmpty }
            && heirs.allSatisfy { !$0.name.isEmpty && $0.evidence != nil && !$0.day.isEmpty }
            && marriages.allSatisfy { !$0.partner.isEmpty && !$0.spouse.isEmpty && !$0.sex.isEmpty }
            && children.allSatisfy { !$0.child.isEmpty && !$0.parent.isEmpty }
    }

    /// Whether "Work out shares" can be pressed: every required field has a value, or a marriage is
    /// entered twice, which the page reports on the press even with a field still empty.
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

    /// The web's checks in the web's order, then the calls. A marriage entered twice is reported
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
        if marriages.contains(where: { $0.partner == $0.spouse }) { return .message(Self.twoPeopleMessage) }
        if let sexConflict { return .message("Choose the same sex for \(personName(sexConflict)) in each marriage.") }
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
            entries += marriages.map { .marriage(a: $0.partner, b: $0.spouse) }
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
