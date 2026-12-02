// swift-tools-version:6.0
// The phone engine's settle logic, ported from src/everyheir/engine.py, with exact fractions.
// It reads no store and runs no Cypher: the app passes in the rows the shared statements return.
import PackageDescription

let package = Package(
    name: "EveryHeirCore",
    platforms: [.iOS(.v16), .macOS(.v13)],
    products: [.library(name: "EveryHeirCore", targets: ["EveryHeirCore"])],
    dependencies: [
        // MIT. Pinned to one release; docs/mobile.md records it.
        .package(url: "https://github.com/attaswift/BigInt", exact: "6.0.1")
    ],
    targets: [
        .target(name: "EveryHeirCore", dependencies: [.product(name: "BigInt", package: "BigInt")]),
        .testTarget(
            name: "EveryHeirCoreTests", dependencies: ["EveryHeirCore"],
            path: "Tests/EveryHeirCoreTests"),
    ]
)
