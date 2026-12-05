/// A calendar day with no time or zone, as a Cypher DATE and Python's `date`.
public struct CivilDate: Hashable, Comparable, Sendable, CustomStringConvertible {
    public let year: Int
    public let month: Int
    public let day: Int

    public init?(year: Int, month: Int, day: Int) {
        guard (1...9999).contains(year), (1...12).contains(month) else { return nil }
        let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
        let days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
        guard (1...days).contains(day) else { return nil }
        self.year = year
        self.month = month
        self.day = day
    }

    /// `YYYY-MM-DD`, as Python's `date.isoformat()` writes it.
    public init?(iso: String) {
        let parts = iso.split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 3, parts[0].count == 4, parts[1].count == 2, parts[2].count == 2,
            parts.allSatisfy({ $0.unicodeScalars.allSatisfy { (48...57).contains($0.value) } }),
            let y = Int(parts[0]), let m = Int(parts[1]), let d = Int(parts[2])
        else { return nil }
        self.init(year: y, month: m, day: d)
    }

    public static func < (a: CivilDate, b: CivilDate) -> Bool {
        (a.year, a.month, a.day) < (b.year, b.month, b.day)
    }

    /// The same day `months` calendar months later, or that month's last day when it is shorter
    /// (the engine's `_add_months`). Nil past the last day a date can hold (year 9999), where
    /// Python raises.
    public func adding(months: Int) -> CivilDate? {
        let index = month - 1 + months
        let year = self.year + index / 12
        let month = index % 12 + 1
        for last in [31, 30, 29, 28] where CivilDate(year: year, month: month, day: last) != nil {
            return CivilDate(year: year, month: month, day: min(day, last))
        }
        return nil
    }

    /// Days since 0001-01-01 (Python's `date.toordinal() - 1`), so one date minus another counts
    /// days as `(a - b).days` does.
    public var dayNumber: Int {
        // Howard Hinnant's days_from_civil, shifted to 0001-01-01.
        let y = month <= 2 ? year - 1 : year
        let era = y / 400
        let yoe = y - era * 400
        let mp = (month + 9) % 12
        let doy = (153 * mp + 2) / 5 + day - 1
        let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
        return era * 146_097 + doe - 306
    }

    public var description: String {
        func pad(_ n: Int, _ width: Int) -> String {
            let s = String(n)
            return String(repeating: "0", count: max(0, width - s.count)) + s
        }
        return "\(pad(year, 4))-\(pad(month, 2))-\(pad(day, 2))"
    }
}
