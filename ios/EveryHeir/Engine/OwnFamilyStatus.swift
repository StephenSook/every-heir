import Foundation

/// Who outlived a first holder and whether the form asks the widow's election, as the web's
/// own-family-status.ts decides it. The form asks the election only when the engine reads it.
///
/// Each heir is predeceased when they died before the first day of the death, survives when they
/// died or were known alive after its last day, and is otherwise unclear. The queries also handle
/// birth dates and deaths at the same moment. For survival, the form follows child links only
/// through predeceased people, up to 30 generations. The election is asked in an era that
/// needs it, when exactly one spouse survives and she is female, no spouse or reached descendant
/// is unclear, no descendant is reached by two lines, and a reached descendant survives.
/// Every child line must also fit within the engine's 30-link bound.
enum OwnFamilyStatus {
    enum Status: Equatable, Sendable {
        case predeceased
        case survives
        case unclear
    }

    struct Spouse: Equatable, Sendable {
        let id: String
        let sex: String
        let status: Status
    }

    struct Descendant: Equatable, Sendable {
        let id: String
        let parent: String
        let depth: Int
        let status: Status
    }

    struct Result: Equatable, Sendable {
        let spouses: [Spouse]
        let descendants: [Descendant]
        let electionNeeded: Bool
    }

    private static let maxDescentDepth = 30

    static func of(
        decedent: String, death: (from: String, to: String), eraNeedsElection: Bool,
        heirs: [OwnFamilyEntry.Heir], marriages: [OwnFamilyEntry.Marriage], children: [OwnFamilyEntry.ChildLink]
    ) -> Result {
        func classify(_ heir: OwnFamilyEntry.Heir) -> Status {
            // The page's evidence date is a date input, empty until it holds a whole date: a typed
            // date counts once it is whole.
            let day = heir.day.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil ? heir.day : nil
            let diedOn = heir.evidence == .died ? day : nil
            let aliveOn = heir.evidence == .alive ? day : nil
            // A single death date supplies both ends of the heir's death range.
            if let diedOn, diedOn < death.from { return .predeceased }
            if let diedOn, diedOn > death.to { return .survives }
            if let aliveOn, aliveOn > death.to { return .survives }
            return .unclear
        }

        let statuses = Dictionary(heirs.map { ($0.id, classify($0)) }, uniquingKeysWith: { _, last in last })
        let spouses = marriages.compactMap { m in statuses[m.spouse].map { Spouse(id: m.spouse, sex: m.sex, status: $0) } }
        var childrenByParent: [String: [String]] = [:]
        for link in children { childrenByParent[link.parent, default: []].append(link.child) }

        var descendants: [Descendant] = []
        var path: Set<String> = [decedent]
        func visit(_ parent: String, _ depth: Int) {
            for id in childrenByParent[parent] ?? [] {
                guard let status = statuses[id], !path.contains(id) else { continue }
                descendants.append(Descendant(id: id, parent: parent, depth: depth, status: status))
                if depth < maxDescentDepth && status == .predeceased {
                    path.insert(id)
                    visit(id, depth + 1)
                    path.remove(id)
                }
            }
        }
        visit(decedent, 1)

        // The engine checks the depth of every child line before it looks at survival.
        func exceedsDescentBound(_ parent: String, _ depth: Int) -> Bool {
            if depth > maxDescentDepth { return true }
            for id in childrenByParent[parent] ?? [] {
                guard path.insert(id).inserted else { continue }
                let over = exceedsDescentBound(id, depth + 1)
                path.remove(id)
                if over { return true }
            }
            return false
        }

        let survivors = spouses.filter { $0.status == .survives }
        let unclear = (spouses.map(\.status) + descendants.map(\.status)).contains(.unclear)
        let multipleDescentLines = Set(descendants.map(\.id)).count < descendants.count
        // Every surviving descendant reached through predeceased people makes its line live.
        let liveLine = descendants.contains { $0.status == .survives }
        let electionNeeded =
            eraNeedsElection && survivors.count == 1 && survivors[0].sex == "F" && !unclear && !multipleDescentLines
            && liveLine && !exceedsDescentBound(decedent, 0)
        return Result(spouses: spouses, descendants: descendants, electionNeeded: electionNeeded)
    }
}
