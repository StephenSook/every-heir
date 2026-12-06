/// Two rules the land screen shares with the web page, checked against
/// vectors/opening-and-status.json on the web and both phones.
public enum Opening {
    /// A death on the timeline, in cypher/deaths.cypher order.
    public struct Death: Equatable, Sendable {
        public let person: String
        /// The last day of the death's range: the date the land is read on after it.
        public let diedTo: CivilDate
        public let settled: Bool

        public init(person: String, diedTo: CivilDate, settled: Bool) {
            self.person = person
            self.diedTo = diedTo
            self.settled = settled
        }
    }

    /// The death the land opens on (web/src/ui/own-family-steps.ts, `openingAsOf`): the settled
    /// death with the latest last day, the later one in the list on a tie. With no death settled,
    /// a first holder's death; with no holder among the deaths either, the first death. Nil for
    /// no deaths.
    public static func index(_ deaths: [Death], holders: Set<String>) -> Int? {
        guard !deaths.isEmpty else { return nil }
        var candidates = deaths.indices.filter { deaths[$0].settled }
        if candidates.isEmpty { candidates = deaths.indices.filter { holders.contains(deaths[$0].person) } }
        // The later index wins a tie, so `>=` keeps moving to it.
        return candidates.reduce(nil as Int?) { best, index in
            guard let best else { return index }
            return deaths[index].diedTo >= deaths[best].diedTo ? index : best
        } ?? 0
    }

    /// The date the original holdings are read on, before any death.
    public static let originalHoldingsDate = CivilDate(year: 1, month: 1, day: 1)!

    /// Whether an owner whose estate is settled is living on record on `asOf`
    /// (web/src/ui/SignatureList.tsx, `ownerStatus`): alive on that date or later and, when a birth
    /// range is recorded, born by that date at the latest, unless the record has them alive on the
    /// date itself. Never on the original holdings date.
    public static func livingOnRecord(aliveOn: CivilDate?, bornTo: CivilDate?, asOf: CivilDate?) -> Bool {
        guard let asOf, asOf != originalHoldingsDate, let aliveOn, aliveOn >= asOf else { return false }
        guard let bornTo else { return true }
        return bornTo <= asOf || aliveOn == asOf
    }
}
