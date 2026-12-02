import EveryHeirCore
import Foundation
import Relate

/// A person's own family, entered one call at a time into a copy of the rules-only store, the
/// way the engine's `Graph` entry calls take it (`add_person`, `add_holding`, `add_marriage`,
/// `add_child`). Each call runs in one write transaction: `settled_count` first (facts freeze
/// once a death is settled), then the call's guard reads, then its write. A refused call rolls
/// the transaction back, so it leaves the store as it was. The core (`Edit`) decides; this file
/// runs the bundled statements around it.
enum StoreEntry {
    enum Call: Equatable, Sendable {
        case person(Edit.Person)
        case holding(Edit.Holding)
        case marriage(a: String, b: String)
        case child(child: String, parent: String)
    }

    enum Failure: Error, Equatable {
        /// A read the call depends on returned no row.
        case noRow(String)
        /// A holding the guard accepts has a part that does not fit the store's 64-bit integer.
        /// The guard refuses that as bad_value first, as the engine does, so this is never
        /// expected: it stops a write rather than let a changed guard send Relate a number it
        /// cannot hold.
        case outOfRange(num: String, den: String)
    }

    /// Make one call. Nil once written; otherwise why it was refused, with nothing written.
    static func enter(_ call: Call, on db: Database) async throws -> Reason? {
        do {
            try await db.write { tx in
                if let reason = try enter(call, in: tx) { throw Refused(reason: reason) }
            }
            return nil
        } catch let refused as Refused {
            return refused.reason
        }
    }

    /// The call inside a transaction the caller owns. When it returns a reason the caller must
    /// roll back.
    static func enter(_ call: Call, in tx: Relate.Transaction) throws -> Reason? {
        guard let settled = try tx.run(statement("settled_count")).decode(CountRow.self).first else {
            throw Failure.noRow("settled_count")
        }
        if let reason = Edit.checkOpen(settledCount: settled.n) { return reason }
        switch call {
        case .person(let person):
            return try StoreEdit.apply(.addPerson(person), tx)
        case .marriage(let a, let b):
            return try StoreEdit.apply(.addMarriage(a: a, b: b), tx)
        case .child(let child, let parent):
            return try StoreEdit.apply(.addChild(child: child, parent: parent), tx)
        case .holding(let h):
            let reason = try Edit.checkHolding(
                h,
                entered: {
                    guard let row = try tx.run(statement("count_people", ["ids": .list([.string(h.person)])]))
                        .decode(CountRow.self).first
                    else { throw StoreSettle.Failure.noRow("count_people") }
                    return row.n == 1
                },
                holders: {
                    try tx.run(statement("tract_holders", ["tract": .string(h.tract)])).decode(HolderRow.self).map {
                        Edit.Holder(person: $0.person, share: try Rational(wireNum: $0.num, wireDen: $0.den))
                    }
                })
            if let reason { return reason }
            guard let (num, den) = Edit.holdingParts(h) else { throw Failure.outOfRange(num: h.num, den: h.den) }
            try tx.run(
                statement(
                    "add_holding",
                    [
                        "person": .string(h.person), "tract": .string(h.tract), "tract_name": .string(h.tractName),
                        "num": .int(num), "den": .int(den),
                    ]))
            return nil
        }
    }

    /// A `tract_holders` row.
    private struct HolderRow: Decodable {
        let person: String
        let num: String
        let den: String
    }

    private struct Refused: Error {
        let reason: Reason
    }

    private static func statement(_ name: String, _ parameters: [String: CypherValue] = [:]) throws -> Statement {
        try BundledCypher.statement(named: name, parameters)
    }
}
