import Foundation
import Relate

/// The engine's shared statements, read from the app bundle's `cypher/` folder.
/// The build copies the repo's `cypher/*.cypher` files there byte for byte, and
/// a test compares the two. The app writes no Cypher of its own.
enum BundledCypher {
    enum Failure: Error, Equatable {
        /// The bundle has no `cypher/<name>.cypher`.
        case missing(String)
        /// The file exists but is not UTF-8 text.
        case unreadable(String)
    }

    static func text(named name: String, in bundle: Bundle = .main) throws -> String {
        guard let url = bundle.url(forResource: name, withExtension: "cypher", subdirectory: "cypher") else {
            throw Failure.missing(name)
        }
        guard let data = try? Data(contentsOf: url), let text = String(data: data, encoding: .utf8) else {
            throw Failure.unreadable(name)
        }
        return text
    }

    static func statement(
        named name: String, _ parameters: [String: CypherValue] = [:], in bundle: Bundle = .main
    ) throws -> Statement {
        Statement(try text(named: name, in: bundle), parameters)
    }
}
