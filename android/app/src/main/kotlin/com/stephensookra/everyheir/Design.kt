package com.stephensookra.everyheir

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTag
import androidx.compose.ui.semantics.text
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.stephensookra.everyheir.core.Rational

internal object Palette {
    val paper = Color(0xfff4f3eb)
    val ink = Color(0xff0f1513)
    val lime = Color(0xff68f12b)
    val green = Color(0xff245535)
    /** Big blocks, and the land bar's first pattern; paper text on it is 5.75:1. */
    val forest = Color(0xff236c3c)
    val slate = Color(0xff2c3a38)
    val panel = Color(0xff1b2625)
    val soft = Color(0xffe7e9db)
    val quiet = Color(0xff4f5754)
    val quietOnPanel = Color(0xffb9c1bc)
    val rule = Color(0xff6f7a73)
    val stop = Color(0xff8a3b12)
}

private val phudu = FontFamily(Font(R.font.phudu_bold, FontWeight.Bold))
private val geist = FontFamily(Font(R.font.geist_mono_medium, FontWeight.Medium))
internal val mono = TextStyle(fontFamily = geist, fontWeight = FontWeight.Medium, fontSize = 12.sp, lineHeight = 18.sp)

@Composable
internal fun EveryHeirTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(primary = Palette.green, surface = Palette.paper, onSurface = Palette.ink),
        typography = Typography(bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 23.sp)),
        content = content,
    )
}

@Composable
internal fun Title(
    text: String, size: Int, modifier: Modifier = Modifier, color: Color = Palette.ink, caps: Boolean = false,
) {
    val semantics = if (caps) Modifier.clearAndSetSemantics {
        heading()
        this.text = AnnotatedString(text)
    } else Modifier.semantics { heading() }
    Text(
        if (caps) text.uppercase() else text, modifier.then(semantics), color = color,
        style = TextStyle(fontFamily = phudu, fontWeight = FontWeight.Bold, fontSize = size.sp, lineHeight = (size + 1).sp),
    )
}

@Composable
internal fun Label(text: String, modifier: Modifier = Modifier, color: Color = Palette.quiet, size: Int = 12) {
    Text(text, modifier, color = color, style = mono.copy(fontSize = size.sp, lineHeight = (size + 6).sp))
}

/**
 * A button. Paper with a rule is a plain secondary; [Palette.green] is a screen's one primary
 * action, as the page has it (web f5339e8). [arrow] adds "→" for a button that opens another view;
 * TalkBack reads only [text].
 */
@Composable
internal fun Action(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    fill: Color = Palette.paper,
    enabled: Boolean = true,
    arrow: Boolean = false,
) {
    val background = if (enabled) fill else Palette.soft
    val ink = if (fill == Palette.paper) Palette.ink else Palette.paper
    Box(
        modifier.heightIn(min = 48.dp).widthIn(min = 48.dp).background(background)
            .then(if (fill == Palette.paper) Modifier.border(1.dp, Palette.rule) else Modifier)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        val color = if (enabled) ink else Palette.quiet
        val style = mono.copy(fontSize = 15.sp)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(text, Modifier.weight(1f, fill = false), color = color, style = style, textAlign = TextAlign.Center)
            if (arrow) Text(" →", Modifier.clearAndSetSemantics { testTag = "action-arrow" }, color = color, style = style)
        }
    }
}

internal fun Rational.spoken(): String {
    val (top, bottom) = int64Parts ?: return "$num over $den"
    if (top < 0) return "minus ${Rational.of(num.abs(), den).spoken()}"
    val numerator = cardinal(top)
    if (bottom == 1L) return numerator
    if (bottom == 2L) return "$numerator ${if (top == 1L) "half" else "halves"}"
    val word = cardinal(bottom)
    val last = word.substringAfterLast(' ').substringAfterLast('-')
    val ordinal = when (last) {
        "one" -> "first"
        "two" -> "second"
        "three" -> "third"
        "five" -> "fifth"
        "eight" -> "eighth"
        "nine" -> "ninth"
        "twelve" -> "twelfth"
        else -> if (last.endsWith('y')) last.dropLast(1) + "ieth" else last + "th"
    }
    val denominator = word.dropLast(last.length) + ordinal
    return "$numerator $denominator${if (top == 1L) "" else "s"}"
}

private val units = listOf(
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
)
private val tens = listOf("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
private val scales = listOf("thousand", "million", "billion", "trillion", "quadrillion", "quintillion")

private fun cardinal(n: Long): String = when {
    n < 20 -> units[n.toInt()]
    n < 100 -> tens[(n / 10).toInt()] + if (n % 10 == 0L) "" else "-${cardinal(n % 10)}"
    n < 1000 -> cardinal(n / 100) + " hundred" + if (n % 100 == 0L) "" else " ${cardinal(n % 100)}"
    else -> {
        val chunks = mutableListOf<String>()
        var remaining = n
        var group = 0
        while (remaining != 0L) {
            val part = remaining % 1000
            if (part != 0L) {
                val suffix = if (group == 0) "" else " ${scales[group - 1]}"
                chunks.add(cardinal(part) + suffix)
            }
            remaining /= 1000
            group++
        }
        chunks.asReversed().joinToString(" ")
    }
}
