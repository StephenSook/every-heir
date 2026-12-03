package com.stephensookra.everyheir.core

/**
 * One line of descent written out step by step, as web/src/ui/path-text.ts writes it: each step
 * reads "× 1/4 of Rachel Norman Reed's 1/2", the part the heir took of the giver's running share,
 * and the line ends "1/1 × 1/2 × 1/4 = 1/8". [initial] is the first holder's share; each transfer
 * is the giver's name and the part of their estate this line took, as the engine planned it.
 */
class PathArithmetic(val initial: Rational, transfers: List<Pair<String, Rational>>) {
    /** [share] of [from]'s [of], where [of] is the giver's running share before this step. */
    data class Step(val share: Rational, val from: String, val of: Rational)

    val steps: List<Step>
    val product: Rational

    init {
        var running = initial
        steps = transfers.map { (from, share) -> Step(share, from, running).also { running *= share } }
        product = running
    }

    fun transfers(say: (Rational) -> String = Rational::toString, times: String = "×"): List<String> =
        steps.map { "$times ${say(it.share)} of ${it.from}'s ${say(it.of)}" }

    fun equation(say: (Rational) -> String = Rational::toString, times: String = "×", equals: String = "="): String =
        (listOf(initial) + steps.map { it.share }).joinToString(" $times ", transform = say) + " $equals ${say(product)}"

    companion object {
        /** "1/2 + 1/8 = 5/8": each line's product, then the owner's share as the engine reads it. */
        fun sum(
            products: List<Rational>, total: Rational, say: (Rational) -> String = Rational::toString,
            plus: String = "+", equals: String = "=",
        ): String = products.joinToString(" $plus ", transform = say) + " $equals ${say(total)}"
    }
}
