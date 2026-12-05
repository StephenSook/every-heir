import Foundation
import XCTest

/// One committed family's export, data/export/<id>.json, as the engine wrote it (its format is
/// data/export/schema.json). The test bundle carries the folder as export/. Numbers are digit
/// strings, as the engine writes them.
struct Export: Decodable, Sendable {
    struct Person: Decodable, Sendable {
        let id: String
        let name: String
        let born_from: String?
        let born_to: String?
        let died_from: String?
        let died_to: String?
        let alive_on: String?
        let sex: String?
        let spouse_election: String?
    }
    struct Child: Decodable, Sendable {
        let child: String
        let parent: String
    }
    struct Pair: Decodable, Sendable {
        let a: String
        let b: String
    }
    struct Tract: Decodable, Sendable {
        let id: String
        let name: String
    }
    struct Held: Decodable, Sendable {
        let person: String
        let tract: String
        let num: String
        let den: String
    }
    struct Facts: Decodable, Sendable {
        let people: [Person]
        let child_of: [Child]
        let married: [Pair]
        let died_with: [Pair]
        let tracts: [Tract]
        let held: [Held]
    }
    struct Share: Decodable, Equatable, Sendable {
        let heir: String
        let num: String
        let den: String
        let quote_id: String
    }
    struct Death: Decodable, Equatable, Sendable {
        let person: String
        let settled: Bool
        let era: String?
        let person_checked: Bool
        let codes: [String]
        let shares: [Share]
        /// What the engine assumed to reach a settled death's shares; absent for a refusal.
        let assumptions: [String]?
    }
    /// One owner of one tract at one date.
    struct Row: Decodable, Equatable, Sendable {
        let tract: String
        let owner: String
        let num: String
        let den: String
        let paths: Int
        let died_unsettled: Bool
    }

    let family_id: String
    /// `development`, `held-out`, or `test-vector` for the seeded families.
    let set: String
    let mode: String
    let facts: Facts
    let deaths: [Death]
    /// As-of date (the end of a settled death's date range) to every tract's owners then.
    let expected: [String: [Row]]

    private final class Marker {}

    private static var folder: URL {
        get throws {
            try XCTUnwrap(
                Bundle(for: Marker.self).url(forResource: "export", withExtension: nil),
                "the test bundle has no export folder")
        }
    }

    static func load(_ id: String) throws -> Export {
        let url = try folder.appendingPathComponent("\(id).json")
        return try JSONDecoder().decode(Export.self, from: Data(contentsOf: url))
    }

    /// vectors/random.json: families the engine made from a fixed seed, each a whole export,
    /// with the engine's own outcomes. Test data, not evidence.
    struct Seeded: Decodable, Sendable {
        let seed: Int
        let count: Int
        let vectors: [Export]
    }

    static func seeded() throws -> Seeded {
        let url = try XCTUnwrap(
            Bundle(for: Marker.self).url(forResource: "vectors", withExtension: nil),
            "the test bundle has no vectors folder"
        ).appendingPathComponent("random.json")
        return try JSONDecoder().decode(Seeded.self, from: Data(contentsOf: url))
    }

    /// vectors/remote-heirs.json: made-up families for the nearest-degree and after-born rules,
    /// each a whole export, with the engine's own outcomes. Test data, not evidence.
    struct RemoteHeirs: Decodable, Sendable {
        let count: Int
        let vectors: [Export]
    }

    static func remoteHeirs() throws -> RemoteHeirs {
        let url = try XCTUnwrap(
            Bundle(for: Marker.self).url(forResource: "vectors", withExtension: nil),
            "the test bundle has no vectors folder"
        ).appendingPathComponent("remote-heirs.json")
        return try JSONDecoder().decode(RemoteHeirs.self, from: Data(contentsOf: url))
    }

    /// Every family's export, by family id order. rules-only.json is the rules-only store's
    /// export: it holds the rules and no family.
    static func all() throws -> [Export] {
        let names = try FileManager.default.contentsOfDirectory(atPath: try folder.path)
            .filter { $0.hasSuffix(".json") && $0 != "schema.json" && $0 != "rules-only.json" }
            .sorted()
        return try names.map { try load(String($0.dropLast(".json".count))) }
    }
}
