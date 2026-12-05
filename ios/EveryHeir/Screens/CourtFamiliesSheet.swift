import SwiftUI

/// The nine court families, in the web page's order. Choosing one shows it on the land screen.
struct CourtFamiliesSheet: View {
    @EnvironmentObject private var session: FamilySession
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Space.s3) {
                    Text("Court families")
                        .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                        .foregroundStyle(Palette.ink)
                        .accessibilityAddTraits(.isHeader)
                    Text("Families from Georgia court cases. Each shows its land after each death the case records.")
                        .font(Typeface.body())
                        .foregroundStyle(Palette.quiet)
                    ForEach(FamilySession.courtFamilies, id: \.id) { family in
                        Button {
                            dismiss()
                            Task { await session.openCourt(family.id) }
                        } label: {
                            ArrowLabel(family.title)
                        }
                        .buttonStyle(EdgeButtonStyle())
                        .disabled(session.busy)
                        .accessibilityLabel(family.title)
                        .accessibilityIdentifier("court-family-\(family.id)")
                    }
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
                        .accessibilityIdentifier("close-court-families")
                }
            }
        }
    }
}
