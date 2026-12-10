import EveryHeirCore
import SwiftUI

/// Search the law by its own words, as the web page's "Search the law" does: the quotes in the
/// rule book that match, each with the deaths its rule covers, why the engine does not settle under
/// it if it doesn't, its section and its source. Opened from the land screen.
struct LawSearchSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var words = ""
    @State private var pending = false
    @State private var result: LawSearch.Result?
    @State private var failed = false
    /// The shipped rules-only store's rules and quotes, read on the first search.
    @State private var library: LawSearch.Library?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Space.s4) {
                    Text("Search the law")
                        .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                        .foregroundStyle(Palette.ink)
                        .accessibilityAddTraits(.isHeader)
                    VStack(alignment: .leading, spacing: Space.s1) {
                        Text("Words").font(Typeface.mono(TypeSize.label)).foregroundStyle(Palette.ink)
                        TextField("Words", text: $words)
                            .font(Typeface.body())
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .submitLabel(.search)
                            .onSubmit { Task { await search() } }
                            .padding(Space.s2)
                            .frame(minHeight: Space.target)
                            .overlay(Rectangle().stroke(Palette.ink, lineWidth: 1))
                            .accessibilityIdentifier("law-words")
                    }
                    Button(pending ? "Searching" : "Search") { Task { await search() } }
                        .buttonStyle(EdgeButtonStyle())
                        .disabled(pending)
                        .accessibilityIdentifier("law-search")
                    if let result {
                        Text(LawSearch.status(sent: result.sent, count: result.found.count))
                            .font(Typeface.body())
                            .foregroundStyle(Palette.ink)
                            .accessibilityIdentifier("law-status")
                    }
                    if failed {
                        Text("The search did not run.")
                            .font(Typeface.body())
                            .foregroundStyle(Palette.stop)
                            .accessibilityIdentifier("law-status")
                    }
                    ForEach(result?.found ?? []) { match in
                        LawMatchView(match: match)
                    }
                    Text(Worksheet.searchLegal)
                        .font(Typeface.body(14, relativeTo: .footnote))
                        .foregroundStyle(Palette.quiet)
                        .accessibilityIdentifier("law-legal-line")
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
                        .accessibilityIdentifier("close-law-search")
                }
            }
        }
    }

    private func search() async {
        guard !pending else { return }
        pending = true
        defer { pending = false }
        do {
            let law: LawSearch.Library
            if let library {
                law = library
            } else {
                law = try await LawSearch.Library.shipped()
                library = law
            }
            result = try await law.search(words)
            failed = false
        } catch {
            result = nil
            failed = true
        }
    }
}

/// One match: the deaths its rule covers, its section as a link to the source, and its words.
private struct LawMatchView: View {
    let match: LawSearch.Match

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            Text(match.covers)
                .font(Typeface.mono(TypeSize.label))
                .foregroundStyle(match.unused == nil ? Palette.ink : Palette.stop)
                .accessibilityIdentifier("law-covers")
            if let url = URL(string: match.source) {
                // The section is the link's label; the system opens the source, not the app.
                Link(match.cite, destination: url)
                    .font(Typeface.mono(TypeSize.label))
                    .foregroundStyle(Palette.green)
                    .frame(minHeight: Space.target, alignment: .leading)
                    .accessibilityHint("Opens the source")
                    .accessibilityIdentifier("law-cite")
            } else {
                Text(match.cite).font(Typeface.mono(TypeSize.label)).foregroundStyle(Palette.ink)
            }
            Text(match.text)
                .font(Typeface.body())
                .foregroundStyle(Palette.ink)
                .textSelection(.enabled)
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(Rectangle().stroke(Palette.quiet, lineWidth: 1))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("law-match")
    }
}
