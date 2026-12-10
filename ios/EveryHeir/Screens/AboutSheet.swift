import SwiftUI

/// What the app covers, where its family comes from, what happens to what you add, and the
/// privacy policy. Opened from the Land screen. Android shows the same words.
struct AboutSheet: View {
    @Environment(\.dismiss) private var dismiss

    /// The public privacy policy, also the App Store's privacy policy URL. The system opens it;
    /// the app itself sends nothing.
    static let privacyPolicy = URL(string: "https://every-heir-privacy.vercel.app/privacy")!
    static let retention = "What you add stays only on this phone. It's cleared the next time the app starts after being closed."

    /// The sheet's words, in order, each with its identifier.
    static let lines: [(id: String, text: String)] = [
        ("about-georgia", "Every Heir shows how the law splits a family's land after each death. Its court families follow Georgia law. Land in another state also works out land in Alabama, Florida, New York, North Carolina, South Carolina, Texas and Virginia, under each state's statute. Only Georgia is checked against court cases."),
        ("about-court", "It opens on a real family from a 1924 Georgia court case. You can add a relative the record left out and see every share change."),
        ("about-cleared", retention),
        ("about-export", "It leaves the phone only if you share or print the worksheet."),
        ("about-no-data", "The app collects no data. It has no account and sends nothing anywhere."),
        ("about-legal", Worksheet.disclaimer),
    ]

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Space.s4) {
                    Text("About Every Heir")
                        .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                        .foregroundStyle(Palette.ink)
                    ForEach(Self.lines, id: \.id) { line in
                        Text(line.text)
                            .font(Typeface.body())
                            .foregroundStyle(Palette.ink)
                            .accessibilityIdentifier(line.id)
                    }
                    Link("Privacy policy", destination: Self.privacyPolicy)
                        .font(Typeface.mono(TypeSize.label))
                        .foregroundStyle(Palette.green)
                        .frame(minHeight: Space.target, alignment: .leading)
                        .accessibilityHint("Opens the privacy policy")
                        .accessibilityIdentifier("privacy-link")
                }
                .padding(Space.gutter)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .background(Palette.paper.ignoresSafeArea())
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { dismiss() }
                        .font(Typeface.mono(TypeSize.label))
                        .foregroundStyle(Palette.ink)
                        .accessibilityIdentifier("close-about")
                }
            }
        }
    }
}
