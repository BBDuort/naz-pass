package com.nazpass.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.nazpass.engine.VaultSettings

internal val tight = 4.dp
internal val gap = 8.dp
internal val inset = 12.dp
internal val gutter = 16.dp
internal val edgeWidth = 1.dp
internal val paneElevation = 2.dp
internal val touchTarget = 48.dp
internal val formWidth = 520.dp
internal val paneWidth = 320.dp
internal val tabletWidth = 720.dp
internal val maxTreeIndent = 56.dp
internal val dragIndicator = 3.dp
internal val dragScrollEdge = 36.dp
internal val dragScrollStep = 6.dp
internal const val DRAG_TINT = 0.22f
internal const val createMenuAngle = 45f
internal const val folderAngle = 180f
internal const val closedAngle = 0f
private val vaultShapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp),
)

internal val LocalPalette = staticCompositionLocalOf { Palette(null) }

internal fun Palette.scheme() = lightColorScheme(
    primary = this[Token.Accent], onPrimary = this[Token.AccentText],
    secondary = this[Token.Accent], onSecondary = this[Token.AccentText],
    tertiary = this[Token.Accent], onTertiary = this[Token.AccentText],
    primaryContainer = this[Token.SurfaceAlt], onPrimaryContainer = this[Token.Accent],
    secondaryContainer = this[Token.SurfaceAlt], onSecondaryContainer = this[Token.Text],
    tertiaryContainer = this[Token.SurfaceAlt], onTertiaryContainer = this[Token.Accent],
    background = this[Token.Background], onBackground = this[Token.Text],
    surface = this[Token.Surface], onSurface = this[Token.Text],
    surfaceVariant = this[Token.SurfaceAlt], onSurfaceVariant = this[Token.TextMuted],
    surfaceContainerLowest = this[Token.Background], surfaceContainerLow = this[Token.Surface],
    surfaceContainer = this[Token.Surface], surfaceContainerHigh = this[Token.SurfaceAlt],
    surfaceContainerHighest = this[Token.SurfaceAlt], surfaceTint = this[Token.Surface],
    surfaceBright = this[Token.SurfaceAlt], surfaceDim = this[Token.Background],
    outline = this[Token.Border], outlineVariant = this[Token.Border],
    error = this[Token.Danger], onError = this[Token.Background],
    errorContainer = this[Token.SurfaceAlt], onErrorContainer = this[Token.Danger],
    inverseSurface = this[Token.Text], inverseOnSurface = this[Token.Background],
    inversePrimary = this[Token.AccentText], scrim = this[Token.Background],
)

@Composable
internal fun VaultTheme(settings: VaultSettings? = null, content: @Composable () -> Unit) {
    val palette = remember(settings?.theme, settings?.customColors) { Palette(settings) }
    val scheme = remember(palette) { palette.scheme() }
    MaterialTheme(colorScheme = scheme, shapes = vaultShapes) {
        Box(Modifier.fillMaxSize().background(scheme.background).safeDrawingPadding().imePadding()) {
            CompositionLocalProvider(
                LocalContentColor provides scheme.onBackground,
                LocalPalette provides palette,
                content = content,
            )
        }
    }
}
