/// The nearest-degree rule, ported from `plan_by_degree` in `src/everyheir/engine.py`: who takes
/// an estate that no spouse and no line of descent takes, by O.C.G.A. 53-2-1(c)(4) to (c)(8),
/// with the half-blood counted as the whole-blood ((b)(2)). The same classes in the same order,
/// the same shares, the same reasons and sentences.

/// One `remote_kin.cypher` row: a relative reached by one path up from the decedent to a common
/// ancestor and one path down from that ancestor to the relative.
public struct RemoteKin: Equatable, Sendable {
    public let id: String
    public let name: String
    /// `survives`, `predeceased`, `simultaneous`, `unclear`, `born_after` or `birth_unclear`.
    public let status: String
    /// The ids from the decedent up to the common ancestor.
    public let up: [String]
    /// The ids from the common ancestor down to the relative (only the ancestor when the
    /// relative is the ancestor).
    public let down: [String]
    public let birthUnrecorded: Bool

    public init(
        id: String, name: String, status: String, up: [String], down: [String],
        birthUnrecorded: Bool = false
    ) {
        self.id = id
        self.name = name
        self.status = status
        self.up = up
        self.down = down
        self.birthUnrecorded = birthUnrecorded
    }

    public var rise: Int { up.count - 1 }
    public var fall: Int { down.count - 1 }

    func with(status: String) -> RemoteKin {
        RemoteKin(id: id, name: name, status: status, up: up, down: down, birthUnrecorded: birthUnrecorded)
    }
}

/// An heir who takes through a half-blood sibling, uncle or aunt: that head, and the person they
/// share one parent with (the decedent, or the decedent's parent).
public struct HalfBlood: Equatable, Sendable {
    public let heir: String
    public let head: String
    public let other: String
}

/// Who takes under the nearest-degree rule, and what the shares rest on.
public struct DegreePlan: Equatable, Sendable {
    public let shares: [PlannedShare]
    /// The row each heir is reached by: its CHILD_OF links up to the common ancestor and down.
    public let paths: [String: RemoteKin]
    /// In share order, as the engine's dict keeps them.
    public let halfBlood: [HalfBlood]

    /// The engine compares two plans as dataclasses: its half-blood dict ignores order.
    public static func == (a: DegreePlan, b: DegreePlan) -> Bool {
        func keyed(_ list: [HalfBlood]) -> [String: HalfBlood] {
            Dictionary(list.map { ($0.heir, $0) }, uniquingKeysWith: { _, last in last })
        }
        return a.shares == b.shares && a.paths == b.paths && keyed(a.halfBlood) == keyed(b.halfBlood)
    }
}

public enum DegreeOutcome: Equatable, Sendable {
    case plan(DegreePlan)
    case refused([Reason])
}

extension Settle {
    public static let nearestDegree = "nearest-degree"
    public static let parentsQuote = "parents-second-degree"
    public static let siblingsQuote = "siblings-third-degree"
    public static let niecesAndNephewsQuote = "nieces-and-nephews"
    public static let grandparentsQuote = "grandparents-fourth-degree"
    public static let unclesAndAuntsQuote = "uncles-and-aunts-fifth-degree"
    public static let firstCousinsQuote = "first-cousins"
    public static let remoteDegreesQuote = "remote-degrees"
    public static let halfBloodQuote = "half-blood"
    public static let afterBornQuote = "after-born-children"

    /// The engine's `by_degree`: does this era settle a death with no spouse and no line of
    /// descent by degree?
    public static func byDegree(_ era: Era) -> Bool {
        era.quoteIDs.contains(nearestDegree)
    }

    /// The engine's `_blocked`: why these relatives can't be counted.
    static func blocked(_ ids: [String], _ status: [String: String], _ names: [String: String], _ who: String)
        -> [Reason]
    {
        var found: [Reason] = []
        for kin in ids {
            switch status[kin] {
            case "unclear": found.append(unclear(names[kin]!, who))
            case "birth_unclear":
                found.append(Reason("birth_unclear", "\(names[kin]!)'s birth date range overlaps \(who)'s death"))
            case "born_after":
                found.append(Reason("born_after", "\(names[kin]!) was born after \(who) died"))
            default: break
            }
        }
        return found
    }

