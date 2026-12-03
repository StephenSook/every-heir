import SwiftUI
import UIKit

/// The sheet for a lawyer, on screen, with Share and Print as a PDF.
struct WorksheetView: View {
    @EnvironmentObject private var session: FamilySession
    @State private var sheet: Worksheet?
    @State private var pdf: URL?
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Space.s4) {
                if let sheet {
                    content(sheet)
                } else if let problem {
                    Text(problem).font(Typeface.body()).foregroundStyle(Palette.stop)
                } else {
                    Text("Reading the store").font(Typeface.body()).foregroundStyle(Palette.quiet)
                }
            }
            .padding(Space.gutter)
        }
        .background(Palette.paper.ignoresSafeArea())
        .navigationTitle("Worksheet")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.visible, for: .navigationBar)
        .safeAreaInset(edge: .bottom) { actions }
        .task { await load() }
    }

    private func content(_ sheet: Worksheet) -> some View {
        VStack(alignment: .leading, spacing: Space.s4) {
            VStack(alignment: .leading, spacing: Space.s1) {
                Text(sheet.place)
                    .font(Typeface.display(TypeSize.d3, relativeTo: .title2))
                    .foregroundStyle(Palette.ink)
                Text("As of \(sheet.asOf)").font(Typeface.body()).foregroundStyle(Palette.ink)
            }
            if let refusal = sheet.asOfRefusal {
                AsOfRefusalView(refusal: refusal)
            } else {
                MicroLabel(text: "Owners")
                ForEach(sheet.owners, id: \.id) { owner in ownerBlock(owner) }
                MicroLabel(text: "Facts still missing")
                if sheet.missing.isEmpty {
                    Text(Worksheet.nothingMissing).font(Typeface.body()).foregroundStyle(Palette.ink)
                } else {
                    ForEach(Array(sheet.missing.enumerated()), id: \.offset) { _, note in
                        Text(note).font(Typeface.body()).foregroundStyle(Palette.ink)
                    }
                }
                Text(Worksheet.limit).font(Typeface.body(14, relativeTo: .footnote)).foregroundStyle(Palette.quiet)
            }
            if sheet.own {
                Text(Worksheet.deeds)
                    .font(Typeface.body(14, relativeTo: .footnote))
                    .foregroundStyle(Palette.quiet)
                    .accessibilityIdentifier("deeds-line")
            }
            VStack(alignment: .leading, spacing: Space.s1) {
                Text("Made \(sheet.made) on Relate \(sheet.version)")
                Text("Store SHA-256 \(sheet.storeHash)").textSelection(.enabled)
            }
            .font(Typeface.mono())
            .foregroundStyle(Palette.quiet)
            .accessibilityElement(children: .contain)
            .accessibilityIdentifier("store-hash")
            Text(Worksheet.legal)
                .font(Typeface.body())
                .bold()
                .foregroundStyle(Palette.ink)
                .accessibilityIdentifier("legal-line")
        }
    }

    private func ownerBlock(_ owner: Worksheet.Owner) -> some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            HStack(alignment: .firstTextBaseline) {
                Text(owner.name).font(Typeface.body()).bold().foregroundStyle(Palette.ink)
                Spacer(minLength: Space.s3)
                Text(owner.share)
                    .font(Typeface.mono(TypeSize.label))
                    .foregroundStyle(Palette.ink)
                    .accessibilityLabel(owner.words)
            }
            if let status = owner.status {
                Text(status).font(Typeface.body(13)).foregroundStyle(Palette.stop)
            }
            if let sum = owner.sum {
                // The total first, as the page's lime bar: each line's share adding to the owner's.
                Text(sum)
                    .font(Typeface.mono(13))
                    .foregroundStyle(Palette.ink)
                    .padding(Space.s2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Palette.lime)
                    .accessibilityLabel(owner.spokenSum ?? sum)
                    .accessibilityIdentifier("path-sum")
            }
            ForEach(Array(owner.lines.enumerated()), id: \.offset) { index, line in
                let shown = line.arithmetic.transfers()
                let said = line.arithmetic.transfers(say: Worksheet.spoken, times: "times")
                VStack(alignment: .leading, spacing: Space.s1) {
                    if owner.lines.count > 1 {
                        Text("Line \(index + 1) of \(owner.lines.count)").font(Typeface.mono()).foregroundStyle(Palette.quiet)
                    }
                    ForEach(Array(line.steps.enumerated()), id: \.offset) { n, step in
                        stepView(step, arithmetic: shown[n], said: said[n])
                    }
                    Text(line.arithmetic.equation())
                        .font(Typeface.mono(13))
                        .foregroundStyle(Palette.ink)
                        .accessibilityLabel(line.arithmetic.equation(say: Worksheet.spoken, times: "times", equals: "equals"))
                        .accessibilityIdentifier("path-equation")
                }
            }
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("sheet-owner-\(owner.id)")
    }

    private func stepView(_ step: Worksheet.Step, arithmetic: String, said: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(step.line)
                .font(Typeface.body(14, relativeTo: .callout))
                .foregroundStyle(Palette.ink)
            Text(arithmetic)
                .font(Typeface.mono(13))
                .foregroundStyle(Palette.ink)
                .accessibilityLabel(said)
                .accessibilityIdentifier("path-step-arithmetic")
            Text(step.deathText)
                .font(Typeface.body(13, relativeTo: .footnote))
                .foregroundStyle(Palette.ink)
            if !step.readingText.isEmpty {
                Text("\u{201C}\(step.readingText)\u{201D}")
                    .font(Typeface.body(13, relativeTo: .footnote))
                    .italic()
                    .foregroundStyle(Palette.quiet)
                    .accessibilityIdentifier("reading-text")
            }
            if !step.cite.isEmpty, let url = URL(string: step.source) {
                // The section is the link's label; the system opens the source, not the app.
                Link(step.cite, destination: url)
                    .font(Typeface.mono(12))
                    .foregroundStyle(Palette.green)
                    .accessibilityHint("Opens the source")
                    .accessibilityIdentifier("cite-link")
            } else if !step.source.isEmpty {
                Text(step.source).font(Typeface.mono(11)).foregroundStyle(Palette.quiet).textSelection(.enabled)
            }
            if !step.exactText.isEmpty, step.exactText != step.readingText {
                DisclosureGroup {
                    Text(step.exactText)
                        .font(Typeface.body(13, relativeTo: .footnote))
                        .foregroundStyle(Palette.quiet)
                        .textSelection(.enabled)
                } label: {
                    Text("Text as scanned").font(Typeface.mono(12)).foregroundStyle(Palette.ink)
                }
                .tint(Palette.ink)
                .accessibilityIdentifier("exact-words")
            }
            ForEach(step.assumptions, id: \.self) { line in
                Text(line)
                    .font(Typeface.body(13, relativeTo: .footnote))
                    .foregroundStyle(Palette.ink)
                    .accessibilityIdentifier("link-assumption")
            }
        }
    }

    private var actions: some View {
        HStack(spacing: Space.s3) {
            if let pdf {
                ShareLink(item: pdf, preview: SharePreview("Every Heir worksheet")) {
                    Text("Share")
                }
                .buttonStyle(BlockButtonStyle(fill: Palette.ink))
                .accessibilityIdentifier("share-pdf")
            }
            Button("Print") { printSheet() }
                .buttonStyle(BlockButtonStyle())
                .disabled(sheet == nil)
                .accessibilityIdentifier("print-pdf")
        }
        .padding(.horizontal, Space.gutter)
        .padding(.vertical, Space.s3)
        .background(Palette.paper)
        .overlay(alignment: .top) { Rectangle().fill(Palette.ink).frame(height: 1) }
    }

    private func load() async {
        do {
            guard let made = try await session.worksheet() else { return }
            sheet = made
            pdf = try session.writePDF(made)
        } catch FamilySession.Failure.settling {
            problem = "An edit was still settling. Go back and open the worksheet again."
        } catch {
            problem = "The worksheet could not be made: \(error)"
        }
    }

    private func printSheet() {
        guard let sheet else { return }
        let info = UIPrintInfo.printInfo()
        info.outputType = .grayscale
        info.jobName = "Every Heir worksheet \(sheet.asOf)"
        let controller = UIPrintInteractionController.shared
        controller.printInfo = info
        controller.printingItem = sheet.pdf()
        controller.present(animated: true)
    }
}
