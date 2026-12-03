package com.stephensookra.everyheir.core

import java.math.BigInteger
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/**
 * The land bar's layout and its label rail, ported from web/src/ui/land-layout.ts so the three
 * clients draw the same segments, the same patterns and the same labels for the same rows.
 * Shares stay integers over one common denominator; only the final position on screen is a
 * floating-point number.
 */
object LandLayout {
    /** One owner's share of the tract. */
    data class Row(val owner: String, val num: BigInteger, val den: BigInteger)

    data class Slice(val row: Row, val weight: BigInteger)

    sealed class Segment {
        abstract val weight: BigInteger
        /** The rows this segment draws, in order. */
        abstract val rows: List<Row>

        /** An owner wide enough to draw alone. */
        data class Owner(val slice: Slice) : Segment() {
            override val weight get() = slice.weight
            override val rows get() = listOf(slice.row)
        }

        /** Every owner narrower than 3 dp, drawn as one block. */
        data class Tail(override val weight: BigInteger, val members: List<Slice>) : Segment() {
            override val rows get() = members.map { it.row }
        }

        /** Land no owner holds on this date. */
        data class Unrecorded(override val weight: BigInteger) : Segment() {
            override val rows get() = emptyList<Row>()
        }
    }

    /** The fill a segment and its owners' swatches share, as the web's data-pattern values. */
    enum class Pattern(val key: String) { Diagonal("0"), Dots("1"), Stripes("2"), Tail("tail"), Unrecorded("unrecorded") }

    data class Bar(val denominator: BigInteger, val segments: List<Segment>)

    /**
     * One label on the rail under the bar. [start] and [end] are the span it names on the bar,
     * [left] and [right] where its text sits; a folded label names several narrow segments.
     */
    data class Label(
        val start: Double,
        val end: Double,
        val left: Double,
        val right: Double,
        val text: String,
        val folded: Boolean,
        val owners: List<String>,
    )

    class HoldingsCoverMoreThanTheTract : IllegalArgumentException("Holdings cover more than the tract.")

    private val ownerPatterns = listOf(Pattern.Diagonal, Pattern.Dots, Pattern.Stripes)
    private val billion = BigInteger.valueOf(1_000_000_000)

    /** Owners from the largest share down. Equal shares keep their order. */
    fun ordered(rows: List<Row>): List<Row> = rows.sortedWith { a, b -> (b.num * a.den - a.num * b.den).signum() }

    fun pattern(segment: Segment, index: Int): Pattern = when (segment) {
        is Segment.Owner -> ownerPatterns[index % ownerPatterns.size]
        is Segment.Tail -> Pattern.Tail
        is Segment.Unrecorded -> Pattern.Unrecorded
    }

    /** Each owner's pattern, an owner in the tail taking the tail's. */
    fun patterns(bar: Bar): Map<String, Pattern> = buildMap {
        bar.segments.forEachIndexed { index, segment ->
            for (row in segment.rows) put(row.owner, pattern(segment, index))
        }
    }

    /** Where a weight ends on a bar [width] wide, as the web's scaleLandWeight. */
    fun scale(weight: BigInteger, denominator: BigInteger, width: Double): Double =
        (weight * billion / denominator).toDouble() * width / 1_000_000_000

    /** Where each segment starts and ends on a bar [width] wide, in segment order. The last ends at [width]. */
    fun spans(bar: Bar, width: Double): List<ClosedFloatingPointRange<Double>> {
        var offset = BigInteger.ZERO
        return bar.segments.map { segment ->
            val start = scale(offset, bar.denominator, width)
            offset += segment.weight
            start..scale(offset, bar.denominator, width)
        }
    }

