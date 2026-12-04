import Relate
import SwiftUI

@main
struct EveryHeirApp: App {
    @StateObject private var session = FamilySession()

    var body: some Scene {
        WindowGroup {
            LandView()
                .environmentObject(session)
                // The database every @LiveQuery below reads: the verified working copy.
                .relateDatabase(session.database)
                .tint(Palette.ink)
                .preferredColorScheme(.light)
                .background(SnapshotPrivacyCover())
                .task { await session.open() }
        }
    }
}
