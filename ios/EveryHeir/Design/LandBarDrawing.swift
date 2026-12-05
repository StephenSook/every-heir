import EveryHeirCore
import SwiftUI
import UIKit

/// What the land bar draws for a set of owners at one width: the segments, each owner's pattern
/// and the label rail, all from EveryHeirCore's LandLayout, which is ported from the web's
/// land-layout.ts. The rows come in the `holdings` statement's order (by owner id), and the
/// bar sorts them as the web does, so equal shares get the same patterns on every client.
struct LandBarPlan {
    let bar: LandLayout.Bar?
    let patterns: [String: LandLayout.Pattern]
    let labels: [LandLayout.Label]

    /// The rail's face: Geist Mono 12 at weight 500, as the web's .land-labels, scaled for
    /// Dynamic Type. Labels are measured in the face they are drawn in.
    static var railFont: UIFont { Typeface.monoUIFont(TypeSize.micro, weight: 500) }

    /// The rail: 6 points for the folded-range bracket, then one line of label text.
    static var railHeight: CGFloat { railFont.lineHeight + 6 }

    static func measure(_ text: String) -> Double {
        Double((text as NSString).size(withAttributes: [.font: railFont]).width)
    }

    init(owners: [OwnerRow], width: Double, measure: (String) -> Double = LandBarPlan.measure) {
        let rows = LandLayout.ordered(
            owners.compactMap { try? LandLayout.Row(owner: $0.owner, wireNum: $0.num, wireDen: $0.den) })
        let names = Dictionary(owners.map { ($0.owner, $0.name) }, uniquingKeysWith: { first, _ in first })
        guard rows.count == owners.count, let bar = try? LandLayout.layout(rows, width: width) else {
            self.bar = nil
            patterns = [:]
            labels = []
            return
        }
        self.bar = bar
        patterns = LandLayout.patterns(bar)
        labels = LandLayout.labels(bar, names: names, width: width, measure: measure)
    }

    /// The owner whose segment sits under `x` on a bar `width` wide, as the web's clickable bar
    /// finds it (web #82). Nil for the folded block of small shares and for land no owner holds:
    /// those owners are in the list.
    func owner(at x: Double, width: Double) -> String? {
        guard let bar else { return nil }
        for (segment, span) in zip(bar.segments, LandLayout.spans(bar, width: width)) where span.contains(x) {
            if case .owner(let slice) = segment { return slice.row.owner }
            return nil
        }
        return nil
    }

    /// The segments, each filled with its pattern and closed by a 1-point ink line on its right,
    /// as the web's `box-shadow: inset -1px 0 var(--ink)`.
    func draw(in context: inout GraphicsContext, size: CGSize) {
        guard let bar else { return }
        let spans = LandLayout.spans(bar, width: size.width)
        for (index, (segment, span)) in zip(bar.segments, spans).enumerated() {
            let rect = CGRect(x: span.lowerBound, y: 0, width: span.upperBound - span.lowerBound, height: size.height)
            LandPattern.fill(LandLayout.pattern(segment, index: index), in: rect, context: &context)
            context.fill(
                Path(CGRect(x: span.upperBound - 1, y: 0, width: 1, height: size.height)),
                with: .color(Palette.ink))
        }
    }
}

/// The five fills of the web's land.css, so a share never depends on color alone.
enum LandPattern {
    static func fill(_ pattern: LandLayout.Pattern, in rect: CGRect, context: inout GraphicsContext) {
        guard rect.width > 0, rect.height > 0 else { return }
        var inside = context
        inside.clip(to: Path(rect))
        switch pattern {
        case .diagonal:
            // repeating-linear-gradient(45deg, forest 0 3px, green 3px 4px): a green line every
            // 4 points, running down to the right.
            inside.fill(Path(rect), with: .color(Palette.forest))
            var lines = Path()
            let step = 4 * 2.0.squareRoot()
            var x = rect.minX - rect.height
            while x < rect.maxX {
                lines.move(to: CGPoint(x: x, y: rect.minY))
                lines.addLine(to: CGPoint(x: x + rect.height, y: rect.maxY))
                x += step
            }
            inside.stroke(lines, with: .color(Palette.green), lineWidth: 1)
        case .dots:
            // radial-gradient(ink 1px, transparent 1.5px) 0 0 / 6px 6px on soft.
            inside.fill(Path(rect), with: .color(Palette.soft))
            var dots = Path()
            var y = rect.minY + 3
            while y < rect.maxY + 3 {
                var x = rect.minX + 3
                while x < rect.maxX + 3 {
                    dots.addEllipse(in: CGRect(x: x - 1.25, y: y - 1.25, width: 2.5, height: 2.5))
                    x += 6
                }
                y += 6
            }
            inside.fill(dots, with: .color(Palette.ink))
        case .stripes:
            // repeating-linear-gradient(0deg, green 0 3px, paper 3px 4px), from the bottom up.
            inside.fill(Path(rect), with: .color(Palette.green))
            var bands = Path()
            var y = rect.maxY - 4
            while y > rect.minY - 1 {
                bands.addRect(CGRect(x: rect.minX, y: y, width: rect.width, height: 1))
                y -= 4
            }
            inside.fill(bands, with: .color(Palette.paper))
        case .tail:
            inside.fill(Path(rect), with: .color(Palette.slate))
        case .unrecorded:
            inside.fill(Path(rect), with: .color(Palette.paper))
        }
    }
}

/// The rail under the bar: each label centered on the span it names, a folded label with a
/// bracket over its span, as the web's .land-labels. Hidden from VoiceOver: the owner list
/// says every owner and share.
struct LandLabelRail: View {
    let labels: [LandLayout.Label]

    var body: some View {
        Canvas { context, _ in
            let font = LandBarPlan.railFont
            for label in labels {
                if label.folded {
                    var bracket = Path()
                    bracket.move(to: CGPoint(x: label.start + 0.5, y: 2))
                    bracket.addLine(to: CGPoint(x: label.start + 0.5, y: 6))
                    bracket.addLine(to: CGPoint(x: label.end - 0.5, y: 6))
                    bracket.addLine(to: CGPoint(x: label.end - 0.5, y: 2))
                    context.stroke(bracket, with: .color(Palette.rule), lineWidth: 1)
                }
                let text = Text(label.text).font(Font(font)).foregroundColor(Palette.ink)
                context.draw(
                    text, at: CGPoint(x: (label.left + label.right) / 2, y: 6 + font.lineHeight / 2),
                    anchor: .center)
            }
        }
        .accessibilityHidden(true)
    }
}

/// An owner's pattern as a 12-point square with a rule border, beside the owner's name.
struct PatternSwatch: View {
    let pattern: LandLayout.Pattern

    var body: some View {
        Canvas { context, size in
            LandPattern.fill(pattern, in: CGRect(origin: .zero, size: size), context: &context)
        }
        .frame(width: 12, height: 12)
        .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
        .accessibilityHidden(true)
        .accessibilityIdentifier("swatch-\(pattern.rawValue)")
    }
}
