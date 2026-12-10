import EveryHeirCore
import Foundation
import UIKit

enum OwnerStatus: String {
    case estateUnsettled = "Estate unsettled"
    case livingOnRecord = "Living on record"
    case livingStatusUnknown = "Living status unknown"

    init(_ row: OwnerRow, aliveOn: CivilDate?, bornTo: CivilDate?, asOf: CivilDate?) {
        if row.died_unsettled {
            self = .estateUnsettled
        } else if Opening.livingOnRecord(aliveOn: aliveOn, bornTo: bornTo, asOf: asOf) {
            self = .livingOnRecord
        } else {
            self = .livingStatusUnknown
        }
    }

    var missing: String? {
        switch self {
        case .estateUnsettled: "Confirm the estate record and heirs."
        case .livingOnRecord: nil
        case .livingStatusUnknown: "Confirm whether the owner is living. If deceased, find the death and estate records."
        }
    }
}

/// The sheet for a lawyer: the owners on a date, each share as a fraction, every line of
/// descent behind it with the rule and the quoted words for each step, the facts still missing,
/// the date, the Relate version and the store's SHA-256. Every number is the engine's: the
/// owners and shares come from `holdings`, each step's share from the engine's plan for that
/// death. The only arithmetic here writes each line out step by step (PathArithmetic, as the
/// page does): the running share before each step and the line's product, which the tests hold
/// to the engine's share.
struct Worksheet: Equatable, Sendable {
    enum Failure: Error, Equatable, CustomStringConvertible {
        case missingRuleTitle(String)
        case missingDeathRange(String)

        var description: String {
            switch self {
            case .missingRuleTitle(let id): "Missing rule title for \(id)."
            case .missingDeathRange(let id): "Missing death range for \(id)."
            }
        }
    }

    struct Step: Equatable, Sendable {
        struct RuleEra: Equatable, Sendable {
            let id: String
            let title: String
        }

        /// Whose estate passed the share on.
        let from: String
        /// The part of that estate this line took, as the engine planned it.
        let share: String
        /// Who took it.
        let to: String
        let death: Edit.DateRange
        let era: RuleEra
        /// The quoted words, as the engine prints them for reading (scan hyphens joined).
        let readingText: String
        /// The words exactly as the scanned source has them.
        let exactText: String
        /// The section, verbatim from the store: the link's label.
        let cite: String
        let source: String
        /// What the engine assumed for this death, in the engine's order.
        var assumptions: [String] = []
        /// The page's line for an entered family's heir who died in no marriage row: the death
        /// settles as if no spouse survived. Shown before the engine's assumptions.
        var noSpouse: String? = nil

        var rule: String { era.title }

        /// "J. J. Reed (died 1898 to 1899) passed 1/2 to Rachel Norman Reed under <rule>."
        var line: String {
            let died = death.from.year == death.to.year ? String(death.to.year) : "\(death.from.year) to \(death.to.year)"
            return "\(from) (died \(died)) passed \(share) to \(to) under \(rule)."
        }

        var deathText: String {
            let date = Worksheet.deathDateText(death)
            return "\(from) died \(date). \(era.title)."
        }
    }

    static func deathDateText(_ range: Edit.DateRange) -> String {
        let fromDate = dateText(range.from)
        return range.from == range.to ? fromDate : "between \(fromDate) and \(dateText(range.to))"
    }

