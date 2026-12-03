import EveryHeirCore
import Foundation
import Relate

/// One change to a family's facts after deaths have settled, done the way `Graph.edit` does it,
/// in one write transaction: read `deaths`, run `clear_derived`, apply the change (its guard
/// reads, then its write), read `deaths` again and settle again, in that order, every death that
/// was settled before. The edit commits only if the change passes its guard and each of those
/// deaths still settles; otherwise the transaction is rolled back whole and nothing changes. The
/// core (`Edit`) makes every decision; this file runs the bundled statements around it.
///
/// One edit may carry several changes (a new person, then their link to a parent): each change's
/// guard and write run in order, the first refusal stops the edit, and the deaths replay once,
/// after the last change.
enum StoreEdit {
    struct Outcome: Equatable, Sendable {
        let result: Edit.Result
        /// The deaths settled again, in replay order, with their shares. Empty when the edit
        /// did not commit.
        let settled: [Plan]
    }

    static func edit(_ change: Edit.Change, on db: Database, development: Bool = false) async throws -> Outcome {
        try await edit([change], on: db, development: development)
    }

    static func edit(_ changes: [Edit.Change], on db: Database, development: Bool = false) async throws -> Outcome {
        do {
            return try await db.write { tx in
                let outcome = try edit(changes, in: tx, development: development)
                guard outcome.result.committed else { throw RolledBack(outcome: outcome) }
                return outcome
            }
        } catch let rolledBack as RolledBack {
            return rolledBack.outcome
        }
    }

    /// The edit inside a transaction the caller owns. When the result is not committed the
    /// caller must roll back: the shares were already cleared.
    static func edit(_ changes: [Edit.Change], in tx: Relate.Transaction, development: Bool = false) throws
        -> Outcome
    {
        let before = try deaths(tx)
        try tx.run(statement("clear_derived"))
        for change in changes {
            if let reason = try apply(change, tx) {
                return Outcome(result: .refused(reason), settled: [])
            }
        }
        let after = try deaths(tx)
        var plans: [Plan] = []
        let result = try Edit.replay(before: before, after: after) { death in
            switch try StoreSettle.settle(death.id, in: tx, development: development) {
            case .ok(let plan):
                plans.append(plan)
                return nil
            case .refused(let reasons):
                return reasons
            }
        }
        return Outcome(result: result, settled: result.committed ? plans : [])
    }

    /// The change's guard and write. Returns why the change is refused, or nil once written.
    /// `StoreEntry` runs the same guard and write for a family entered from empty.
    static func apply(_ change: Edit.Change, _ tx: Relate.Transaction) throws -> Reason? {
        switch change {
        case .addPerson(let p):
            if let reason = Edit.checkPerson(p) { return reason }
            do {
                try tx.run(
                    statement(
                        "add_person",
                        [
                            "id": .string(p.id), "name": .string(p.name), "born_from": date(p.born?.from),
                            "born_to": date(p.born?.to), "died_from": date(p.died?.from), "died_to": date(p.died?.to),
                            "alive_on": date(p.aliveOn), "sex": text(p.sex), "spouse_election": text(p.spouseElection),
                        ]))
            } catch let error as RelateError where isConstraintViolation(error) {
                return Edit.duplicatePerson(p.id)
            }
            return nil

        case .addChild(let child, let parent):
            let link: [String: CypherValue] = ["child": .string(child), "parent": .string(parent)]
            let row = try tx.run(statement("guard_add_child", link)).decode(ChildGuardRow.self).first
            let reason = try Edit.checkChild(
                child: child, parent: parent, guard: row?.check,
                cyclePath: { try loopPath(tx, pairs: [[parent, child]]) },
                marriedLinkPath: { try path(tx, "married_link_path", link) })
            if let reason { return reason }
            try tx.run(statement("add_child", link))
            return nil

        case .addMarriage(let a, let b):
            let pair: [String: CypherValue] = ["a": .string(a), "b": .string(b)]
            let reason = try Edit.checkMarriage(
                a: a, b: b,
                countPeople: {
                    guard let row = try tx.run(statement("count_people", ["ids": .list([.string(a), .string(b)])]))
                        .decode(CountRow.self).first
                    else { throw StoreSettle.Failure.noRow("count_people") }
                    return row.n
                },
                inLine: {
                    guard let row = try tx.run(statement("guard_add_marriage", pair)).decode(MarriageGuardRow.self).first
                    else { throw StoreSettle.Failure.noRow("guard_add_marriage") }
                    return row.married_in_line
                },
                path: { try loopPath(tx, pairs: [[a, b], [b, a]]) })
            if let reason { return reason }
            try tx.run(statement("add_marriage", ["a": .string(a), "b": .string(b)]))
            return nil

        case .moveDates(let move):
            let id: CypherValue = .string(move.id)
            let outcome = try Edit.moveDates(
                move,
                read: { try tx.run(statement("person_dates", ["id": id])).decode(PersonDatesRow.self).first?.dates },
                guardDates: { bornFrom, bornTo in
                    guard
                        let row = try tx.run(
                            statement("guard_dates", ["id": id, "born_from": date(bornFrom), "born_to": date(bornTo)])
                        ).decode(DatesGuardRow.self).first
                    else { throw StoreSettle.Failure.noRow("guard_dates") }
                    return row.check
                })
            switch outcome {
            case .refused(let reasons):
                return reasons.first ?? Reason("bad_value", "the new dates were refused")
            case .ok(let dates):
                try tx.run(
                    statement(
                        "set_dates",
                        [
                            "id": id, "born_from": date(dates.bornFrom), "born_to": date(dates.bornTo),
                            "died_from": date(dates.diedFrom), "died_to": date(dates.diedTo),
                            "alive_on": date(dates.aliveOn),
                        ]))
                return nil
            }

        case .unknown(let kind):
            return Edit.unknownKind(kind)
        }
    }

    /// The engine's test for a duplicate id: the store's uniqueness constraint refused the write.
    static func isConstraintViolation(_ error: RelateError) -> Bool {
        if case .engine(let engine) = error, engine.isConstraintViolation { return true }
        return String(describing: error).contains("ConstraintValidationFailed")
    }

    private struct RolledBack: Error {
        let outcome: Outcome
    }

    private static func deaths(_ tx: Relate.Transaction) throws -> [Edit.DeathRow] {
        try tx.run(statement("deaths")).decode(DeathListRow.self).map(\.row)
    }

    private static func loopPath(_ tx: Relate.Transaction, pairs: [[String]]) throws -> [String] {
        let values = pairs.map { CypherValue.list($0.map(CypherValue.string)) }
        return try path(tx, "loop_path", ["pairs": .list(values)])
    }

    private static func path(
        _ tx: Relate.Transaction, _ name: String, _ parameters: [String: CypherValue]
    ) throws -> [String] {
        struct PathRow: Decodable { let ids: [String] }
        guard let row = try tx.run(statement(name, parameters)).decode(PathRow.self).first
        else { throw StoreSettle.Failure.noRow(name) }
        return row.ids
    }

    private static func statement(_ name: String, _ parameters: [String: CypherValue] = [:]) throws -> Statement {
        try BundledCypher.statement(named: name, parameters)
    }

    private static func date(_ day: CivilDate?) -> CypherValue { day.map { .string($0.description) } ?? .null }
    private static func text(_ value: String?) -> CypherValue { value.map { .string($0) } ?? .null }
}
