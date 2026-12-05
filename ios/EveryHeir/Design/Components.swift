import EveryHeirCore
import SwiftUI

/// The engine cell: the Relate version read from the engine and whether this copy verified.
struct EngineCell: View {
    let line: String
    let verified: Bool

    var body: some View {
        Text(line)
            .font(Typeface.mono())
            .foregroundStyle(verified ? Palette.lime : Palette.quietOnPanel)
            .padding(.horizontal, Space.s3)
            .padding(.vertical, Space.s2)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Palette.panel)
            .accessibilityIdentifier("engine-cell")
            .accessibilityLabel(line.capitalized)
    }
}

/// A small mono label in capitals, quiet on paper.
struct MicroLabel: View {
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(Typeface.mono())
            .foregroundStyle(Palette.quiet)
    }
}

/// The land bar: one block per owner, its width the owner's share and its fill one of the web's
/// patterns, owners under 3 points folded into one slate block, then the label rail ("J. C. Reed
/// 5/8", "5 × 1/40"), so a share never depends on color alone. It reports its width, which the
/// plan (and so the tail and the labels) depends on.
struct LandBar: View {
    let plan: LandBarPlan
    let owners: Int
    @Binding var width: Double
    /// Called with the owner whose segment was tapped. VoiceOver reaches the same owners through
    /// the owner list, as on the web, so the bar stays one element.
    var open: (String) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Canvas { context, size in plan.draw(in: &context, size: size) }
                .frame(height: Space.target)
                .background(Palette.paper)
                .overlay(Rectangle().stroke(Palette.ink, lineWidth: 1))
                .onGeometryChange(for: Double.self) { Double($0.size.width) } action: { width = $0 }
                .contentShape(Rectangle())
                .onTapGesture(coordinateSpace: .local) { location in
                    if let owner = plan.owner(at: Double(location.x), width: width) { open(owner) }
                }
                .accessibilityElement()
                .accessibilityLabel("Land bar, \(owners) owners")
                .accessibilityIdentifier("land-bar")
            LandLabelRail(labels: plan.labels)
                .frame(height: LandBarPlan.railHeight)
        }
    }
}

/// A share as a fraction on screen, said in words to VoiceOver.
struct FractionText: View {
    let num: String
    let den: String
    var size: CGFloat = TypeSize.label

    var body: some View {
        Text("\(num)/\(den)")
            .font(Typeface.mono(size))
            .foregroundStyle(Palette.ink)
            .accessibilityLabel(FractionWords.say(num: num, den: den))
    }
}

/// The refusal mark: a square with a bar through it, in the stop color.
struct StopMark: View {
    var body: some View {
        ZStack {
            Rectangle().fill(Palette.stop)
            Rectangle().fill(Palette.paper).frame(width: 10, height: 2.5)
        }
        .frame(width: 18, height: 18)
        .accessibilityHidden(true)
    }
}

/// The notice over a family a person enters: these shares are for a death without a will.
struct WillNotice: View {
    var body: some View {
        Text(Worksheet.willNotice)
            .font(Typeface.body())
            .bold()
            .foregroundStyle(Palette.stop)
            .accessibilityIdentifier("will-notice")
    }
}

/// A court family's death the engine did not work out, as the web's StoppedDeath shows it: one card
/// per death, each refusal code once with its reason and fix from the bundled catalogue.
struct StoppedDeathView: View {
    let moment: Moment
    let refusals: Refusals?

    var body: some View {
        var seen: Set<String> = []
        let codes = (moment.refusalCodes ?? []).filter { seen.insert($0).inserted }
        VStack(alignment: .leading, spacing: Space.s2) {
            Text("\(moment.name)'s death is not worked out")
                .font(Typeface.body()).bold().foregroundStyle(Palette.stop)
            ForEach(codes, id: \.self) { code in
                let card = StopCard(catalogued: code, refusals: refusals)
                HStack(spacing: Space.s2) {
                    StopMark()
                    Text(code).font(Typeface.mono(TypeSize.label)).foregroundStyle(Palette.stop)
                }
                Text(card.reason.isEmpty ? code : card.reason).font(Typeface.body()).foregroundStyle(Palette.ink)
                if !card.fix.isEmpty {
                    Text(card.fix).font(Typeface.body()).foregroundStyle(Palette.ink)
                }
            }
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.paper)
        .overlay(Rectangle().stroke(Palette.stop, lineWidth: 2))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("stopped-death")
    }
}

/// A refusal: the code, the reason, the fix. Nothing was written.
struct StopCardView: View {
    let card: StopCard
    /// The own-family form's heading, as the web's: "Shares stopped".
    var heading: String?
    /// The edit sheet's closing line. The own-family form, like the web's, has none.
    var keptLine = true

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            if let heading {
                Text(heading).font(Typeface.body()).bold().foregroundStyle(Palette.stop)
            }
            HStack(spacing: Space.s2) {
                StopMark()
                Text(card.code).font(Typeface.mono(TypeSize.label)).foregroundStyle(Palette.stop)
            }
            Text(card.reason).font(Typeface.body()).foregroundStyle(Palette.ink)
            if !card.fix.isEmpty {
                Text(card.fix).font(Typeface.body()).foregroundStyle(Palette.ink)
            }
            if card.detail != card.reason {
                Text(card.detail).font(Typeface.body(13, relativeTo: .footnote)).foregroundStyle(Palette.quiet)
            }
            if keptLine {
                Text("Nothing was saved. The last good result stays.")
                    .font(Typeface.body(14, relativeTo: .footnote))
                    .foregroundStyle(Palette.quiet)
            }
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.paper)
        .overlay(Rectangle().stroke(Palette.stop, lineWidth: 2))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("stop-card")
    }
}

/// The square action block: slate with paper text, 44 points tall at least.
struct BlockButtonStyle: ButtonStyle {
    var fill: Color = Palette.slate
    var text: Color = Palette.paper

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Typeface.mono(TypeSize.label))
            .foregroundStyle(text)
            .padding(.horizontal, Space.s3)
            .frame(maxWidth: .infinity, minHeight: Space.target)
            .background(fill.opacity(configuration.isPressed ? 0.8 : 1))
            .contentShape(Rectangle())
            .modifier(DimmedWhenDisabled())
    }
}

/// The label of a button that opens another view, as the page marks one (web f5339e8): the words,
/// then "→", which VoiceOver does not read.
struct ArrowLabel: View {
    let title: String

    init(_ title: String) { self.title = title }

    var body: some View {
        // A space and the arrow in the label's own font, as Android draws " →".
        HStack(spacing: 0) {
            Text(title)
            Text(" →").accessibilityHidden(true)
        }
    }
}

/// The quiet control: an outlined square on paper.
struct EdgeButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Typeface.mono(TypeSize.label))
            .foregroundStyle(Palette.ink)
            .padding(.horizontal, Space.s3)
            .frame(maxWidth: .infinity, minHeight: Space.target)
            .background(configuration.isPressed ? Palette.soft : Palette.paper)
            .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
            .contentShape(Rectangle())
            .modifier(DimmedWhenDisabled())
    }
}

/// A button that cannot be pressed looks it: a button style cannot read the environment itself.
private struct DimmedWhenDisabled: ViewModifier {
    @Environment(\.isEnabled) private var enabled

    func body(content: Content) -> some View {
        content.opacity(enabled ? 1 : 0.4)
    }
}
