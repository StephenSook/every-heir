import EveryHeirCore
import Foundation
import UIKit

/// The sheet for a lawyer: the owners on a date, each share as a fraction, every line of
/// descent behind it with the rule and the quoted words for each step, the facts still missing,
/// the date, the Relate version and the store's SHA-256. Every number is the engine's: the
/// owners and shares come from `holdings`, each step's share from the engine's plan for that
/// death. Nothing here does arithmetic on a share.
struct Worksheet: Equatable, Sendable {
    struct Step: Equatable, Sendable {
        /// Whose estate passed the share on.
        let from: String
        let died: String
        /// The part of that estate this line took, as the engine planned it.
        let share: String
        /// Who took it.
        let to: String
        let rule: String
        /// The quoted words, as the engine prints them for reading (scan hyphens joined).
        let readingText: String
        /// The words exactly as the scanned source has them.
        let exactText: String
        /// The section, verbatim from the store: the link's label.
        let cite: String
        let source: String

        /// "J. J. Reed (died 1898 to 1899) passed 1/2 to Rachel Norman Reed under <rule>."
        var line: String { "\(from) (died \(died)) passed \(share) to \(to) under \(rule)." }
    }

    struct Owner: Equatable, Sendable {
        let id: String
        let name: String
        let share: String
        let words: String
        /// "Died. Heirs not entered." for an owner whose own death is not settled.
        let status: String?
        let lines: [[Step]]
    }

    let place: String
    let asOf: String
    let made: String
    let version: String
    let storeHash: String
    let owners: [Owner]
    let missing: [String]

    static let legal = "A worksheet to bring to a lawyer. Not legal advice."
    static let limit = "Owners under the facts entered here. A lawyer confirms who must sign."
    static let nothingMissing = "None under the facts entered here."

    static func build(
        snapshot: Snapshot, owners: [OwnerRow], unclear: [UnclearRow], asOf: CivilDate, made: Date,
        version: String, storeHash: String
    ) -> Worksheet {
        let sheetOwners = owners.map { row in
            Owner(
                id: row.owner, name: row.name, share: "\(row.num)/\(row.den)",
                words: FractionWords.say(num: row.num, den: row.den),
                status: row.died_unsettled ? "Died. Heirs not entered." : nil,
                lines: lines(to: row.owner, in: snapshot, asOf: asOf))
        }
        var missing = owners.filter(\.died_unsettled).map { "\($0.name) died. Their heirs are not entered." }
        missing += unclear.map { "\($0.name): the date of death is a range that includes \(asOf). A closer date settles it." }
        let day = ISO8601DateFormatter()
        day.formatOptions = [.withFullDate]
        return Worksheet(
            place: snapshot.tractName, asOf: asOf.description, made: day.string(from: made), version: version,
            storeHash: storeHash, owners: sheetOwners, missing: missing)
    }

    /// Every line of descent from the tract's first holders to `owner` on `asOf`: follow each
    /// settled death's plan from the holder, as the `holdings` statement follows PASSED_TO edges
    /// (a death passes its share on only once its date range has ended by `asOf`).
    static func lines(to owner: String, in snapshot: Snapshot, asOf: CivilDate) -> [[Step]] {
        let plans = Dictionary(snapshot.plans.map { ($0.decedent, $0) }, uniquingKeysWith: { a, _ in a })
        let moments = Dictionary(snapshot.moments.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        var out: [[Step]] = []

        func walk(_ person: String, _ path: [Step]) {
            guard path.count <= Settle.chainBound, let plan = plans[person], let moment = moments[person],
                moment.asOf <= asOf
            else {
                if person == owner { out.append(path) }
                return
            }
            let era = moment.eras.first { $0.id == plan.eraID }
            for share in plan.shares {
                // The display fields come from quotes_cited. A store without them (none ships)
                // falls back to the era's own words with no cite; a test holds every cite present.
                let cited = snapshot.quote(era: plan.eraID, id: share.quote)
                let words = era?.quotes.first { $0.id == share.quote }
                let step = Step(
                    from: moment.name, died: moment.died, share: share.share.description,
                    to: snapshot.name(share.heir), rule: era?.title ?? plan.eraID,
                    readingText: cited?.reading_text ?? words?.text ?? "",
                    exactText: cited?.text ?? words?.text ?? "", cite: cited?.cite ?? "",
                    source: cited?.url ?? words?.url ?? "")
                walk(share.heir, path + [step])
            }
        }
        for holder in snapshot.holders { walk(holder.person, []) }
        return out
    }

    /// The sheet as plain text, in reading order: the PDF, the print and the tests read this.
    var text: String {
        var out = ["EVERY HEIR WORKSHEET", place, "As of \(asOf)", "", "OWNERS"]
        for owner in owners {
            out.append("\(owner.name): \(owner.share) (\(owner.words))")
            if let status = owner.status { out.append("  \(status)") }
            for (i, line) in owner.lines.enumerated() {
                out.append("  Line \(i + 1) of \(owner.lines.count)")
                for step in line {
                    out.append("    \(step.line)")
                    if !step.readingText.isEmpty { out.append("      \"\(step.readingText)\"") }
                    let source = [step.cite, step.source].filter { !$0.isEmpty }.joined(separator: ", ")
                    if !source.isEmpty { out.append("      Source: \(source)") }
                }
            }
        }
        out += ["", "FACTS STILL MISSING"]
        out += missing.isEmpty ? [Self.nothingMissing] : missing
        out += [
            "", Self.limit, "Made \(made) on Relate \(version).", "Store SHA-256: \(storeHash)", "",
            Self.legal,
        ]
        return out.joined(separator: "\n")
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
                i == 0 ? head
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
