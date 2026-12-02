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

/// The land bar: one lime block per owner, its width the owner's share, with a panel line
/// between blocks.
struct LandBar: View {
    let owners: [OwnerRow]

    var body: some View {
        GeometryReader { geo in
            HStack(spacing: 0) {
                ForEach(Array(owners.enumerated()), id: \.element.owner) { index, owner in
                    Rectangle()
                        .fill(Palette.lime)
                        .frame(width: max(0, geo.size.width * ratio(owner)))
                        .overlay(alignment: .leading) {
                            if index > 0 { Rectangle().fill(Palette.panel).frame(width: 1.5) }
                        }
                }
                Spacer(minLength: 0)
            }
        }
        .frame(height: Space.target)
        .background(Palette.soft)
        .overlay(Rectangle().stroke(Palette.ink, lineWidth: 1))
        .accessibilityElement()
        .accessibilityLabel("Land bar, \(owners.count) owners")
        .accessibilityIdentifier("land-bar")
    }

    private func ratio(_ owner: OwnerRow) -> CGFloat {
        CGFloat((try? Rational(wireNum: owner.num, wireDen: owner.den))?.ratio ?? 0)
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
