package com.nazpass.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.ui.graphics.lerp
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color

private val darkPrimary = Color(0xFFE0ABFF)
private val darkPrimaryContainer = Color(0xFF693C74)
private val darkBackground = Color(0xFF201322)
private val darkSurface = Color(0xFF302034)
private val darkSurfaceContainer = Color(0xFF252037)
private val darkSurfaceContainerHigh = Color(0xFF423047)
private val darkSurfaceVariant = Color(0xFF342944)
private val darkOnSurface = Color(0xFFF2E8F4)
private val darkOnSurfaceVariant = Color(0xFFCCB9D1)
private val darkOutline = Color(0xFF96709D)
private val darkError = Color(0xFFFFADBD)
private val darkBackgroundEnd = Color(0xFF171326)
private val darkActionStart = Color(0xFFA12750)
private val darkActionEnd = Color(0xFF692C98)

private val lightPrimary = Color(0xFF275879)
private val lightOnPrimary = Color(0xFFFCF6E8)
private val lightPrimaryContainer = Color(0xFFC5D8E3)
private val lightBackground = Color(0xFFC6D1DC)
private val lightSurface = Color(0xFFE1E1DA)
private val lightSurfaceContainer = Color(0xFFDBE3E8)
private val lightSurfaceContainerHigh = Color(0xFFE0E9EF)
private val lightSurfaceVariant = Color(0xFFD2DDE4)
private val lightOnSurface = Color(0xFF1D303F)
private val lightOnSurfaceVariant = Color(0xFF43586A)
private val lightOutline = Color(0xFF5E798F)
private val lightError = Color(0xFF91314A)
private val lightBackgroundEnd = Color(0xFFD2CCC0)
private val lightActionEnd = Color(0xFF246484)

private val dark = darkColorScheme(
    primary = darkPrimary, onPrimary = darkSurface, primaryContainer = darkPrimaryContainer,
    background = darkBackground, surface = darkSurface, surfaceContainer = darkSurfaceContainer,
    surfaceContainerHigh = darkSurfaceContainerHigh, surfaceVariant = darkSurfaceVariant,
    onBackground = darkOnSurface, onSurface = darkOnSurface, onSurfaceVariant = darkOnSurfaceVariant,
    outlineVariant = Color(0xFF5C4563), tertiaryContainer = Color(0xFF493053),
    onTertiaryContainer = Color(0xFFF4DCFF), tertiary = Color(0xFFA877B6),
    surfaceContainerLowest = Color(0xFF1C1427), onPrimaryContainer = darkOnSurface,
    outline = darkOutline, error = darkError, errorContainer = Color(0xFF6B253B), onErrorContainer = Color(0xFFFFDBE4),
)
private val light = lightColorScheme(
    primary = lightPrimary, onPrimary = lightOnPrimary, primaryContainer = lightPrimaryContainer,
    background = lightBackground, surface = lightSurface, surfaceContainer = lightSurfaceContainer,
    surfaceContainerHigh = lightSurfaceContainerHigh, surfaceVariant = lightSurfaceVariant,
    onBackground = lightOnSurface, onSurface = lightOnSurface, onSurfaceVariant = lightOnSurfaceVariant,
    outlineVariant = Color(0xFF93A3AE), tertiaryContainer = Color(0xFFE7D7B8),
    onTertiaryContainer = Color(0xFF533A22), tertiary = Color(0xFF986F3C),
    surfaceContainerLowest = Color(0xFFC8D4DD), onPrimaryContainer = lightOnSurface,
    outline = lightOutline, error = lightError, errorContainer = Color(0xFFF7D7DE), onErrorContainer = Color(0xFF5B172A),
)
private const val themeDurationMillis = 280
private val lightAction = Brush.linearGradient(listOf(lightPrimary, lightActionEnd))

internal val tight = 4.dp
internal val gap = 8.dp
internal val inset = 12.dp
internal val gutter = 16.dp
internal val edgeWidth = 1.dp
internal val paneElevation = 2.dp
internal val touchTarget = 48.dp
internal val formWidth = 520.dp
private val vaultShapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp),
)

internal val LocalPrimaryGradient = staticCompositionLocalOf { lightAction }

@Composable
internal fun VaultTheme(darkMode: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    val progress = animateFloatAsState(if (darkMode) 1f else 0f, tween(themeDurationMillis), label = "theme").value
    fun blend(day: Color, night: Color) = lerp(day, night, progress)
    val base = if (darkMode) dark else light
    val scheme = base.copy(
        primary = blend(light.primary, dark.primary),
        onPrimary = blend(light.onPrimary, dark.onPrimary),
        primaryContainer = blend(light.primaryContainer, dark.primaryContainer),
        onPrimaryContainer = blend(light.onPrimaryContainer, dark.onPrimaryContainer),
        background = blend(light.background, dark.background),
        onBackground = blend(light.onBackground, dark.onBackground),
        surface = blend(light.surface, dark.surface),
        onSurface = blend(light.onSurface, dark.onSurface),
        surfaceVariant = blend(light.surfaceVariant, dark.surfaceVariant),
        onSurfaceVariant = blend(light.onSurfaceVariant, dark.onSurfaceVariant),
        surfaceContainer = blend(light.surfaceContainer, dark.surfaceContainer),
        surfaceContainerHigh = blend(light.surfaceContainerHigh, dark.surfaceContainerHigh),
        surfaceContainerHighest = blend(light.surfaceContainerHighest, dark.surfaceContainerHighest),
        surfaceContainerLow = blend(light.surfaceContainerLow, dark.surfaceContainerLow),
        surfaceContainerLowest = blend(light.surfaceContainerLowest, dark.surfaceContainerLowest),
        outline = blend(light.outline, dark.outline),
        outlineVariant = blend(light.outlineVariant, dark.outlineVariant),
        tertiary = blend(light.tertiary, dark.tertiary),
        tertiaryContainer = blend(light.tertiaryContainer, dark.tertiaryContainer),
        onTertiaryContainer = blend(light.onTertiaryContainer, dark.onTertiaryContainer),
        error = blend(light.error, dark.error),
        errorContainer = blend(light.errorContainer, dark.errorContainer),
        onErrorContainer = blend(light.onErrorContainer, dark.onErrorContainer),
        secondary = blend(light.secondary, dark.secondary),
        secondaryContainer = blend(light.secondaryContainer, dark.secondaryContainer),
        onSecondaryContainer = blend(light.onSecondaryContainer, dark.onSecondaryContainer),
    )
    val backdrop = Brush.linearGradient(listOf(scheme.background, blend(lightBackgroundEnd, darkBackgroundEnd)))
    val action = Brush.linearGradient(listOf(blend(lightPrimary, darkActionStart), blend(lightActionEnd, darkActionEnd)))
    MaterialTheme(colorScheme = scheme, shapes = vaultShapes) {
        Box(Modifier.fillMaxSize().background(backdrop).safeDrawingPadding().imePadding()) {
            CompositionLocalProvider(
                LocalContentColor provides scheme.onBackground,
                LocalPrimaryGradient provides action,
                content = content,
            )
        }
    }
}
