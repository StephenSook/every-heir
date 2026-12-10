import Foundation

/// The state worksheet's rule eras, as `web/scripts/generate-state-checks.py` writes them to
/// `web/src/engine/state-checks.json`, the file the web page's worker reads. The app bundles that
/// file byte for byte and decodes it here; nothing in this file restates a statute.
public struct StateRules: Decodable, Equatable, Sendable {
    /// The rule eras of each state outside Georgia, by its two-letter code.
    public let states: [String: [StateEra]]

    public init(json: Data) throws {
        self = try JSONDecoder().decode(StateRules.self, from: json)
    }

    /// The eras for one state, or none for a state the file does not have.
    public func eras(_ state: String) -> [StateEra] { states[state] ?? [] }

    /// The states whose rules the release gate lets the worksheet offer: an era that is verified,
    /// has a recorded check and is not a gap (state-rules.ts `releasedEra`).
    public var released: [String] {
        states.keys.filter { state in eras(state).contains(where: \.released) }.sorted()
    }
}

/// One dated rule era of one state.
public struct StateEra: Decodable, Equatable, Sendable {
    public let id: String
    public let title: String
    public let start: String
    public let endBefore: String?
    public let verified: Bool
    public let problems: [String]
    public let personChecked: Bool
    public let personProblems: [String]
    public let gapCode: String?
    public let gapReason: String
    public let spouseMode: String
    public let descendants: String
    public let quotes: [StateQuote]

    enum CodingKeys: String, CodingKey {
        case id, title, start, verified, problems, descendants, quotes
        case endBefore = "end_before"
        case personChecked = "person_checked"
        case personProblems = "person_problems"
        case gapCode = "gap_code"
        case gapReason = "gap_reason"
        case spouseMode = "spouse_mode"
    }

    /// state-rules.ts `releasedEra`.
    public var released: Bool { verified && personChecked && gapCode == nil }
}

/// One verbatim statute line of an era, with its source.
public struct StateQuote: Decodable, Equatable, Sendable {
    public let id: String
    /// `<era id>/<quote id>`.
    public let key: String
    public let file: String
    public let cite: String
    public let text: String
    public let readingText: String
    public let url: String
    public let sha256: String

    enum CodingKeys: String, CodingKey {
        case id, key, file, cite, text, url, sha256
        case readingText = "reading_text"
    }
}
