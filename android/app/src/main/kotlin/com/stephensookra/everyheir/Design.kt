package com.stephensookra.everyheir

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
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
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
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
    val forest = Color(0xff236c3c)
    val slate = Color(0xff2c3a38)
    val panel = Color(0xff1b2625)
    val soft = Color(0xffe7e9db)
    val quiet = Color(0xff4f5754)
    val rule = Color(0xff6f7a73)
    val stop = Color(0xff8a3b12)
}

private val phudu = FontFamily(Font(R.font.phudu_bold, FontWeight.Bold))
private val geist = FontFamily(Font(R.font.geist_mono_medium, FontWeight.Medium))
internal val mono = TextStyle(fontFamily = geist, fontWeight = FontWeight.Medium, fontSize = 13.sp, lineHeight = 19.sp)

@Composable
internal fun EveryHeirTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(primary = Palette.green, surface = Palette.paper, onSurface = Palette.ink),
        typography = Typography(bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 23.sp)),
        content = content,
    )
}

@Composable
internal fun Title(text: String, size: Int, modifier: Modifier = Modifier) {
    Text(
        text, modifier.semantics { heading() }, color = Palette.ink,
        style = TextStyle(fontFamily = phudu, fontWeight = FontWeight.Bold, fontSize = size.sp, lineHeight = (size + 1).sp),
    )
}

@Composable
internal fun Label(text: String, modifier: Modifier = Modifier, color: Color = Palette.green) {
    Text(text, modifier, color = color, style = mono)
}

@Composable
internal fun Action(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    fill: Color = Palette.paper,
    enabled: Boolean = true,
) {
    val background = if (enabled) fill else Palette.soft
    val ink = if (background == Palette.slate || background == Palette.panel) Palette.paper else Palette.ink
    Box(
        modifier.heightIn(min = 48.dp).widthIn(min = 48.dp).background(background).border(1.dp, Palette.rule)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(horizontal = 10.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, color = if (enabled) ink else Palette.quiet, style = mono, textAlign = TextAlign.Center)
    }
}

internal fun Rational.spoken(): String = "$num out of $den"
