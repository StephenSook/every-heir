import Foundation

/// The refusal codes with their plain reason and fix, read from the bundled `refusals.json`
/// (the repo's docs/refusals.json, written by scripts/write_refusals.py from the engine's codes).
/// The page and both phones show the same words for the same code.
struct Refusals: Sendable {
    struct Entry: Decodable, Equatable, Sendable {
        let code: String
        let reason: String
        let fix: String
    }

    private struct File: Decodable {
        let refusals: [Entry]
    }

    enum Failure: Error, Equatable {
        case missing
    }

    let entries: [String: Entry]

    static func load(bundle: Bundle = .main) throws -> Refusals {
        guard let url = bundle.url(forResource: "refusals", withExtension: "json") else { throw Failure.missing }
        let file = try JSONDecoder().decode(File.self, from: try Data(contentsOf: url))
        return Refusals(entries: Dictionary(file.refusals.map { ($0.code, $0) }, uniquingKeysWith: { a, _ in a }))
    }

    func entry(_ code: String) -> Entry? { entries[code] }

    static func enteredReason(for code: String) -> String? {
        guard code == "no_heirs_in_scope" else { return nil }
        return "No spouse or descendant of this person is entered here. Add them to work out this death."
    }
}
