import EveryHeirCore
import Foundation
import Relate

/// One death settled on the phone the way `Graph._settle` settles it: the bundled statements
/// read the store, the core decides (`Settle.era`, `Settle.plan`), and the shares are written,
/// summed in Cypher and checked against the chain bound, all inside one write transaction.
/// A refusal rolls the transaction back, so it writes nothing.
enum StoreSettle {
    enum Failure: Error, Equatable {
        /// `death_context` found no person with this id (the engine raises KeyError).
        case unknownPerson(String)
        /// A one-row read (`descent_over_bound`, `kin_over_bound`, `chain_over_bound`,
        /// `person_dates`, `quotes_cited`) returned no row.
        case noRow(String)
    }

    /// One death of a replay, as the engine's export records it.
    struct Death: Equatable, Sendable {
        let person: String
        let outcome: Outcome<Plan>
    }

    /// Settle one death in its own write transaction: committed when it settles, rolled back
    /// when it is refused.
    static func settle(_ x: String, on db: Database, development: Bool = false) async throws -> Outcome<Plan> {
        do {
            let plan = try await db.write { tx in
                switch try settle(x, in: tx, development: development) {
                case .ok(let plan): return plan
                case .refused(let reasons): throw Refused(reasons: reasons)
                }
            }
            return .ok(plan)
        } catch let refused as Refused {
            return .refused(refused.reasons)
        }
    }

    struct StoppedDeath: Sendable {
        let person: String
        let reasons: [Reason]
    }

    /// Settle a new family's deaths in date order. Stop at the first refusal.
    static func settleAll(of tract: String, on db: Database) async throws -> (plans: [Plan], stopped: StoppedDeath?) {
        let (deaths, holders) = try await db.read { tx in
            let deaths = try tx.run(statement("deaths", [:])).decode(DeathListRow.self)
            let holders = try tx.run(statement("tract_holders", ["tract": .string(tract)])).decode(TractHolderRow.self)
            return (deaths, Set(holders.map(\.person)))
        }
        var holding = holders
        var plans: [Plan] = []
        // Only the first holders and heirs who have received a share can pass one on. A death of
        // someone with no share yet waits, and settles once a settlement gives them one, in date
        // order, as court_check.settle_listed does: a child whose death range starts before the
        // parent's death but who outlived the parent comes first in date order.
        var waiting: [String] = []
        for death in deaths where !death.settled {
            guard holding.contains(death.id) else {
                waiting.append(death.id)
                continue
            }
            var next: String? = death.id
            while let id = next {
                switch try await settle(id, on: db) {
                case .ok(let plan):
                    plans.append(plan)
                    holding.formUnion(plan.shares.map { $0.heir })
                case .refused(let reasons):
                    return (plans, StoppedDeath(person: id, reasons: reasons))
                }
                if let index = waiting.firstIndex(where: { holding.contains($0) }) {
                    next = waiting.remove(at: index)
                } else {
                    next = nil
                }
            }
        }
        return (plans, nil)
    }

    /// Settle the deaths in this order, each in its own transaction, as the export and the court
    /// check replay them: the first refusal stops every later death (`earlier_death_refused`).
    static func replay(_ deaths: [String], on db: Database, development: Bool = false) async throws -> [Death] {
        var out: [Death] = []
        var blocked: String?
        for person in deaths {
            if let blocked {
                out.append(Death(person: person, outcome: .refused([Settle.earlierDeathRefused(blocked)])))
                continue
            }
            let outcome = try await settle(person, on: db, development: development)
            if case .refused = outcome { blocked = person }
            out.append(Death(person: person, outcome: outcome))
        }
        return out
    }

