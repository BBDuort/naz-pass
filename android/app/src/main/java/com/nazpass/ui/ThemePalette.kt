package com.nazpass.ui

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
    outline = darkOutline, error = darkError,
)
private val light = lightColorScheme(
    primary = lightPrimary, onPrimary = lightOnPrimary, primaryContainer = lightPrimaryContainer,
    background = lightBackground, surface = lightSurface, surfaceContainer = lightSurfaceContainer,
    surfaceContainerHigh = lightSurfaceContainerHigh, surfaceVariant = lightSurfaceVariant,
    onBackground = lightOnSurface, onSurface = lightOnSurface, onSurfaceVariant = lightOnSurfaceVariant,
    outline = lightOutline, error = lightError,
)
private val darkBackdrop = Brush.linearGradient(listOf(darkBackground, darkBackgroundEnd))
private val lightBackdrop = Brush.linearGradient(listOf(lightBackground, lightBackgroundEnd))
private val darkAction = Brush.linearGradient(listOf(darkActionStart, darkActionEnd))
private val lightAction = Brush.linearGradient(listOf(lightPrimary, lightActionEnd))

internal val LocalPrimaryGradient = staticCompositionLocalOf { lightAction }

@Composable
internal fun VaultTheme(darkMode: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    val scheme = if (darkMode) dark else light
    val backdrop = if (darkMode) darkBackdrop else lightBackdrop
    val action = if (darkMode) darkAction else lightAction
    MaterialTheme(colorScheme = scheme) {
        Box(Modifier.fillMaxSize().background(backdrop).safeDrawingPadding().imePadding()) {
            CompositionLocalProvider(
                LocalContentColor provides scheme.onBackground,
                LocalPrimaryGradient provides action,
                content = content,
            )
        }
    }
}
