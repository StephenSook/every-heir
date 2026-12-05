import EveryHeirCore
import Foundation
import Relate

/// Search the law by its own words: the statute and court quotes in the rule book, found with the
/// store's full-text index quote_text through the shared statement search_quotes, as the web page
/// and src/everyheir/search.py do. Each match carries its quote as the store holds it, its rule's
/// dates and, when the engine would not settle under that rule, the reason, as the web's
/// ruleQuote gives it.
enum LawSearch {
    struct Match: Equatable, Sendable, Identifiable {
        /// The quote's id, as the rule names it.
        let quote: String
        /// The rule era or survivorship rule that quotes it.
        let era: String
        let cite: String
        let text: String
        let readingText: String?
        let source: String
        let from: CivilDate
        let to: CivilDate?
        let unused: String?

        var id: String { "\(era)/\(quote)" }
        var covers: String { LawSearch.covers(from: from, to: to, unused: unused) }
    }

    struct Result: Equatable, Sendable {
        /// The words sent, or nil when the text held none and no query ran.
        let sent: String?
        var found: [Match]
    }

    /// A rule era's or survivorship rule's dates, and the reason it is not used to settle.
    struct Rule: Equatable, Sendable {
        let from: CivilDate
        let to: CivilDate?
        let unused: String?
    }

    enum Failure: Error, Equatable {
        case noRule(String)
        case noQuote(rule: String, quote: String)
        case differs(rule: String, quote: String)
        case unreadable(String)
    }

    /// The rule book starts its first era here: a floor rather than the day that law began, so
    /// that era reads "For deaths before <end>".
    static let floor = CivilDate(year: 1700, month: 1, day: 1)!

    /// The deaths a rule covers, as the engine reads its dates (the start counts, the end does
    /// not), and why it is not used to settle, if it isn't.
    static func covers(from: CivilDate, to: CivilDate?, unused: String?) -> String {
        let dates =
            if from <= floor, let to {
                "For deaths before \(Worksheet.dateText(to))"
            } else {
                "For deaths on or after \(Worksheet.dateText(from))"
                    + (to.map { " and before \(Worksheet.dateText($0))" } ?? "")
            }
        return unused.map { "\(dates). Not used to settle: \($0)" } ?? dates
    }

    /// The one line under the search box.
    static func status(sent: String?, count: Int) -> String {
        guard let sent else { return "Type a word of two or more letters." }
        if count == 0 { return "No match for \(sent)." }
        return "\(count) \(count == 1 ? "match" : "matches") for \(sent)."
    }

    /// One store's rules and quotes, read once with the shared statements store_nodes and
    /// store_relationships, and the store itself for the full-text search.
    struct Library: Sendable {
        private struct Quote: Sendable {
            let cite: String
            let text: String
            let readingText: String?
            let url: String
        }

        let database: Database
        private let rules: [String: Rule]
        /// Each rule's quotes by the id the rule gives them.
        private let quotes: [String: [String: Quote]]

        /// The shipped rules-only store, checked by hash and opened read-only.
        static func shipped() async throws -> Library {
            try await read(try Database(readOnlyPath: try BundledStore.verifiedURL(.rulesOnly).path))
        }

        static func read(_ database: Database) async throws -> Library {
            let (nodes, links) = try await database.read { tx in
                (
                    try tx.run(BundledCypher.statement(named: "store_nodes")).records,
                    try tx.run(BundledCypher.statement(named: "store_relationships")).records
                )
            }
            var rules: [String: Rule] = [:]
            var quoteNodes: [String: Quote] = [:]
            for node in nodes {
                guard case .list(let labelValues)? = node["labels"], case .map(let props)? = node["props"] else {
                    throw Failure.unreadable("a store_nodes row")
                }
                let labels = labelValues.compactMap { if case .string(let s) = $0 { s } else { nil } }
                guard let id = string(props["id"]) else { continue }
                if labels.contains("Rule") || labels.contains("SurvivorshipRule") {
                    guard let from = date(props["start"]) else { throw Failure.unreadable("rule \(id) start") }
                    let verified = bool(props["verified"]) ?? false
                    let personChecked = bool(props["person_checked"]) ?? false
                    let unverified = labels.contains("Rule") ? "unverified_era" : "unverified_survivorship_rule"
                    let unused =
                        string(props["gap_code"])
                        ?? (!verified ? unverified : !personChecked ? "not_person_checked" : nil)
                    rules[id] = Rule(from: from, to: date(props["end_before"]), unused: unused)
                } else if labels.contains("Quote") {
                    guard let text = string(props["text"]), let cite = string(props["cite"]),
                        let url = string(props["url"])
                    else { throw Failure.unreadable("quote \(id)") }
                    quoteNodes[id] = Quote(
                        cite: cite, text: text, readingText: string(props["reading_text"]), url: url)
                }
            }
            var quotes: [String: [String: Quote]] = [:]
            for link in links {
                guard let type = string(link["type"]), type == "QUOTES" || type == "STATED_BY",
                    let rule = string(link["start"]), let end = string(link["end"]),
                    case .map(let props)? = link["props"], let quoteId = string(props["id"])
                else { continue }
                guard let quote = quoteNodes[end] else { throw Failure.noQuote(rule: rule, quote: quoteId) }
                quotes[rule, default: [:]][quoteId] = quote
            }
            return Library(database: database, rules: rules, quotes: quotes)
        }

        func rule(_ id: String) throws -> Rule {
            guard let rule = rules[id] else { throw Failure.noRule(id) }
            return rule
        }

        /// The quotes matching the text, best match first, one row for each rule that quotes
        /// each. A row whose cite or source page differs from the quote the store holds fails the
        /// search, as on the web.
        func search(_ text: String) async throws -> Result {
            guard let sent = LawWords.terms(text) else { return Result(sent: nil, found: []) }
            let rows = try await database.read { tx in
                try tx.run(BundledCypher.statement(named: "search_quotes", ["q": .string(sent)])).records
            }
            let found = try rows.map { row in
                guard let quoteId = Self.string(row["quote"]), let era = Self.string(row["era"]),
                    let cite = Self.string(row["cite"]), let source = Self.string(row["source"])
                else { throw Failure.unreadable("a search_quotes row") }
                let rule = try rule(era)
                guard let quote = quotes[era]?[quoteId] else { throw Failure.noQuote(rule: era, quote: quoteId) }
                guard quote.cite == cite, quote.url == source else { throw Failure.differs(rule: era, quote: quoteId) }
                return Match(
                    quote: quoteId, era: era, cite: cite, text: quote.text, readingText: quote.readingText,
                    source: source, from: rule.from, to: rule.to, unused: rule.unused)
            }
            return Result(sent: sent, found: found)
        }

        private static func string(_ value: CypherValue?) -> String? {
            if case .string(let s)? = value { s } else { nil }
        }

        private static func bool(_ value: CypherValue?) -> Bool? {
            if case .bool(let b)? = value { b } else { nil }
        }

        private static func date(_ value: CypherValue?) -> CivilDate? {
            guard case .date(let d)? = value, let year = Int(exactly: d.year), let month = Int(exactly: d.month),
                let day = Int(exactly: d.day)
            else { return nil }
            return CivilDate(year: year, month: month, day: day)
        }
    }
}