    fun layout(rows: List<Row>, width: Double): Bar {
        val denominator = rows.fold(BigInteger.ONE) { lcd, row -> lcd / lcd.gcd(row.den) * row.den }
        val segments = mutableListOf<Segment>()
        val members = mutableListOf<Slice>()
        // The width in units of 1/1024 dp, so the 3-dp test needs no rounded share.
        val widthUnits = BigInteger.valueOf(Math.round(width * 1024))
        var unrecorded = denominator
        var tailWeight = BigInteger.ZERO
        val cutoff = BigInteger.valueOf(3072) * denominator
        for (row in rows) {
            val weight = row.num * (denominator / row.den)
            unrecorded -= weight
            if (widthUnits.signum() > 0 && weight * widthUnits < cutoff) {
                members += Slice(row, weight)
                tailWeight += weight
            } else {
                segments += Segment.Owner(Slice(row, weight))
            }
        }
        if (members.isNotEmpty()) segments += Segment.Tail(tailWeight, members)
        if (unrecorded.signum() > 0) segments += Segment.Unrecorded(unrecorded)
        if (unrecorded.signum() < 0) throw HoldingsCoverMoreThanTheTract()
        return Bar(denominator, segments)
    }

    private data class Draft(
        val start: Double,
        var end: Double,
        val rows: MutableList<Row>,
        val text: String = "",
        val size: Double = 0.0,
        val folded: Boolean = false,
    )

    /**
     * The labels for a bar [width] wide, as the web's planLandLabels: each segment wide enough
     * gets its owner's name and fraction, or the fraction alone; neighbouring narrow segments
     * fold into one label ("5 × 1/40" when their shares are equal, "N small shares" if not).
     * No two labels overlap and none passes the end. Empty when even folding can't fit.
     */
    fun labels(bar: Bar, names: Map<String, String>, width: Double, measure: (String) -> Double): List<Label> {
        if (width <= 0) return emptyList()
        fun sizeOf(text: String) = ceil(measure(text)) + 8
        fun fraction(row: Row) = "${row.num}/${row.den}"
        fun fold(run: Draft): Draft {
            val first = run.rows.first()
            val count = run.rows.size
            val countText = "$count small ${if (count == 1) "share" else "shares"}"
            val equal = run.rows.all { it.num * first.den == first.num * it.den }
            var text = if (equal) (if (count == 1) fraction(first) else "$count × ${fraction(first)}") else countText
            if (sizeOf(text) > width) text = countText
            return Draft(run.start, run.end, run.rows, text, sizeOf(text), folded = true)
        }

        val drafts = mutableListOf<Draft>()
        var narrow: Draft? = null
        var offset = BigInteger.ZERO
        for (segment in bar.segments) {
            val start = scale(offset, bar.denominator, width)
            offset += segment.weight
            val end = scale(offset, bar.denominator, width)
            if (segment is Segment.Unrecorded) continue
            val rows = segment.rows
            if (segment is Segment.Owner) {
                val row = segment.slice.row
                val share = fraction(row)
                val full = "${names[row.owner] ?: row.owner} $share"
                val text = if (sizeOf(full) <= end - start) full else share
                val size = sizeOf(text)
                if (size <= end - start) {
                    narrow?.let { drafts += fold(it) }
                    narrow = null
                    drafts += Draft(start, end, rows.toMutableList(), text, size)
                    continue
                }
            }
            val run = narrow ?: Draft(start, end, mutableListOf()).also { narrow = it }
            run.end = end
            run.rows += rows
        }
        narrow?.let { drafts += fold(it) }

        var remaining = drafts.sumOf { it.size }
        // A crowded rail can borrow room from the next segment or fold more neighbours.
        while (remaining > width && drafts.size > 1) {
            val last = drafts.removeAt(drafts.lastIndex)
            val before = drafts.removeAt(drafts.lastIndex)
            val merged = fold(Draft(before.start, last.end, (before.rows + last.rows).toMutableList()))
            drafts += merged
            remaining += merged.size - last.size - before.size
        }
        if (remaining > width) return emptyList()

        var right = 0.0
        return drafts.map { draft ->
            val left = max(right, min((draft.start + draft.end - draft.size) / 2, width - remaining))
            right = left + draft.size
            remaining -= draft.size
            Label(draft.start, draft.end, left, right, draft.text, draft.folded, draft.rows.map { it.owner })
        }
    }
}
