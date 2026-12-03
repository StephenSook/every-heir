/// One line of descent written out step by step, as web/src/ui/path-text.ts writes it: each step
/// reads "× 1/4 of Rachel Norman Reed's 1/2", the part the heir took of the giver's running share,
/// and the line ends "1/1 × 1/2 × 1/4 = 1/8". `initial` is the first holder's share; each transfer
/// is the giver's name and the part of their estate this line took, as the engine planned it.
public struct PathArithmetic: Equatable, Sendable {
    /// `share` of `from`'s `of`, where `of` is the giver's running share before this step.
    public struct Step: Equatable, Sendable {
        public let share: Rational
        public let from: String
        public let of: Rational
    }

    public let initial: Rational
    public let steps: [Step]
    public let product: Rational

    public init(initial: Rational, transfers: [(from: String, share: Rational)]) {
        var running = initial
        var steps: [Step] = []
        for (from, share) in transfers {
            steps.append(Step(share: share, from: from, of: running))
            running = running * share
        }
        self.initial = initial
        self.steps = steps
        product = running
    }

    public func transfers(say: (Rational) -> String = { $0.description }, times: String = "×") -> [String] {
        steps.map { "\(times) \(say($0.share)) of \($0.from)'s \(say($0.of))" }
    }

    public func equation(
        say: (Rational) -> String = { $0.description }, times: String = "×", equals: String = "="
    ) -> String {
        ([initial] + steps.map(\.share)).map(say).joined(separator: " \(times) ") + " \(equals) \(say(product))"
    }

    /// "1/2 + 1/8 = 5/8": each line's product, then the owner's share as the engine reads it.
    public static func sum(
        _ products: [Rational], total: Rational, say: (Rational) -> String = { $0.description },
        plus: String = "+", equals: String = "="
    ) -> String {
        products.map(say).joined(separator: " \(plus) ") + " \(equals) \(say(total))"
    }
}
