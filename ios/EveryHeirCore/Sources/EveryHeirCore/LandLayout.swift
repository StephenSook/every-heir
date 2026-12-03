import BigInt

/// The land bar's layout and its label rail, ported from web/src/ui/land-layout.ts so the three
/// clients draw the same segments, the same patterns and the same labels for the same rows.
/// Widths are exact until the last step: shares stay integers over one common denominator, and
/// only the final position on screen is a floating-point number.
public enum LandLayout {
    /// One owner's share of the tract.
    public struct Row: Equatable, Sendable {
        public let owner: String
        public let num: BigInt
        public let den: BigInt

        public init(owner: String, num: BigInt, den: BigInt) {
            self.owner = owner
            self.num = num
            self.den = den
        }

        /// From the strings the `holdings` statement returns, as the engine reads them.
        public init(owner: String, wireNum: String, wireDen: String) throws(Rational.Failure) {
            self.init(owner: owner, num: try Rational.wireInteger(wireNum), den: try Rational.wireInteger(wireDen))
        }
    }

    public struct Slice: Equatable, Sendable {
        public let row: Row
        /// The share over the bar's common denominator.
        public let weight: BigInt
    }

    public enum Segment: Equatable, Sendable {
        /// An owner wide enough to draw alone.
        case owner(Slice)
        /// Every owner narrower than 3 points, drawn as one block.
        case tail(weight: BigInt, members: [Slice])
        /// Land no owner holds on this date.
        case unrecorded(weight: BigInt)

        public var weight: BigInt {
            switch self {
            case .owner(let slice): slice.weight
            case .tail(let weight, _), .unrecorded(let weight): weight
            }
        }

        /// The rows this segment draws, in order.
        public var rows: [Row] {
            switch self {
            case .owner(let slice): [slice.row]
            case .tail(_, let members): members.map(\.row)
            case .unrecorded: []
            }
        }
    }

    /// The fill a segment and its owners' swatches share, as the web's data-pattern values.
    public enum Pattern: String, Equatable, Sendable {
        case diagonal = "0"
        case dots = "1"
        case stripes = "2"
        case tail
        case unrecorded
    }

    public struct Bar: Equatable, Sendable {
        public let denominator: BigInt
        public let segments: [Segment]
    }

    /// One label on the rail under the bar. `start` and `end` are the span it names on the bar,
    /// `left` and `right` where its text sits; a folded label names several narrow segments.
    public struct Label: Equatable, Sendable {
        public let start: Double
        public let end: Double
        public let left: Double
        public let right: Double
        public let text: String
        public let folded: Bool
        public let owners: [String]
    }

    public enum Failure: Error, Equatable, Sendable {
        case holdingsCoverMoreThanTheTract
    }

    private static let ownerPatterns: [Pattern] = [.diagonal, .dots, .stripes]

    /// Owners from the largest share down. Equal shares keep their order.
    public static func ordered(_ rows: [Row]) -> [Row] {
        rows.enumerated().sorted { a, b in
            let delta = b.element.num * a.element.den - a.element.num * b.element.den
            return delta < 0 || (delta == 0 && a.offset < b.offset)
        }.map(\.element)
    }

    public static func pattern(_ segment: Segment, index: Int) -> Pattern {
        switch segment {
        case .owner: ownerPatterns[index % ownerPatterns.count]
        case .tail: .tail
        case .unrecorded: .unrecorded
        }
    }

    /// Each owner's pattern, an owner in the tail taking the tail's.
    public static func patterns(_ bar: Bar) -> [String: Pattern] {
        var found: [String: Pattern] = [:]
        for (index, segment) in bar.segments.enumerated() {
            for row in segment.rows { found[row.owner] = pattern(segment, index: index) }
        }
        return found
    }

    /// Where a weight ends on a bar `width` wide, as the web's scaleLandWeight.
    public static func scale(_ weight: BigInt, denominator: BigInt, width: Double) -> Double {
        Double(weight * 1_000_000_000 / denominator) * width / 1_000_000_000
    }

    /// Where each segment starts and ends on a bar `width` wide, in segment order. The last
    /// segment ends at `width` exactly.
    public static func spans(_ bar: Bar, width: Double) -> [ClosedRange<Double>] {
        var offset = BigInt(0)
        return bar.segments.map { segment in
            let start = scale(offset, denominator: bar.denominator, width: width)
            offset += segment.weight
            return start...scale(offset, denominator: bar.denominator, width: width)
        }
    }

