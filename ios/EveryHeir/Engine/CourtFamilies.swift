import EveryHeirCore
import Foundation
import Relate

/// The nine court families, each read from its committed export, data/export/<id>.json, as the
/// web page's family list does (web/src/ui/court-families.ts). The app bundles each export flat and
/// reads it only when its SHA-256 is the one data/MANIFEST.sha256 gives for that path. A family is
/// shown by entering its facts into a fresh copy of the shipped rules-only store with the shared
/// statements, as `build_graph` enters them, and replaying its deaths in the export's order.
enum CourtFamilies {
    /// The court check's order, which is the web page's.
    static let ids = [
        "bell-v-carter", "brittain-bros-v-davis", "frady-v-irvin", "gigger-v-white", "hughes-v-heard",
        "jones-v-alexander", "payton-v-johnson", "reed-v-norman", "roach-v-roach",
    ]
    /// The family the app opens on, from the shipped court store data/every-heir.rl.
    static let reed = "reed-v-norman"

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
    struct Death: Decodable, Sendable {
        let person: String
        let settled: Bool
        let codes: [String]
        /// What the engine assumed to reach a settled death's shares.
        let assumptions: [String]?
    }
    /// One owner of one tract on one date, as the export records it.
    struct Row: Decodable, Equatable, Sendable {
        let tract: String
        let owner: String
        let num: String
        let den: String
        let paths: Int
        let died_unsettled: Bool
    }

    struct File: Decodable, Sendable {
        let id: String
        let title: String
        let facts: Facts
        let deaths: [Death]
        /// Each settled death's date (the end of its range) to every tract's owners then.
        var expected: [String: [Row]]

        enum CodingKeys: String, CodingKey {
            case id = "family_id"
            case title, facts, deaths, expected
        }

        /// Each settled death's assumptions, by the person who died.
        var assumptions: [String: [String]] {
            Dictionary(deaths.compactMap { d in d.assumptions.map { (d.person, $0) } }) { first, _ in first }
        }
    }

    /// The family's export, or nil when the bundled copy is missing or not the pinned one.
    static func load(_ id: String, in bundle: Bundle = .main) -> File? {
        guard ids.contains(id), let url = bundle.url(forResource: id, withExtension: "json"),
            let manifest = bundle.url(forResource: "MANIFEST", withExtension: "sha256"),
            let bytes = try? Data(contentsOf: url), let text = try? Data(contentsOf: manifest)
        else { return nil }
        return verified(bytes, id: id, manifest: String(decoding: text, as: UTF8.self))
    }

    /// The export in these bytes, only when they are the manifest's for data/export/<id>.json and
    /// the export names that family.
    static func verified(_ bytes: Data, id: String, manifest: String) -> File? {
        guard StoreCheck.verify([UInt8](bytes), manifest: manifest, path: "data/export/\(id).json") == nil,
            let file = try? JSONDecoder().decode(File.self, from: bytes), file.id == id
        else { return nil }
        return file
    }

    /// The family's facts, entered with the bundled statements in `build_graph`'s order: people,
    /// child links, marriages, deaths together, then holdings.
    static func enter(_ facts: Facts, _ tx: Relate.Transaction) throws {
        func text(_ value: String?) -> CypherValue { value.map { .string($0) } ?? .null }
        for p in facts.people {
            try tx.run(
                BundledCypher.statement(
                    named: "add_person",
                    [
                        "id": .string(p.id), "name": .string(p.name), "born_from": text(p.born_from),
                        "born_to": text(p.born_to), "died_from": text(p.died_from), "died_to": text(p.died_to),
                        "alive_on": text(p.alive_on), "sex": text(p.sex),
                        "spouse_election": text(p.spouse_election),
                    ]))
        }
        for link in facts.child_of {
            try tx.run(
                BundledCypher.statement(
                    named: "add_child", ["child": .string(link.child), "parent": .string(link.parent)]))
        }
        for pair in facts.married {
            try tx.run(BundledCypher.statement(named: "add_marriage", ["a": .string(pair.a), "b": .string(pair.b)]))
        }
        for pair in facts.died_with {
            try tx.run(
                BundledCypher.statement(named: "add_simultaneous_death", ["a": .string(pair.a), "b": .string(pair.b)]))
        }
        let names = Dictionary(uniqueKeysWithValues: facts.tracts.map { ($0.id, $0.name) })
        for held in facts.held {
            guard let name = names[held.tract], let num = Int64(held.num), let den = Int64(held.den) else {
                throw CocoaError(.coderInvalidValue)
            }
            try tx.run(
                BundledCypher.statement(
                    named: "add_holding",
                    [
                        "person": .string(held.person), "tract": .string(held.tract), "tract_name": .string(name),
                        "num": .int(num), "den": .int(den),
                    ]))
        }
    }
}
