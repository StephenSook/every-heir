import SwiftUI
import UIKit

/// The design tokens of MASTER-PLAN 8.2, carried to the phone: the colors, the two typefaces
/// (Phudu for display, Geist Mono for labels and numbers, both OFL and shipped in the app), the
/// type sizes and the spacing steps. Corners are square everywhere.
enum Palette {
    /// The page.
    static let paper = Color(hex: 0xF4F3EB)
    /// Text and hairlines: 16.59:1 on paper.
    static let ink = Color(hex: 0x0F1513)
    /// The one loud color: fills only, never text on paper.
    static let lime = Color(hex: 0x68F12B)
    /// Brand text on paper: 7.78:1.
    static let green = Color(hex: 0x245535)
    /// Big blocks, and the land bar's first pattern; paper text on it is 5.75:1.
    static let forest = Color(hex: 0x236C3C)
    /// Action blocks; paper text on it is 10.66:1.
    static let slate = Color(hex: 0x2C3A38)
    /// Dark panels; paper text 13.97:1, lime 10.52:1.
    static let panel = Color(hex: 0x1B2625)
    /// A quiet fill for cards; ink on it 15.02:1.
    static let soft = Color(hex: 0xE7E9DB)
    /// Quiet text on paper: 6.68:1.
    static let quiet = Color(hex: 0x4F5754)
    /// Quiet text on panel: 8.45:1.
    static let quietOnPanel = Color(hex: 0xB9C1BC)
    /// Control borders that must be seen: 4.01:1 on paper.
    static let rule = Color(hex: 0x6F7A73)
    /// The refusal mark: 6.95:1 on paper, always with an icon and words.
    static let stop = Color(hex: 0x8A3B12)
}

enum Space {
    static let s1: CGFloat = 3
    static let s2: CGFloat = 6
    static let s3: CGFloat = 12
    static let s4: CGFloat = 18
    static let s5: CGFloat = 24
    static let s6: CGFloat = 30
    static let gutter: CGFloat = 16
    /// The smallest touch target.
    static let target: CGFloat = 44
}

enum TypeSize {
    static let micro: CGFloat = 12
    static let label: CGFloat = 15
    static let body: CGFloat = 16
    static let d1: CGFloat = 40
    static let d2: CGFloat = 30
    static let d3: CGFloat = 24
}

/// The bundled faces. Each is a variable font; the weight is set on its `wght` axis. A face
/// that failed to register falls back to the system face of the same size, and a test checks
/// that both registered.
enum Typeface {
    static let displayName = "Phudu-Light"
    static let monoName = "GeistMono-Regular"

    static func display(_ size: CGFloat, weight: CGFloat = 700, relativeTo style: UIFont.TextStyle = .largeTitle)
        -> Font
    {
        Font(scaled(uiFont(displayName, size: size, weight: weight), style))
    }

    static func mono(_ size: CGFloat = TypeSize.micro, weight: CGFloat = 500, relativeTo style: UIFont.TextStyle = .footnote)
        -> Font
    {
        Font(monoUIFont(size, weight: weight, relativeTo: style))
    }

    /// The mono face as a UIFont, scaled for Dynamic Type, for text that is measured before it
    /// is drawn (the land bar's label rail).
    static func monoUIFont(
        _ size: CGFloat = TypeSize.micro, weight: CGFloat = 500, relativeTo style: UIFont.TextStyle = .footnote
    ) -> UIFont {
        scaled(uiFont(monoName, size: size, weight: weight), style)
    }

    static func body(_ size: CGFloat = TypeSize.body, relativeTo style: UIFont.TextStyle = .body) -> Font {
        Font(scaled(UIFont.systemFont(ofSize: size), style))
    }

    /// The face at a weight on its `wght` axis, or the system face when the font is missing.
    static func uiFont(_ name: String, size: CGFloat, weight: CGFloat) -> UIFont {
        guard UIFont(name: name, size: size) != nil else { return .systemFont(ofSize: size) }
        let wght = 0x7767_6874  // 'wght'
        let variation = UIFontDescriptor.AttributeName(rawValue: kCTFontVariationAttribute as String)
        let descriptor = UIFontDescriptor(fontAttributes: [.name: name, variation: [wght: weight]])
        return UIFont(descriptor: descriptor, size: size)
    }

    private static func scaled(_ font: UIFont, _ style: UIFont.TextStyle) -> UIFont {
        UIFontMetrics(forTextStyle: style).scaledFont(for: font)
    }
}

extension Color {
    init(hex: UInt32) {
        self.init(
            .sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255, opacity: 1)
    }
}

/// A share said in words for VoiceOver: "5/8" is "five eighths". The fraction itself stays on
/// screen; this is only its accessible name.
enum FractionWords {
    static func say(num: String, den: String) -> String {
        guard let n = Int(num), let d = Int(den), d > 0 else { return "\(num) over \(den)" }
        let top = cardinal(n)
        if d == 1 { return top }
        let bottom = d == 2 ? (n == 1 ? "half" : "halves") : ordinal(d) + (n == 1 ? "" : "s")
        return "\(top) \(bottom)"
    }

    static func cardinal(_ n: Int) -> String {
        let f = NumberFormatter()
        f.locale = Locale(identifier: "en_US")
        f.numberStyle = .spellOut
        return f.string(from: NSNumber(value: n)) ?? String(n)
    }

    static func ordinal(_ n: Int) -> String {
        let word = cardinal(n)
        let irregular = [
            "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
            "nine": "ninth", "twelve": "twelfth",
        ]
        for (end, swap) in irregular where word.hasSuffix(end) {
            return String(word.dropLast(end.count)) + swap
        }
        if word.hasSuffix("y") { return String(word.dropLast()) + "ieth" }
        return word + "th"
    }
}
