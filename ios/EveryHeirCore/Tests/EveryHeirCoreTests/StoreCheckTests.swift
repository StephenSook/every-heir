import Foundation
import XCTest

@testable import EveryHeirCore

/// StoreCheck's SHA-256 against Python's hashlib (Tests/Vectors/hash-vectors.json, written by
/// make_hash_vectors.py), and the check itself against the committed store and its manifest.
final class StoreCheckTests: XCTestCase {
    struct Case: Decodable {
        let hex: String
        let repeat_: Int
        let sha256: String
        enum CodingKeys: String, CodingKey {
            case hex, sha256
            case repeat_ = "repeat"
        }
    }

    struct Vectors: Decodable { let cases: [Case] }

    private static let here = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    /// The repo root: Tests/EveryHeirCoreTests -> Tests -> EveryHeirCore -> ios -> repo.
    private static let repo = here.deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent()

    private func bytes(hex: String) throws -> [UInt8] {
        let digits = Array(hex.utf8)
        guard digits.count % 2 == 0 else { throw CocoaError(.coderInvalidValue) }
        return try stride(from: 0, to: digits.count, by: 2).map { i in
            guard let byte = UInt8(String(decoding: digits[i..<i + 2], as: UTF8.self), radix: 16) else {
                throw CocoaError(.coderInvalidValue)
            }
            return byte
        }
    }

    func testSHA256IsHashlibs() throws {
        let url = Self.here.deletingLastPathComponent().appendingPathComponent("Vectors/hash-vectors.json")
        let cases = try JSONDecoder().decode(Vectors.self, from: Data(contentsOf: url)).cases
        XCTAssertGreaterThan(cases.count, 200)
        for c in cases {
            let one = try bytes(hex: c.hex)
            let message = c.repeat_ == 1 ? one : Array([[UInt8]](repeating: one, count: c.repeat_).joined())
            XCTAssertEqual(StoreCheck.sha256Hex(message), c.sha256, "\(message.count) bytes")
        }
    }

    private func committed() throws -> (store: [UInt8], manifest: String) {
        let store = try Data(contentsOf: Self.repo.appendingPathComponent(StoreCheck.storePath))
        let manifest = try String(
            contentsOf: Self.repo.appendingPathComponent("data/MANIFEST.sha256"), encoding: .utf8)
        return ([UInt8](store), manifest)
    }

    func testTheCommittedStoreVerifiesAgainstItsManifest() throws {
        let (store, manifest) = try committed()
        XCTAssertNil(StoreCheck.verify(store, manifest: manifest))
        XCTAssertNotNil(StoreCheck.manifest(manifest)?[StoreCheck.storePath])
    }

    func testAChangedByteOrABadManifestIsRefused() throws {
        let (store, manifest) = try committed()
        var changed = store
        changed[changed.count / 2] ^= 0x01
        XCTAssertEqual(StoreCheck.verify(changed, manifest: manifest)?.code, "store_not_verified")
        XCTAssertEqual(StoreCheck.verify(Array(store.dropLast()), manifest: manifest)?.code, "store_not_verified")

        let lines = manifest.split(separator: "\n").map(String.init)
        let without = lines.filter { !$0.hasSuffix("  \(StoreCheck.storePath)") }
        XCTAssertEqual(without.count, lines.count - 1)
        XCTAssertEqual(
            StoreCheck.verify(store, manifest: without.joined(separator: "\n"))?.message,
            "the manifest does not name \(StoreCheck.storePath)")

        let storeLine = try XCTUnwrap(lines.first { $0.hasSuffix("  \(StoreCheck.storePath)") })
        for bad in [
            storeLine.uppercased(),  // upper-case hex and path
            storeLine.replacingOccurrences(of: "  ", with: " "),  // one space
            String(storeLine.dropFirst()),  // 63 hex digits
            manifest + storeLine + "\n",  // the store named twice
        ] {
            XCTAssertNil(StoreCheck.manifest(bad), bad)
            XCTAssertEqual(
                StoreCheck.verify(store, manifest: bad)?.message, "the store's manifest could not be read")
        }
    }

    /// The rules-only store a person starts their own family from verifies against its own
    /// manifest line, and the two stores never pass for each other.
    func testTheRulesOnlyStoreVerifiesByItsOwnLine() throws {
        let (store, manifest) = try committed()
        let rulesOnly = [UInt8](try Data(contentsOf: Self.repo.appendingPathComponent(StoreCheck.rulesOnlyPath)))
        XCTAssertEqual(StoreCheck.rulesOnlyPath, "data/rules-only.rl")
        XCTAssertNil(StoreCheck.verify(rulesOnly, manifest: manifest, path: StoreCheck.rulesOnlyPath))
        XCTAssertEqual(
            StoreCheck.verify(store, manifest: manifest, path: StoreCheck.rulesOnlyPath)?.code, "store_not_verified")
        XCTAssertEqual(StoreCheck.verify(rulesOnly, manifest: manifest)?.code, "store_not_verified")
        let without = manifest.split(separator: "\n").filter { !$0.hasSuffix("  \(StoreCheck.rulesOnlyPath)") }
        XCTAssertEqual(
            StoreCheck.verify(rulesOnly, manifest: without.joined(separator: "\n"), path: StoreCheck.rulesOnlyPath)?
                .message,
            "the manifest does not name \(StoreCheck.rulesOnlyPath)")
    }
}
