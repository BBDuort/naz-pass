package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import java.util.Locale
import kotlin.math.roundToInt

private const val CHANNEL_MAX = 255
private const val RGB_FORMAT = "#%02x%02x%02x"

private fun Color.hex() = String.format(Locale.ROOT, RGB_FORMAT, (red * CHANNEL_MAX).roundToInt(),
    (green * CHANNEL_MAX).roundToInt(), (blue * CHANNEL_MAX).roundToInt())

@Composable
internal fun ColorPickerSheet(token: Token, initial: String, cancel: () -> Unit, confirm: (String) -> Unit) {
    var color by remember { mutableStateOf(parseHex(initial)) }
    var hex by remember { mutableStateOf(initial) }
    val valid = hexColor.matches(hex)
    val touch = LocalTouch.current
    fun slide(value: Color) {
        if (touch()) {
            color = value
            hex = value.hex()
        }
    }
    Sheet(token.field, cancel) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(inset)) {
            Surface(Modifier.size(touchTarget), color = color, shape = MaterialTheme.shapes.small, border = panelBorder()) {}
            OutlinedTextField(hex, { value ->
                if (touch()) {
                    hex = value
                    if (hexColor.matches(value)) color = parseHex(value)
                }
            }, Modifier.weight(1f).semantics { contentDescription = Ui.hex },
                label = { Text(Ui.hex) }, textStyle = MaterialTheme.typography.bodyLarge.copy(fontFamily = FontFamily.Monospace),
                isError = !valid, singleLine = true)
        }
        Channel(Ui.red, color.red) { slide(color.copy(red = it)) }
        Channel(Ui.green, color.green) { slide(color.copy(green = it)) }
        Channel(Ui.blue, color.blue) { slide(color.copy(blue = it)) }
        Primary(Ui.useColor, valid) { confirm(color.hex()) }
    }
}

@Composable
private fun Channel(label: String, value: Float, change: (Float) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Text(label, Modifier.width(touchTarget), style = MaterialTheme.typography.labelMedium)
        Slider(value, change, Modifier.weight(1f).semantics { contentDescription = label })
        Text((value * CHANNEL_MAX).roundToInt().toString(), style = MaterialTheme.typography.labelMedium)
    }
}