    private static let monthNames: [String] = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US")
        return formatter.monthSymbols
    }()

    /// A date as the worksheet and the law search write it: "April 8, 1968".
    static func dateText(_ date: CivilDate) -> String {
        "\(monthNames[date.month - 1]) \(date.day), \(date.year)"
    }

    /// One line of descent: its steps from the first holder, and the line written out step by step.
    struct Line: Equatable, Sendable {
        let steps: [Step]
        let arithmetic: PathArithmetic
    }

    struct Owner: Equatable, Sendable {
        let id: String
        let name: String
        let share: String
        let words: String
        let lines: [Line]
        let missing: [String]
        /// "1/2 + 1/8 = 5/8" for an owner who holds through more than one line: each line's
        /// product, then the owner's share as `holdings` reads it. Said in words for VoiceOver.
        var sum: String? = nil
        var spokenSum: String? = nil
    }

    /// A share in words for VoiceOver, as the rows say it.
    static func spoken(_ share: Rational) -> String { FractionWords.say(num: share.numText, den: share.denText) }

    let place: String
    let asOf: String
    let made: String
    let version: String
    let storeHash: String
    let owners: [Owner]
    let asOfRefusal: AsOfRefusal?
    /// A family the person entered, not the court's.
    var own = false

    static let disclaimer = "A worksheet to bring to a lawyer. Not legal advice."
    static let legal = "Georgia only. \(disclaimer)"
    /// The land screen's short line beside the shares: the family shown there is a Georgia one.
    static let landLegal = "This land follows Georgia law. Not legal advice."
    /// The law search's line: it searches the Georgia rules only.
    static let searchLegal = "Georgia only. Not legal advice."
    /// The notice over a family a person enters, the web's and Android's word for word
    /// (tests/test_web_copy.py): the shares follow the rules for a death without a will.
    static let willNotice =
        "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who died without one. Ask a lawyer."
    static let limit = "Owners under the facts entered here. A lawyer confirms who must sign."
    /// The web's line for a family a person entered.
    static let deeds = "No sale or gift by an heir is recorded, and deeds are not read."
    var privacyNotice: String? {
        own ? "Private. This lists your family's owners. Share it only with your lawyer." : nil
    }
    /// The web worksheet's heading over what the shares assume, kept word for word because a
    /// lawyer question names it.
    static let assumptionsHeading = "What these shares assume"
    static let questionsHeading = "Questions for your lawyer"

    private static let saleQuestion =
        "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds."
    private static let signQuestion = "Ask your lawyer: who must sign for each owner listed here?"
    private static let assumptionsQuestion =
        "Ask your lawyer: does each line under \"What these shares assume\" hold for this family?"

    /// The web's `lawyerQuestions` (web/src/ui/lawyer-questions.ts), word for word: two or three
    /// plain questions built from what the worksheet shows. Questions only, never advice.
    static func lawyerQuestions(missingFor: [String], assumes: Bool) -> [String] {
        var asked: [String] = []
        if !missingFor.isEmpty {
            let names = missingFor.count > 1
                ? missingFor.dropLast().joined(separator: ", ") + " and " + missingFor.last!
                : missingFor.joined()
            asked.append("Ask your lawyer: what record would settle the facts still missing for \(names)?")
        }
        if assumes { asked.append(assumptionsQuestion) }
        asked += [saleQuestion, signQuestion]
        return Array(asked.prefix(3))
    }

    /// The questions this worksheet ends with: none when no owner is shown, as on the web.
    var questions: [String] {
        guard asOfRefusal == nil, !owners.isEmpty else { return [] }
        var missingFor: [String] = []
        for owner in owners where !owner.missing.isEmpty && !missingFor.contains(owner.name) {
            missingFor.append(owner.name)
        }
        let assumes = owners.contains { owner in
            owner.lines.contains { line in line.steps.contains { $0.noSpouse != nil || !$0.assumptions.isEmpty } }
        }
        return Self.lawyerQuestions(missingFor: missingFor, assumes: assumes)
    }

    static func build(
        snapshot: Snapshot, owners: [OwnerRow], unclearRanges: [String], asOf: CivilDate, made: Date,
        version: String, storeHash: String, own: Bool, courtAssumptions: [String: [String]], refusals: Refusals?,
        noSpouse: [String: String] = [:]
    ) throws -> Worksheet {
        let refusal = AsOfRefusal(ranges: unclearRanges, refusals: refusals)
        let readableOwners = refusal == nil ? owners : []
        let sheetOwners = try readableOwners.map { row in
            let paths = try lines(
                to: row.owner, in: snapshot, asOf: asOf, courtAssumptions: courtAssumptions, noSpouse: noSpouse)
            let person = snapshot.people.first { $0.id == row.owner }
            let status = OwnerStatus(row, aliveOn: person?.alive_on?.civil, bornTo: person?.born_to?.civil, asOf: asOf)
            var missing: [String] = []
            if status == .estateUnsettled,
                let death = snapshot.moments.first(where: { $0.id == row.owner && !$0.settled })
            {
                missing = death.refusalNotes(refusals: refusals, typedIn: own)
            }
            if let prompt = status.missing { missing.append(prompt) }
            var owner = Owner(
                id: row.owner, name: row.name, share: "\(row.num)/\(row.den)",
                words: FractionWords.say(num: row.num, den: row.den),
                lines: paths, missing: missing)
            if paths.count > 1 {
                let total = try Rational(wireNum: row.num, wireDen: row.den)
                let products = paths.map(\.arithmetic.product)
                owner.sum = PathArithmetic.sum(products, total: total)
                owner.spokenSum = PathArithmetic.sum(products, total: total, say: spoken, plus: "plus", equals: "equals")
            }
            return owner
        }
        let day = ISO8601DateFormatter()
        day.formatOptions = [.withFullDate]
        return Worksheet(
            place: snapshot.tractName, asOf: asOf.description, made: day.string(from: made), version: version,
            storeHash: storeHash, owners: sheetOwners, asOfRefusal: refusal, own: own)
    }

    /// Every line of descent from the tract's first holders to `owner` on `asOf`: follow each
    /// settled death's plan from the holder, as the `holdings` statement follows PASSED_TO edges
    /// (a death passes its share on only once its date range has ended by `asOf`).
    /// Shortest line first, as the page orders them (web/src/engine/paths.ts); ties keep the walk's
    /// order.
    static func lines(
        to owner: String, in snapshot: Snapshot, asOf: CivilDate, courtAssumptions: [String: [String]] = [:],
        noSpouse: [String: String] = [:]
    ) throws -> [Line] {
        let plans = Dictionary(snapshot.plans.map { ($0.decedent, $0) }, uniquingKeysWith: { a, _ in a })
        let people = Dictionary(snapshot.people.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        let moments = Dictionary(snapshot.moments.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        var out: [Line] = []

        func walk(_ person: String, _ path: [Step], _ initial: Rational, _ givers: [(from: String, share: Rational)]) throws {
            if path.count <= Settle.chainBound, let plan = plans[person] {
                // The family and death context rows come from the same store as the cited quotes.
                guard let giver = people[person], let death = giver.deathRange else {
                    throw Failure.missingDeathRange(person)
                }
                guard let era = moments[person]?.eras.first(where: { $0.id == plan.eraID }),
                    !era.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                else { throw Failure.missingRuleTitle(plan.eraID) }

                if death.to <= asOf {
                    for share in plan.shares {
                        // A missing cited quote falls back to the era's own words.
                        let cited = snapshot.quote(era: plan.eraID, id: share.quote)
                        let words = era.quotes.first { $0.id == share.quote }
                        let step = Step(
                            from: giver.name, share: share.share.description, to: snapshot.name(share.heir),
                            death: death, era: .init(id: era.id, title: era.title),
                            readingText: cited?.reading_text ?? words?.text ?? "",
                            exactText: cited?.text ?? words?.text ?? "", cite: cited?.cite ?? "",
                            source: cited?.url ?? words?.url ?? "",
                            assumptions: courtAssumptions[person] ?? plan.assumptions, noSpouse: noSpouse[person])
                        try walk(share.heir, path + [step], initial, givers + [(giver.name, share.share)])
                    }
                    return
                }
            }
            if person == owner {
                out.append(Line(steps: path, arithmetic: PathArithmetic(initial: initial, transfers: givers)))
            }
        }
        for holder in snapshot.holders {
            try walk(holder.person, [], Rational(wireNum: holder.num, wireDen: holder.den), [])
        }
        return out.enumerated()
            .sorted { ($0.element.steps.count, $0.offset) < ($1.element.steps.count, $1.offset) }
            .map(\.element)
    }

    /// The sheet as plain text, in reading order: the PDF, the print and the tests read this.
    var text: String {
        var out: [String] = []
        if let privacyNotice { out += [privacyNotice, ""] }
        out += ["EVERY HEIR WORKSHEET", place, "As of \(asOf)", ""]
        if let refusal = asOfRefusal {
            out += refusal.ranges + [refusal.card.code, refusal.card.reason, refusal.card.fix, ""]
        } else {
            out += ownershipTextLines
        }
        if own { out.append(Self.deeds) }
        if !questions.isEmpty { out += ["", Self.questionsHeading.uppercased()] + questions + [""] }
        out += [
            "Made \(made) on Relate \(version).", "Store SHA-256: \(storeHash)", "",
            Self.legal,
        ]
        return out.joined(separator: "\n")
    }

    private var ownershipTextLines: [String] {
        var out = ["OWNERS"]
        for owner in owners {
            out.append("\(owner.name): \(owner.share) (\(owner.words))")
            if let sum = owner.sum { out.append("  \(sum)") }
            for (i, line) in owner.lines.enumerated() {
                out.append("  Line \(i + 1) of \(owner.lines.count)")
                let arithmetic = line.arithmetic.transfers()
                for (n, step) in line.steps.enumerated() {
                    out.append("    \(step.line)")
                    out.append("      \(arithmetic[n])")
                    out.append("      \(step.deathText)")
                    if !step.readingText.isEmpty { out.append("      \"\(step.readingText)\"") }
                    let source = [step.cite, step.source].filter { !$0.isEmpty }.joined(separator: ", ")
                    if !source.isEmpty { out.append("      Source: \(source)") }
                    if step.noSpouse != nil || !step.assumptions.isEmpty {
                        out.append("      \(Self.assumptionsHeading.uppercased())")
                    }
                    if let noSpouse = step.noSpouse { out.append("      \(noSpouse)") }
                    out += step.assumptions.map { "      \($0)" }
                }
                out.append("    \(line.arithmetic.equation())")
            }
            if !owner.missing.isEmpty { out += ["FACTS STILL MISSING"] + owner.missing }
        }
        out += ["", Self.limit]
        return out
    }

    /// The text set for paper: the mono face for figures and labels, the system face for words.
    @MainActor
    var attributed: NSAttributedString {
        let body = UIFont.systemFont(ofSize: 10)
        let head = Typeface.uiFont(Typeface.displayName, size: 18, weight: 700)
        let mono = Typeface.uiFont(Typeface.monoName, size: 9, weight: 500)
        let out = NSMutableAttributedString()
        for (i, line) in text.split(separator: "\n", omittingEmptySubsequences: false).enumerated() {
            let s = String(line)
            let font: UIFont =
                i == (own ? 2 : 0) ? head
                : (s == s.uppercased() && !s.isEmpty && s.first?.isLetter == true) ? mono
                : (s.contains("Source:") || s.hasPrefix("Store SHA-256")) ? mono : body
            out.append(NSAttributedString(string: s + "\n", attributes: [.font: font, .foregroundColor: UIColor.black]))
        }
        return out
    }

    /// The worksheet as a US Letter PDF, paginated by UIKit's print renderer.
    @MainActor
    func pdf() -> Data {
        let page = CGRect(x: 0, y: 0, width: 612, height: 792)
        let renderer = UIPrintPageRenderer()
        renderer.addPrintFormatter(UISimpleTextPrintFormatter(attributedText: attributed), startingAtPageAt: 0)
        renderer.setValue(page, forKey: "paperRect")
        renderer.setValue(page.insetBy(dx: 54, dy: 54), forKey: "printableRect")
        let data = NSMutableData()
        UIGraphicsBeginPDFContextToData(data, page, ["Title": "Every Heir worksheet, as of \(asOf)"])
        renderer.prepare(forDrawingPages: NSRange(location: 0, length: renderer.numberOfPages))
        for i in 0..<renderer.numberOfPages {
            UIGraphicsBeginPDFPage()
            renderer.drawPage(at: i, in: UIGraphicsGetPDFContextBounds())
        }
        UIGraphicsEndPDFContext()
        return data as Data
    }
}
