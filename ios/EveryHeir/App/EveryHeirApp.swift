import SwiftUI

@main
struct EveryHeirApp: App {
    var body: some Scene {
        WindowGroup { ShellView() }
    }
}

/// The first shell: the app name and the engine cell. The Land screen replaces it.
struct ShellView: View {
    @State private var engineLine = "Opening the engine"

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Every Heir").font(.largeTitle.bold())
            Text(engineLine)
                .font(.footnote.monospaced())
                .accessibilityIdentifier("engine-cell")
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .padding()
        .task { engineLine = await EngineVersion.line() }
    }
}
