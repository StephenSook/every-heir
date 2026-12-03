import EveryHeirCore
import Foundation

/// The committed stores the app ships, each checked against the bundled data/MANIFEST.sha256
/// before anything opens it: data/every-heir.rl (bundled as every-heir.rl), the court families,
/// and data/rules-only.rl (bundled as rules-only.rl), the rules with no family, which a person's
/// own family is entered into. Every open of a shipped store goes through `verifiedURL`.
enum BundledStore {
    enum Failure: Error, Equatable {
        /// The bundle lacks the named file.
        case missing(String)
        /// The store is not the one the manifest pins; the reason says how.
        case notVerified(Reason)
    }

    /// A shipped store.
    enum Store: CaseIterable, Sendable {
        case court
        case rulesOnly

        /// The path the manifest names it with.
        var path: String {
            switch self {
            case .court: StoreCheck.storePath
            case .rulesOnly: StoreCheck.rulesOnlyPath
            }
        }

        /// The name the app bundle holds it under.
        var resource: String { (path as NSString).lastPathComponent }
    }

    /// The bundled store's location, once its SHA-256 equals the manifest's line for it.
    static func verifiedURL(_ store: Store = .court, in bundle: Bundle = .main) throws -> URL {
        let name = (store.resource as NSString).deletingPathExtension
        guard let url = bundle.url(forResource: name, withExtension: "rl") else {
            throw Failure.missing(store.resource)
        }
        guard let manifest = bundle.url(forResource: "MANIFEST", withExtension: "sha256") else {
            throw Failure.missing("MANIFEST.sha256")
        }
        let text = String(decoding: try Data(contentsOf: manifest), as: UTF8.self)
        if let reason = StoreCheck.verify([UInt8](try Data(contentsOf: url)), manifest: text, path: store.path) {
            throw Failure.notVerified(reason)
        }
        return url
    }
}
