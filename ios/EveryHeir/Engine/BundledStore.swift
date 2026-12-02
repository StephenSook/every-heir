import EveryHeirCore
import Foundation

/// The committed store the app ships (data/every-heir.rl, bundled as every-heir.rl), checked
/// against the bundled data/MANIFEST.sha256 before anything opens it. Every open of the shipped
/// store goes through `verifiedURL`.
enum BundledStore {
    enum Failure: Error, Equatable {
        /// The bundle lacks the named file.
        case missing(String)
        /// The store is not the one the manifest pins; the reason says how.
        case notVerified(Reason)
    }

    /// The bundled store's location, once its SHA-256 equals the manifest's.
    static func verifiedURL(in bundle: Bundle = .main) throws -> URL {
        guard let store = bundle.url(forResource: "every-heir", withExtension: "rl") else {
            throw Failure.missing("every-heir.rl")
        }
        guard let manifest = bundle.url(forResource: "MANIFEST", withExtension: "sha256") else {
            throw Failure.missing("MANIFEST.sha256")
        }
        let text = String(decoding: try Data(contentsOf: manifest), as: UTF8.self)
        if let reason = StoreCheck.verify([UInt8](try Data(contentsOf: store)), manifest: text) {
            throw Failure.notVerified(reason)
        }
        return store
    }
}