    /// The settle inside a transaction the caller owns. On a refusal the caller must roll back:
    /// shares may already be written when the sum or the chain check refuses.
    static func settle(_ x: String, in tx: Relate.Transaction, development: Bool = false) throws -> Outcome<Plan> {
        let who: [String: CypherValue] = ["x": .string(x)]
        guard let row = try tx.run(statement("death_context", who)).decode(DeathContextRow.self).first else {
            throw Failure.unknownPerson(x)
        }
        let ctx = try row.context()

        let eraOutcome = try Settle.era(for: ctx, development: development) {
            try over(tx, "descent_over_bound", who)
        }
        let era: Era
        switch eraOutcome {
        case .refused(let reasons): return .refused(reasons)
        case .ok(let found): era = found
        }

        let spouses = try tx.run(statement("spouses", who)).decode(SpouseRow.self).map(\.kin)
        let descendants = try tx.run(statement("descendants", who)).decode(DescendantRow.self).map(\.kin)
        // The later reads, each run only where the core asks for it, in this transaction.
        let reads = Settle.Reads(
            survivorship: {
                guard let diedFrom = ctx.diedFrom, let diedTo = ctx.diedTo else { return [] }
                let span: [String: CypherValue] = [
                    "died_from": .string(diedFrom.description), "died_to": .string(diedTo.description),
                ]
                return try tx.run(statement("survivorship_rule", span)).decode(SurvivorshipRow.self).map(\.rule)
            },
            personDates: { id in
                guard
                    let row = try tx.run(statement("person_dates", ["id": .string(id)])).decode(PersonDatesRow.self)
                        .first
                else { throw Failure.noRow("person_dates") }
                return row.settleDates
            },
            kinOverBound: { try over(tx, "kin_over_bound", who) },
            remoteKin: { try tx.run(statement("remote_kin", who)).decode(RemoteKinRow.self).map(\.kin) },
            quote: { id in
                let cited: CypherValue = .list([.map(["era": .string(era.id), "quote": .string(id)])])
                guard
                    let row = try tx.run(statement("quotes_cited", ["cited": cited])).decode(CitedQuoteRow.self).first
                else { throw Failure.noRow("quotes_cited") }
                return QuoteText(cite: row.cite, text: row.text, url: row.url)
            })

        let plan: Plan
        switch try Settle.plan(
            context: ctx, era: era, spouses: spouses, descendants: descendants, development: development,
            reads: reads)
        {
        case .refused(let reasons): return .refused(reasons)
        case .ok(let found): plan = found
        }

        // Settle.plan refused any share that does not fit 64 bits, so every share has parts.
        let shares: [CypherValue] = plan.shares.compactMap { share in
            share.share.int64Parts.map { parts in
                .map([
                    "heir": .string(share.heir), "num": .int(parts.num), "den": .int(parts.den),
                    "quote": .string(share.quote),
                ])
            }
        }
        guard shares.count == plan.shares.count else { return .refused([Settle.outOfRangeReason(ctx.name)]) }

        let total: [SumRow]
        do {
            try tx.run(
                statement("write_shares", ["x": .string(x), "rule": .string(era.id), "shares": .list(shares)]))
            total = try tx.run(statement("sum_shares", who)).decode(SumRow.self)
        } catch let error as RelateError where isOutOfRange(error) {
            return .refused([Settle.outOfRangeReason(ctx.name)])
        }
        guard let sum = total.first, try Settle.sumIsOne(num: sum.num, den: sum.den) else {
            return .refused([Settle.notOne(ctx.name)])
        }
        if try over(tx, "chain_over_bound", [:]) {
            return .refused([Settle.chainTooDeep(ctx.name)])
        }
        return .ok(plan)
    }

    /// The engine's `_is_out_of_range`: Relate's 64-bit integer overflow, by its message.
    static func isOutOfRange(_ error: RelateError) -> Bool {
        String(describing: error).contains("integer out of range")
    }

    private struct Refused: Error {
        let reasons: [Reason]
    }

    private static func statement(_ name: String, _ parameters: [String: CypherValue]) throws -> Statement {
        try BundledCypher.statement(named: name, parameters)
    }

    private static func over(_ tx: Relate.Transaction, _ name: String, _ parameters: [String: CypherValue]) throws
        -> Bool
    {
        guard let row = try tx.run(statement(name, parameters)).decode(OverRow.self).first else {
            throw Failure.noRow(name)
        }
        return row.over
    }
}

/// The owners of a tract on a date, read with the bundled `holdings` statement.
enum StoreHoldings {
    enum Failure: Error, Equatable {
        /// A path's product or a sum does not fit 64 bits (the engine's ShareRangeError,
        /// `share_arithmetic_out_of_range`).
        case outOfRange(tract: String, asOf: String)
    }

    static func owners(of tract: String, asOf: String, in tx: Relate.Transaction) throws -> [OwnerRow] {
        do {
            return try tx.run(
                BundledCypher.statement(named: "holdings", ["tract": .string(tract), "as_of": .string(asOf)])
            ).decode(OwnerRow.self)
        } catch let error as RelateError where StoreSettle.isOutOfRange(error) {
            throw Failure.outOfRange(tract: tract, asOf: asOf)
        }
    }
}
