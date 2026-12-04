import EveryHeirCore
import Foundation

/// "Try the 1899 court death": the court family's export read into the own-family form, as
/// web/src/ui/court-example.ts reads it. The first holding's person is the first holder, with the
/// tract's name, the share and the death range. Their spouses and children are the heirs, each
/// with the export's death date or range, or the date they were known alive. Each marriage
/// carries the export's sex, and each child links to the first holder. The app reads the bundled
/// export only when its SHA-256 matches the one in data/MANIFEST.sha256.
struct CourtExample: Equatable, Sendable {
    struct Spouse: Equatable, Sendable {
        let spouse: String
        let sex: String
    }

    let holder: String
    let tract: String
    let share: String
    let death: String
    let heirs: [OwnFamilyEntry.Heir]
    let marriages: [Spouse]
    /// Each child of the first holder, by id.
    let children: [String]
    let assumptions: [String: [String]]

    /// The path the manifest names the export by. The app bundles it as reed-v-norman.json.
    static let path = "data/export/reed-v-norman.json"

    /// The court family's example, or nil when the bundled copy is missing or not the pinned one.
    static func read(in bundle: Bundle = .main) -> CourtExample? {
        guard let url = bundle.url(forResource: "reed-v-norman", withExtension: "json"),
            let manifest = bundle.url(forResource: "MANIFEST", withExtension: "sha256"),
            let bytes = try? Data(contentsOf: url), let text = try? Data(contentsOf: manifest)
        else { return nil }
        return verified(bytes, manifest: String(decoding: text, as: UTF8.self))
    }

    static func verified(_ bytes: Data, manifest: String) -> CourtExample? {
        guard StoreCheck.verify([UInt8](bytes), manifest: manifest, path: path) == nil else { return nil }
        return CourtExample(json: bytes)
    }

    private struct Facts: Decodable {
        struct Person: Decodable {
            let id: String
            let name: String
            let died_from: String?
            let died_to: String?
            let alive_on: String?
            let sex: String?
        }
        struct Pair: Decodable {
            let a: String
            let b: String
        }
        struct Child: Decodable {
            let child: String
            let parent: String
        }
        struct Tract: Decodable {
            let id: String
            let name: String
        }
        struct Held: Decodable {
            let person: String
            let tract: String
            let num: String
            let den: String
        }
        let people: [Person]
        let married: [Pair]
        let child_of: [Child]
        let tracts: [Tract]
        let held: [Held]
    }

    private struct File: Decodable {
        struct Death: Decodable {
            let person: String
            let assumptions: [String]?
        }

        let facts: Facts
        let deaths: [Death]?
    }

    /// The example in an export's facts, or nil when the export holds no holding to start from.
    init?(json: Data) {
        guard let export = try? JSONDecoder().decode(File.self, from: json),
            let holding = export.facts.held.first
        else { return nil }
        let facts = export.facts
        let people = Dictionary(facts.people.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        guard let holder = people[holding.person], let tract = facts.tracts.first(where: { $0.id == holding.tract })
        else { return nil }
        let spouses = facts.married.compactMap { $0.a == holder.id ? $0.b : $0.b == holder.id ? $0.a : nil }
        let children = facts.child_of.filter { $0.parent == holder.id }.map(\.child)
        var seen = Set<String>()
        var heirs: [OwnFamilyEntry.Heir] = []
        for id in spouses + children where seen.insert(id).inserted {
            guard let person = people[id] else { return nil }
            if let died = person.died_from {
                let diedTo = person.died_to == died ? nil : person.died_to
                heirs.append(OwnFamilyEntry.Heir(id: id, name: person.name, evidence: .died, day: died, diedTo: diedTo))
            } else {
                heirs.append(
                    OwnFamilyEntry.Heir(
                        id: id, name: person.name, evidence: person.alive_on == nil ? nil : .alive,
                        day: person.alive_on ?? ""))
            }
        }
        self.holder = holder.name
        self.tract = tract.name
        share = "\(holding.num)/\(holding.den)"
        if let from = holder.died_from, let to = holder.died_to, from != to {
            death = "\(from) to \(to)"
        } else {
            death = holder.died_from ?? ""
        }
        self.heirs = heirs
        marriages = spouses.map { Spouse(spouse: $0, sex: people[$0]?.sex ?? "") }
        self.children = children
        assumptions = Dictionary(uniqueKeysWithValues: (export.deaths ?? []).compactMap { death in
            death.assumptions.map { (death.person, $0) }
        })
    }
}
