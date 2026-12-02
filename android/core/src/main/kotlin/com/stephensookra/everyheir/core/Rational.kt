package com.stephensookra.everyheir.core

import java.math.BigInteger

/** An exact fraction in lowest terms with a positive denominator. */
class Rational private constructor(val num: BigInteger, val den: BigInteger) : Comparable<Rational> {
    sealed class Failure(message: String) : IllegalArgumentException(message) {
        class NotAnInteger(val text: String) : Failure("invalid wire integer: ${Edit.repr(text)}")
        class ZeroDenominator : Failure("zero denominator")
    }

    val numText: String get() = num.toString()
    val denText: String get() = den.toString()

    // The engine checks the upper bound on both parts. Conversion also checks the lower bound.
    val fitsInt64: Boolean get() = num <= maxInt64 && den <= maxInt64
    val int64Parts: Pair<Long, Long>?
        get() = if (fitsInt64 && num >= minInt64) num.toLong() to den.toLong() else null

    operator fun plus(other: Rational): Rational = of(num * other.den + other.num * den, den * other.den)
    operator fun minus(other: Rational): Rational = of(num * other.den - other.num * den, den * other.den)
    operator fun times(other: Rational): Rational = of(num * other.num, den * other.den)

    fun dividedBy(count: Int): Rational {
        require(count > 0)
        return of(num, den * count.toBigInteger())
    }

    override fun compareTo(other: Rational): Int = (num * other.den).compareTo(other.num * den)
    override fun equals(other: Any?): Boolean = other is Rational && num == other.num && den == other.den
    override fun hashCode(): Int = 31 * num.hashCode() + den.hashCode()
    override fun toString(): String = "$num/$den"

    companion object {
        private val maxInt64 = Long.MAX_VALUE.toBigInteger()
        private val minInt64 = Long.MIN_VALUE.toBigInteger()
        val zero = Rational(BigInteger.ZERO, BigInteger.ONE)
        val one = Rational(BigInteger.ONE, BigInteger.ONE)

        fun of(num: BigInteger, den: BigInteger): Rational {
            if (den.signum() == 0) throw Failure.ZeroDenominator()
            val divisor = num.gcd(den).let { if (den.signum() < 0) -it else it }
            return Rational(num / divisor, den / divisor)
        }

        fun of(num: Long, den: Long): Rational = of(num.toBigInteger(), den.toBigInteger())

        fun fromWire(num: String, den: String): Rational = of(wireInteger(num), wireInteger(den))

        fun reciprocal(count: Int): Rational {
            require(count > 0)
            return Rational(BigInteger.ONE, count.toBigInteger())
        }

        /** The wire form permits an optional minus and ASCII digits only. */
        fun wireInteger(text: String): BigInteger {
            val digits = text.removePrefix("-")
            if (digits.isEmpty() || digits.any { it !in '0'..'9' }) throw Failure.NotAnInteger(text)
            return BigInteger(text)
        }

        fun wireText(text: String): String = wireInteger(text).toString()
    }
}