    /// The engine's `plan_by_degree`: parents, then siblings (the descendants of a dead sibling
    /// per stirpes, or, when no sibling survives, the nieces and nephews in equal shares), then
    /// grandparents, then uncles and aunts (the children of a dead one per stirpes, or, when
    /// none survives, the first cousins), then the surviving relatives with the fewest steps up
    /// to a common ancestor and down.
    public static func planByDegree(decedent: String, who: String, rows: [RemoteKin]) -> DegreeOutcome {
        var names: [String: String] = [:]
        var status: [String: String] = [:]
        var first: [String: RemoteKin] = [:]
        for r in rows {
            names[r.id] = r.name
            status[r.id] = r.status
            if first[r.id] == nil { first[r.id] = r }
        }

        func at(_ rise: Int, _ fall: Int) -> [String] {
            codePointSorted(Array(Set(rows.filter { $0.rise == rise && $0.fall == fall }.map(\.id))))
        }
        func equal(_ ids: [String], _ quote: String) -> [PlannedShare] {
            ids.map { PlannedShare(heir: $0, share: Rational.reciprocal(ids.count), quote: quote) }
        }
        func allPredeceased(_ ids: ArraySlice<String>) -> Bool {
            ids.allSatisfy { status[$0] == "predeceased" }
        }
        func between(_ path: [String]) -> ArraySlice<String> {
            path.count > 2 ? path[1..<(path.count - 1)] : []
        }

        let parents = at(1, 0)
        let grandparents = at(2, 0)
        var parentsOf: [String: Set<String>] = [:]
        for p in parents {
            parentsOf[p] = Set(rows.filter { $0.rise == 2 && $0.fall == 1 && $0.id == p }.map { $0.down[0] })
        }

        /// The row a share passes down: the first whose people between the common ancestor and
        /// the heir all died first.
        func counted(_ heir: String) -> RemoteKin {
            rows.first { $0.id == heir && allPredeceased(between($0.down)) } ?? first[heir]!
        }
        func done(_ shares: [PlannedShare], _ half: [HalfBlood]) -> DegreeOutcome {
            var paths: [String: RemoteKin] = [:]
            for s in shares { paths[s.heir] = counted(s.heir) }
            return .plan(DegreePlan(shares: shares, paths: paths, halfBlood: half))
        }

        // (c)(4) parents.
        let blockedParents = blocked(parents, status, names, who)
        if !blockedParents.isEmpty { return .refused(blockedParents) }
        let aliveParents = parents.filter { status[$0] == "survives" }
        if !aliveParents.isEmpty { return done(equal(aliveParents, parentsQuote), []) }

        /// The heads under one root and the descendants of each dead head who could take, keyed
        /// by parent, down to `deepest` steps from the root (nil: no limit).
        func tree(_ rise: Int, _ heads: [String], _ deepest: Int? = nil) -> ([String: [Kin]], [Reason]) {
            var children: [String: [Kin]] = ["": heads.map { Kin(id: $0, name: names[$0]!, status: status[$0]!) }]
            var below: [String: Set<String>] = [:]
            var belowOrder: [String] = []
            for r in rows
            where r.rise == rise && r.fall >= 2 && heads.contains(r.down[1])
                && (deepest.map { r.fall <= $0 } ?? true) && allPredeceased(between(r.down))
            {
                if below[r.id] == nil { belowOrder.append(r.id) }
                below[r.id, default: []].insert(r.down[r.down.count - 2])
            }
            for kin in belowOrder where heads.contains(kin) { below[kin]!.insert("") }

            func reachable(_ kin: String) -> Bool {
                if status[kin] != "predeceased" { return true }
                if deepest != nil && !heads.contains(kin) { return false }
                return rows.contains { r in
                    guard between(r.down).contains(kin), status[r.id] != "predeceased" else { return false }
                    let from = r.down.firstIndex(of: kin)!
                    return allPredeceased(r.down[from..<(r.down.count - 1)])
                        && (deepest == nil || r.down[r.down.count - 2] == kin)
                }
            }

            let reasons = codePointSorted(belowOrder).filter { below[$0]!.count > 1 && reachable($0) }.map {
                Reason("two_lines_of_descent", "\(names[$0]!) descends from \(who)'s kin by two lines")
            }
            for kin in belowOrder where below[kin]!.count == 1 {
                let parent = below[kin]!.first!
                children[parent, default: []].append(Kin(id: kin, name: names[kin]!, status: status[kin]!, parent: parent))
            }
            for key in children.keys {
                children[key]!.sort { codePointLess($0.id, $1.id) }
            }
            return (children, reasons)
        }

        /// Everyone under `parent` whose share could matter, down to `depth` levels.
        func reached(_ children: [String: [Kin]], _ parent: String, _ depth: Int?) -> [String] {
            var out: [String] = []
            for kin in children[parent] ?? [] {
                out.append(kin.id)
                if kin.status == "predeceased" && (depth.map { $0 > 1 } ?? true) {
                    out += reached(children, kin.id, depth.map { $0 - 1 })
                }
            }
            return out
        }

        /// Each head who shares only one parent with the person they're a sibling of.
        func halfHeads(_ heads: [String], _ rise: Int) -> [String: String] {
            var half: [String: String] = [:]
            for head in heads {
                let sideways = rows.filter { $0.id == head && $0.rise == rise && $0.fall == 1 }
                let via = Set(sideways.map { rise == 2 ? $0.up[$0.up.count - 2] : decedent })
                let shared = Set(sideways.map { $0.down[0] })
                for person in codePointSorted(Array(via)) {
                    let own = rise == 2 ? parentsOf[person] ?? [] : Set(parents)
                    if own.count == 2 && shared.intersection(own).count == 1 { half[head] = person }
                }
            }
            return half
        }

        /// The head an heir takes through.
        func through(_ heir: String, _ heads: [String], _ children: [String: [Kin]]) -> String? {
            heads.first { heir == $0 || reached(children, $0, nil).contains(heir) }
        }

        func halfList(_ shares: [PlannedShare], _ heads: [String], _ children: [String: [Kin]],
                      _ halves: [String: String]) -> [HalfBlood] {
            var out: [HalfBlood] = []
            for s in shares {
                guard let head = through(s.heir, heads, children), let other = halves[head] else { continue }
                if let at = out.firstIndex(where: { $0.heir == s.heir }) {
                    out[at] = HalfBlood(heir: s.heir, head: head, other: other)
                } else {
                    out.append(HalfBlood(heir: s.heir, head: head, other: other))
                }
            }
            return out
        }

        // (c)(5) siblings, then nieces and nephews.
        let siblings = at(1, 1)
        var (children, reasons) = tree(1, siblings)
        if !reasons.isEmpty { return .refused(reasons) }
        let blockedSiblings = blocked(reached(children, "", nil), status, names, who)
        if !blockedSiblings.isEmpty { return .refused(blockedSiblings) }
        if !liveLines("", children).isEmpty {
            var shares: [PlannedShare] = []
            let kids = children
            func give(_ parent: String, _ amount: Rational, _ quote: String) {
                let heirs = liveLines(parent, kids)
                for kin in heirs {
                    if kin.status == "survives" {
                        shares.append(PlannedShare(heir: kin.id, share: amount.divided(by: heirs.count), quote: quote))
                    } else {
                        give(kin.id, amount.divided(by: heirs.count), quote)
                    }
                }
            }
            if kids[""]!.contains(where: { $0.status == "survives" }) {
                give("", .one, siblingsQuote)
            } else {
                let nieces = kids[""]!.flatMap { sibling in
                    (kids[sibling.id] ?? []).filter {
                        $0.status == "survives" || ($0.status == "predeceased" && !liveLines($0.id, kids).isEmpty)
                    }
                }
                for kin in nieces {
                    let part = Rational.reciprocal(nieces.count)
                    if kin.status == "survives" {
                        shares.append(PlannedShare(heir: kin.id, share: part, quote: niecesAndNephewsQuote))
                    } else {
                        give(kin.id, part, niecesAndNephewsQuote)
                    }
                }
            }
            return done(shares, halfList(shares, siblings, kids, halfHeads(siblings, 1)))
        }

        // (c)(6) grandparents.
        let blockedGrandparents = blocked(grandparents, status, names, who)
        if !blockedGrandparents.isEmpty { return .refused(blockedGrandparents) }
        let aliveGrandparents = grandparents.filter { status[$0] == "survives" }
        if !aliveGrandparents.isEmpty { return done(equal(aliveGrandparents, grandparentsQuote), []) }

        // (c)(7) uncles and aunts, then first cousins.
        let uncles = at(2, 1).filter { !parents.contains($0) }
        (children, reasons) = tree(2, uncles, 2)
        if !reasons.isEmpty { return .refused(reasons) }
        let blockedUncles = blocked(reached(children, "", 2), status, names, who)
        if !blockedUncles.isEmpty { return .refused(blockedUncles) }
        let halves = halfHeads(uncles, 2)
        if uncles.contains(where: { status[$0] == "survives" }) {
            var shares: [PlannedShare] = []
            let heads = uncles.filter { u in
                status[u] == "survives" || (children[u] ?? []).contains { $0.status == "survives" }
            }
            for head in heads {
                let part = Rational.reciprocal(heads.count)
                if status[head] == "survives" {
                    shares.append(PlannedShare(heir: head, share: part, quote: unclesAndAuntsQuote))
                    continue
                }
                let takers = (children[head] ?? []).filter { $0.status == "survives" }.map(\.id)
                shares += takers.map {
                    PlannedShare(heir: $0, share: part.divided(by: takers.count), quote: unclesAndAuntsQuote)
                }
            }
            return done(shares, halfList(shares, uncles, children, halves))
        }
        let cousins = codePointSorted(Array(Set(uncles.flatMap { u in
            (children[u] ?? []).filter { $0.status == "survives" }.map(\.id)
        })))
        if !cousins.isEmpty {
            let shares = equal(cousins, firstCousinsQuote)
            return done(shares, halfList(shares, uncles, children, halves))
        }

        // (c)(8) the more remote degrees: the fewest steps up to a common ancestor and down.
        var degree: [String: Int] = [:]
        var degreeOrder: [String] = []
        for r in rows {
            if let seen = degree[r.id] {
                degree[r.id] = min(seen, r.rise + r.fall)
            } else {
                degree[r.id] = r.rise + r.fall
                degreeOrder.append(r.id)
            }
        }
        let survivors = degreeOrder.filter { status[$0] == "survives" }
        let nearest = survivors.map { degree[$0]! }.min()
        let blocking: Set<String> = ["unclear", "birth_unclear", "born_after"]
        let doubtful = codePointSorted(degreeOrder.filter { kin in
            blocking.contains(status[kin]!) && (nearest.map { degree[kin]! <= $0 } ?? true)
        })
        let blockedRemote = blocked(doubtful, status, names, who)
        if !blockedRemote.isEmpty { return .refused(blockedRemote) }
        guard let nearest else {
            return .refused([
                Reason("no_heirs_in_scope", "no spouse, descendant or other relative in the record survived \(who)")
            ])
        }
        let takers = codePointSorted(survivors.filter { degree[$0] == nearest })
        var paths: [String: RemoteKin] = [:]
        for kin in takers {
            let own = rows.filter { $0.id == kin }
            let fewest = own.map { $0.rise + $0.fall }.min()!
            paths[kin] = own.first { $0.rise + $0.fall == fewest }
        }
        return .plan(DegreePlan(shares: equal(takers, remoteDegreesQuote), paths: paths, halfBlood: []))
    }
}
