import BigInt

/// An exact fraction in lowest terms with a positive denominator, as Python's `Fraction`.
///
/// Shares never pass through a floating-point type. Numerators and denominators read from the
/// store arrive as base-10 strings and are parsed by ``wireInteger(_:)``, which accepts exactly
/// what the engine's `wire_int` accepts.
public struct Rational: Hashable, Comparable, Sendable, CustomStringConvertible {
    public let num: BigInt
    /// Always above zero.
    public let den: BigInt

    public enum Failure: Error, Equatable, Sendable {
        /// The text is not `-?[0-9]+` in ASCII digits.
        case notAnInteger(String)
        case zeroDenominator
    }

    /// Already in lowest terms, with `den > 0`.
    private init(reduced num: BigInt, _ den: BigInt) {
        self.num = num
        self.den = den
    }

    public init(_ num: BigInt, _ den: BigInt) throws(Failure) {
        guard den != 0 else { throw .zeroDenominator }
        self = Rational.reducing(num, den)
    }

    public init(_ num: Int, _ den: Int) throws(Failure) {
        try self.init(BigInt(num), BigInt(den))
    }

    /// A whole number.
    public init(_ value: Int) {
        self.init(reduced: BigInt(value), 1)
    }

    /// From the strings a shared statement returns, as the engine reads them.
    public init(wireNum: String, wireDen: String) throws(Failure) {
        try self.init(try Rational.wireInteger(wireNum), try Rational.wireInteger(wireDen))
    }

    private static func reducing(_ num: BigInt, _ den: BigInt) -> Rational {
        let g = num.greatestCommonDivisor(with: den)
        var n = num / g
        var d = den / g
        if d.signum() < 0 {
            n.negate()
            d.negate()
        }
        return Rational(reduced: n, d)
    }

    /// The engine's `wire_int`: an optional minus sign and one or more ASCII digits, nothing
    /// else (no plus sign, no spaces, no other scripts' digits, no separators).
    public static func wireInteger(_ text: String) throws(Failure) -> BigInt {
        var scalars = Substring(text).unicodeScalars[...]
        if scalars.first == "-" { scalars = scalars.dropFirst() }
        guard !scalars.isEmpty, scalars.allSatisfy({ (48...57).contains($0.value) }),
            let value = BigInt(text, radix: 10)
        else { throw .notAnInteger(text) }
        return value
    }

    public static let zero = Rational(0)
    public static let one = Rational(1)

    public static func + (a: Rational, b: Rational) -> Rational {
        reducing(a.num * b.den + b.num * a.den, a.den * b.den)
    }

    public static func - (a: Rational, b: Rational) -> Rational {
        reducing(a.num * b.den - b.num * a.den, a.den * b.den)
    }

    public static func * (a: Rational, b: Rational) -> Rational {
        reducing(a.num * b.num, a.den * b.den)
    }

    /// This share split `count` ways. `count` is a number of heirs, so above zero.
    public func divided(by count: Int) -> Rational {
        precondition(count > 0, "a share is split among at least one heir")
        return Rational.reducing(num, den * BigInt(count))
    }

    /// `1 / count`, a count of heirs (above zero).
    public static func reciprocal(_ count: Int) -> Rational {
        precondition(count > 0, "a share is split among at least one heir")
        return Rational(reduced: 1, BigInt(count))
    }

    public static func < (a: Rational, b: Rational) -> Bool {
        a.num * b.den < b.num * a.den
    }

    /// The engine's `_fits`: both parts at most 2^63 - 1, so Relate can store them.
    public var fitsInt64: Bool {
        num <= BigInt(Int64.max) && den <= BigInt(Int64.max)
    }

    /// Both parts as 64-bit integers, or nil when ``fitsInt64`` is false.
    public var int64Parts: (num: Int64, den: Int64)? {
        guard fitsInt64, num >= BigInt(Int64.min) else { return nil }
        return (Int64(num), Int64(den))
    }

    public var description: String { "\(num)/\(den)" }

    /// The numerator in decimal, as the engine writes it (`str(numerator)`), so callers outside
    /// the core never handle a BigInt.
    public var numText: String { num.description }
    /// The denominator in decimal, as the engine writes it.
    public var denText: String { den.description }

    /// Python's `str(wire_int(text))`: the wire integer written back in decimal.
    public static func wireText(_ text: String) throws(Failure) -> String {
        try wireInteger(text).description
    }

    /// The share as a floating-point ratio, for drawing only (the width of a block in a bar).
    /// It is never shown as a number and never fed back into a share. A ratio too large or too
    /// small for a Double, or one with a negative part, draws as 0.
    public var ratio: Double {
        guard num >= 0, den > 0 else { return 0 }
        let width = Swift.max(num.bitWidth, den.bitWidth)
        let shift = Swift.max(0, width - 900)
        let n = Double(num >> shift)
        let d = Double(den >> shift)
        guard n.isFinite, d.isFinite, d > 0 else { return 0 }
        return n / d
    }
}

extension Sequence where Element == Rational {
    public func sum() -> Rational { reduce(.zero, +) }
}
