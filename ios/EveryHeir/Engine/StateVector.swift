import EveryHeirCore
import Foundation

/// A family in the vector format of vectors/states.json and web/src/engine/state-worked-example.json,
/// read as the page's `vectorFamily` (web/src/engine/state-vector.ts) reads it: a year or a month
/// stands for its first to its last day, a single date for that day, and a share is [num, den].
extension StateWorksheet.Family {
    enum VectorFailure: Error, Equatable {
        case shape(String)
    }

    init(vector object: Any) throws {
        guard let family = object as? [String: Any] else { throw VectorFailure.shape("family") }
        func list(_ key: String) throws -> [[String: Any]] {
            guard let rows = (family[key] ?? []) as? [[String: Any]] else { throw VectorFailure.shape(key) }
            return rows
        }
        func string(_ row: [String: Any], _ key: String) throws -> String {
            guard let value = row[key] as? String else { throw VectorFailure.shape(key) }
            return value
        }
        func flag(_ row: [String: Any], _ key: String) throws -> Bool? {
            guard let value = row[key] else { return nil }
            guard let number = value as? NSNumber, CFGetTypeID(number) == CFBooleanGetTypeID() else {
                throw VectorFailure.shape(key)
            }
            return number.boolValue
        }
        people = try list("people").map { row in
            Person(
                id: try string(row, "id"), name: try string(row, "name"), born: try Self.span(row["born"]),
                died: try Self.span(row["died"]), aliveOn: try (row["alive_on"] as? String).map(Self.day),
                sex: row["sex"] as? String, spouseElection: row["spouse_election"] as? String,
                descendantsComplete: try flag(row, "descendants_complete"),
                specialRightsResolved: try flag(row, "special_rights_resolved"),
                alabamaParentsComplete: try flag(row, "alabama_parents_complete"),
                alabamaSurvivalConfirmed: try flag(row, "alabama_survival_confirmed"))
        }
        children = try list("children").map { (try string($0, "child"), try string($0, "parent")) }
        marriages = try list("marriages").map { (try string($0, "a"), try string($0, "b")) }
        simultaneousDeaths = try list("simultaneous_deaths").map { row in
            guard let pair = row["people"] as? [String] else { throw VectorFailure.shape("simultaneous_deaths") }
            return pair
        }
        holdings = try list("holdings").map { row in
            guard let share = row["share"] as? [NSNumber], share.count == 2 else { throw VectorFailure.shape("share") }
            let answers = (row["homestead"] as? [String: Any]) ?? [:]
            return Holding(
                person: try string(row, "person"), tract: try string(row, "tract"),
                tractName: try string(row, "tract_name"), num: share[0].stringValue, den: share[1].stringValue,
                state: (row["state"] as? String) ?? "GA",
                homestead: try answers.keys.sorted().map { id in
                    guard let answer = try flag(answers, id) else { throw VectorFailure.shape("homestead") }
                    return StateWorksheet.Family.Homestead(person: id, answer: answer)
                })
        }
        deaths = family["deaths"] as? [String]
    }

    private static func day(_ text: String) throws -> CivilDate {
        guard let day = CivilDate(iso: text), day.description == text else { throw VectorFailure.shape(text) }
        return day
    }

    /// state-vector.ts `dateEdge`: a year or a month as its first or last day.
    private static func edge(_ value: String, last: Bool) throws -> CivilDate {
        if value.count == 4, let year = Int(value) {
            return CivilDate(year: year, month: last ? 12 : 1, day: last ? 31 : 1)!
        }
        if value.count == 7 {
            let first = try day(value + "-01")
            guard last else { return first }
            let next = first.adding(months: 1)!
            return CivilDate(dayNumberBefore: next)
        }
        return try day(value)
    }

    private static func span(_ value: Any?) throws -> Edit.DateRange? {
        guard let value else { return nil }
        let (first, last): (String, String)
        if let one = value as? String {
            (first, last) = (one, one)
        } else if let two = value as? [String], two.count == 2 {
            (first, last) = (two[0], two[1])
        } else {
            throw VectorFailure.shape("date range")
        }
        return Edit.DateRange(from: try edge(first, last: false), to: try edge(last, last: true))
    }
}

extension CivilDate {
    /// The day before `day`.
    fileprivate init(dayNumberBefore day: CivilDate) {
        var probe = CivilDate(year: day.year, month: day.month, day: 1)!
        if day.day > 1 {
            probe = CivilDate(year: day.year, month: day.month, day: day.day - 1)!
        } else {
            let month = day.month == 1 ? 12 : day.month - 1
            let year = day.month == 1 ? day.year - 1 : day.year
            var last = 31
            while CivilDate(year: year, month: month, day: last) == nil { last -= 1 }
            probe = CivilDate(year: year, month: month, day: last)!
        }
        self = probe
    }
}
