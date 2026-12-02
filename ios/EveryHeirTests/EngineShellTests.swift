import Foundation
import Relate
import XCTest

@testable import EveryHeir

final class EngineShellTests: XCTestCase {
    /// The repo's cypher/ folder, found from this file's path (ios/EveryHeirTests/).
    private var repoCypher: URL {
        URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()  // ios/EveryHeirTests
            .deletingLastPathComponent()  // ios
            .deletingLastPathComponent()  // repo root
            .appendingPathComponent("cypher")
    }

    func testTheVersionComesFromTheBundledStatementAndIsThePinnedRelease() async throws {
        let database = try Database.inMemory()
        let version = try await EngineVersion.read(from: database)
        XCTAssertEqual(version, "1.5.0")
    }

    func testTheEngineCellNamesTheVersion() async {
        let line = await EngineVersion.line()
        XCTAssertEqual(line, "RELATE 1.5.0")
    }

    func testAMissingStatementIsRefusedByName() {
        XCTAssertThrowsError(try BundledCypher.text(named: "no_such_statement")) { error in
            XCTAssertEqual(error as? BundledCypher.Failure, .missing("no_such_statement"))
        }
    }

    func testTheBundledStatementsEqualTheRepoFilesByteForByte() throws {
        let fm = FileManager.default
        let repoNames = try fm.contentsOfDirectory(atPath: repoCypher.path)
            .filter { $0.hasSuffix(".cypher") }.sorted()
        let bundleDir = try XCTUnwrap(Bundle.main.url(forResource: "cypher", withExtension: nil))
        let bundledNames = try fm.contentsOfDirectory(atPath: bundleDir.path)
            .filter { $0.hasSuffix(".cypher") }.sorted()

        XCTAssertFalse(repoNames.isEmpty, "found no .cypher files in \(repoCypher.path)")
        XCTAssertEqual(bundledNames, repoNames, "the app bundles a different set of statements")
        for name in repoNames {
            let repo = try Data(contentsOf: repoCypher.appendingPathComponent(name))
            let bundled = try Data(contentsOf: bundleDir.appendingPathComponent(name))
            XCTAssertEqual(bundled, repo, "\(name) in the app differs from the repo")
        }
    }
}