    public static func layout(_ rows: [Row], width: Double) throws(Failure) -> Bar {
        let denominator = rows.reduce(BigInt(1)) { lcd, row in
            lcd / lcd.greatestCommonDivisor(with: row.den) * row.den
        }
        var segments: [Segment] = []
        var members: [Slice] = []
        // The width in units of 1/1024 point, so the 3-point test needs no rounded share.
        let widthUnits = BigInt((width * 1024).rounded(.toNearestOrAwayFromZero))
        var unrecorded = denominator
        var tailWeight = BigInt(0)
        for row in rows {
            let weight = row.num * (denominator / row.den)
            unrecorded -= weight
            if widthUnits > 0 && weight * widthUnits < 3072 * denominator {
                members.append(Slice(row: row, weight: weight))
                tailWeight += weight
            } else {
                segments.append(.owner(Slice(row: row, weight: weight)))
            }
        }
        if !members.isEmpty { segments.append(.tail(weight: tailWeight, members: members)) }
        if unrecorded > 0 { segments.append(.unrecorded(weight: unrecorded)) }
        if unrecorded < 0 { throw .holdingsCoverMoreThanTheTract }
        return Bar(denominator: denominator, segments: segments)
    }

    private struct Draft {
        var start: Double
        var end: Double
        var rows: [Row]
        var text = ""
        var size = 0.0
        var folded = false
    }

    /// The labels for a bar `width` wide, as the web's planLandLabels: each segment wide enough
    /// gets its owner's name and fraction, or the fraction alone; neighbouring narrow segments
    /// fold into one label ("5 × 1/40" when their shares are equal, "N small shares" if not).
    /// No two labels overlap and none passes the end. Empty when even folding can't fit.
    public static func labels(
        _ bar: Bar, names: [String: String], width: Double, measure: (String) -> Double
    ) -> [Label] {
        guard width > 0 else { return [] }
        func sizeOf(_ text: String) -> Double { measure(text).rounded(.up) + 8 }
        func fraction(_ row: Row) -> String { "\(row.num)/\(row.den)" }
        func fold(_ run: Draft) -> Draft {
            let first = run.rows[0]
            let count = run.rows.count
            let countText = "\(count) small \(count == 1 ? "share" : "shares")"
            let equal = run.rows.allSatisfy { $0.num * first.den == first.num * $0.den }
            var text = equal ? (count == 1 ? fraction(first) : "\(count) × \(fraction(first))") : countText
            if sizeOf(text) > width { text = countText }
            return Draft(start: run.start, end: run.end, rows: run.rows, text: text, size: sizeOf(text), folded: true)
        }

        var drafts: [Draft] = []
        var narrow: Draft?
        var offset = BigInt(0)
        for segment in bar.segments {
            let start = scale(offset, denominator: bar.denominator, width: width)
            offset += segment.weight
            let end = scale(offset, denominator: bar.denominator, width: width)
            if case .unrecorded = segment { continue }
            let rows = segment.rows
            if case .owner(let slice) = segment {
                let share = fraction(slice.row)
                let full = "\(names[slice.row.owner] ?? slice.row.owner) \(share)"
                let text = sizeOf(full) <= end - start ? full : share
                let size = sizeOf(text)
                if size <= end - start {
                    if let run = narrow { drafts.append(fold(run)) }
                    narrow = nil
                    drafts.append(Draft(start: start, end: end, rows: rows, text: text, size: size))
                    continue
                }
            }
            if narrow == nil { narrow = Draft(start: start, end: end, rows: []) }
            narrow?.end = end
            narrow?.rows.append(contentsOf: rows)
        }
        if let run = narrow { drafts.append(fold(run)) }

        var remaining = drafts.reduce(0) { $0 + $1.size }
        // A crowded rail can borrow room from the next segment or fold more neighbours.
        while remaining > width && drafts.count > 1 {
            let last = drafts.removeLast()
            let before = drafts.removeLast()
            let merged = fold(Draft(start: before.start, end: last.end, rows: before.rows + last.rows))
            drafts.append(merged)
            remaining += merged.size - last.size - before.size
        }
        guard remaining <= width else { return [] }

        var right = 0.0
        return drafts.map { draft in
            let left = max(right, min((draft.start + draft.end - draft.size) / 2, width - remaining))
            right = left + draft.size
            remaining -= draft.size
            return Label(
                start: draft.start, end: draft.end, left: left, right: right, text: draft.text,
                folded: draft.folded, owners: draft.rows.map(\.owner))
        }
    }
}
