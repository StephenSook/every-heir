package com.stephensookra.everyheir

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.drawText
import androidx.compose.ui.unit.dp
import com.stephensookra.everyheir.core.LandLayout
import com.stephensookra.everyheir.engine.Holding
import kotlin.math.sqrt

/**
 * What the land bar draws for a set of owners at one width (in dp): the segments, each owner's
 * pattern and the label rail, all from the core's LandLayout, which is ported from the web's
 * land-layout.ts. The bar sorts the owners as the web does, so equal shares keep the `holdings`
 * statement's order (by owner id) and get the same patterns on every client.
 */
internal class LandBarPlan(
    val bar: LandLayout.Bar?,
    val patterns: Map<String, LandLayout.Pattern>,
    val labels: List<LandLayout.Label>,
) {
    companion object {
        fun of(owners: List<Holding>, width: Double, measure: (String) -> Double): LandBarPlan {
            val rows = LandLayout.ordered(owners.map { LandLayout.Row(it.owner.id, it.share.num, it.share.den) })
            val bar = try {
                LandLayout.layout(rows, width)
            } catch (_: LandLayout.HoldingsCoverMoreThanTheTract) {
                return LandBarPlan(null, emptyMap(), emptyList())
            }
            val names = owners.associate { it.owner.id to it.owner.name }
            return LandBarPlan(bar, LandLayout.patterns(bar), LandLayout.labels(bar, names, width, measure))
        }
    }

    /**
     * The owner whose segment sits under [x] on a bar [width] wide (both in the same unit), as the
     * web's clickable bar finds it (web #82). Null for the folded block of small shares and for
     * land no owner holds: those owners are in the list.
     */
    fun owner(x: Double, width: Double): String? {
        val bar = bar ?: return null
        for ((segment, span) in bar.segments.zip(LandLayout.spans(bar, width))) {
            if (x in span) return (segment as? LandLayout.Segment.Owner)?.slice?.row?.owner
        }
        return null
    }
}

/** The five fills of the web's land.css, so a share never depends on color alone. */
internal fun DrawScope.fillLandPattern(pattern: LandLayout.Pattern, rect: Rect) {
    if (rect.width <= 0f || rect.height <= 0f) return
    clipRect(rect.left, rect.top, rect.right, rect.bottom) {
        when (pattern) {
            LandLayout.Pattern.Diagonal -> {
                // repeating-linear-gradient(45deg, forest 0 3px, green 3px 4px): a green line
                // every 4 dp, running down to the right.
                drawRect(Palette.forest, rect.topLeft, rect.size)
                val step = 4.dp.toPx() * sqrt(2f)
                var x = rect.left - rect.height
                while (x < rect.right) {
                    drawLine(Palette.green, Offset(x, rect.top), Offset(x + rect.height, rect.bottom), 1.dp.toPx())
                    x += step
                }
            }
            LandLayout.Pattern.Dots -> {
                // radial-gradient(ink 1px, transparent 1.5px) 0 0 / 6px 6px on soft.
                drawRect(Palette.soft, rect.topLeft, rect.size)
                val gap = 6.dp.toPx()
                val radius = 1.25.dp.toPx()
                var y = rect.top + gap / 2
                while (y < rect.bottom + gap / 2) {
                    var x = rect.left + gap / 2
                    while (x < rect.right + gap / 2) {
                        drawCircle(Palette.ink, radius, Offset(x, y))
                        x += gap
                    }
                    y += gap
                }
            }
            LandLayout.Pattern.Stripes -> {
                // repeating-linear-gradient(0deg, green 0 3px, paper 3px 4px), from the bottom up.
                drawRect(Palette.green, rect.topLeft, rect.size)
                val band = 1.dp.toPx()
                val step = 4.dp.toPx()
                var y = rect.bottom - step
                while (y > rect.top - band) {
                    drawRect(Palette.paper, Offset(rect.left, y), Size(rect.width, band))
                    y -= step
                }
            }
            LandLayout.Pattern.Tail -> drawRect(Palette.slate, rect.topLeft, rect.size)
            LandLayout.Pattern.Unrecorded -> drawRect(Palette.paper, rect.topLeft, rect.size)
        }
    }
}

/**
 * The land bar: one block per owner, its width the owner's share and its fill one of the web's
 * patterns, owners under 3 dp folded into one slate block, then the label rail ("J. C. Reed 5/8",
 * "5 × 1/40"). It reports its width in dp, which the plan (and so the tail and the labels)
 * depends on.
 */
@Composable
internal fun LandBar(
    plan: LandBarPlan,
    owners: Int,
    measurer: TextMeasurer,
    // Called with the owner whose segment was tapped. TalkBack reaches the same owners through the
    // owner list, as on the web, so the bar stays one element.
    open: (String) -> Unit = {},
    onWidth: (Double) -> Unit,
) {
    val density = LocalDensity.current
    Column(Modifier.fillMaxWidth()) {
        Canvas(
            Modifier.fillMaxWidth().height(48.dp).background(Palette.paper).border(1.dp, Palette.ink)
                .onSizeChanged { onWidth(with(density) { it.width.toDp().value.toDouble() }) }
                .pointerInput(plan) {
                    detectTapGestures { offset -> plan.owner(offset.x.toDouble(), size.width.toDouble())?.let(open) }
                }
                .semantics { contentDescription = "Land bar, $owners owners" }.testTag("land-bar"),
        ) {
            val bar = plan.bar ?: return@Canvas
            val line = 1.dp.toPx()
            val spans = LandLayout.spans(bar, size.width.toDouble())
            bar.segments.zip(spans).forEachIndexed { index, (segment, span) ->
                val start = span.start.toFloat()
                val end = span.endInclusive.toFloat()
                fillLandPattern(LandLayout.pattern(segment, index), Rect(start, 0f, end, size.height))
                drawRect(Palette.ink, Offset(end - line, 0f), Size(line, size.height))
            }
        }
        LandLabelRail(plan.labels, measurer)
    }
}

/**
 * The rail under the bar: each label centered on the span it names, a folded label with a
 * bracket over its span, as the web's .land-labels. Hidden from TalkBack: the owner list says
 * every owner and share.
 */
@Composable
private fun LandLabelRail(labels: List<LandLayout.Label>, measurer: TextMeasurer) {
    val height = with(LocalDensity.current) { mono.lineHeight.toDp() } + 6.dp
    Canvas(Modifier.fillMaxWidth().height(height).clearAndSetSemantics { }) {
        val half = 0.5.dp.toPx()
        for (label in labels) {
            if (label.folded) {
                val start = label.start.toFloat().dp.toPx() + half
                val end = label.end.toFloat().dp.toPx() - half
                val bracket = Path().apply {
                    moveTo(start, 2.dp.toPx())
                    lineTo(start, 6.dp.toPx())
                    lineTo(end, 6.dp.toPx())
                    lineTo(end, 2.dp.toPx())
                }
                drawPath(bracket, Palette.rule, style = Stroke(1.dp.toPx()))
            }
            val text = measurer.measure(label.text, mono)
            val center = ((label.left + label.right) / 2).toFloat().dp.toPx()
            drawText(text, Palette.ink, Offset(center - text.size.width / 2f, 6.dp.toPx()))
        }
    }
}

/** An owner's pattern as a 12 dp square with a rule border, beside the owner's name. */
@Composable
internal fun PatternSwatch(pattern: LandLayout.Pattern, modifier: Modifier = Modifier) {
    Canvas(modifier.size(12.dp).border(1.dp, Palette.rule)) {
        fillLandPattern(pattern, Rect(Offset.Zero, size))
    }
}
