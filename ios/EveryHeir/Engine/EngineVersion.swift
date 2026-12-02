import Foundation
import Relate

/// The Relate version the app is running on, read from the engine itself
/// through the shared statement `cypher/engine_version.cypher`.
enum EngineVersion {
    static func read(from database: Database, bundle: Bundle = .main) async throws -> String {
        let statement = try BundledCypher.statement(named: "engine_version", in: bundle)
        let result = try await database.read(statement)
        return try result.scalar(as: String.self)
    }

    /// The text of the engine cell.
    static func line(bundle: Bundle = .main) async -> String {
        do {
            let database = try Database.inMemory()
            return "RELATE \(try await read(from: database, bundle: bundle))"
        } catch BundledCypher.Failure.missing {
            return "version statement missing"
        } catch {
            return "engine error: \(error)"
        }
    }
}
