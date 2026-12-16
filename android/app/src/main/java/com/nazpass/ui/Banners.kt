package com.nazpass.ui

import androidx.compose.animation.*
import androidx.compose.animation.core.withInfiniteAnimationFrameMillis
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.progressSemantics
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

private val countdownHeight = 7.dp

@Composable
internal fun SessionBanners(session: VaultSession) {
    val notice = session.notice
    val paused = session.savePaused && session.vault?.settings?.autoSave == true
    Banner(notice != null) {
        var previous by remember { mutableStateOf(notice) }
        SideEffect { if (notice != null) previous = notice }
        (notice ?: previous)?.let { NoticeBanner(it, paused) }
    }
    val clipboard = session.clipboard
    Banner(clipboard.seconds > 0 || clipboard.showExpired) { ClipboardCountdown(clipboard) }
}

@Composable
private fun Banner(visible: Boolean, content: @Composable () -> Unit) {
    val offset = with(LocalDensity.current) { bannerOffset.roundToPx() }
    AnimatedVisibility(visible,
        enter = slideInVertically(motion(BANNER_MS)) { offset } + fadeIn(motion(BANNER_MS)),
        exit = slideOutVertically(motion(BANNER_MS)) { offset } + fadeOut(motion(BANNER_MS)),
    ) { content() }
}

@Composable
private fun NoticeBanner(notice: SessionNotice, paused: Boolean) {
    val colors = MaterialTheme.colorScheme
    val palette = LocalPalette.current
    val (content, icon) = when (notice.severity) {
        NoticeSeverity.Info -> colors.onSurface to Icons.Outlined.Info
        NoticeSeverity.Warning -> palette[Token.Warning] to Icons.Outlined.WarningAmber
        NoticeSeverity.Error -> palette[Token.Danger] to Icons.Outlined.ErrorOutline
        NoticeSeverity.Success -> palette[Token.Success] to Icons.Outlined.CheckCircle
    }
    Surface(Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite },
        shape = MaterialTheme.shapes.small, border = panelBorder(), color = colors.surface, contentColor = content) {
        Row(Modifier.padding(inset), horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, notice.severity.name)
            Column(verticalArrangement = Arrangement.spacedBy(tight)) {
                Text(notice.message, style = MaterialTheme.typography.bodyMedium)
                if (paused) Text(Ui.pausedHint, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun ClipboardCountdown(clipboard: SecretClipboard) {
    Surface(shape = MaterialTheme.shapes.small, border = panelBorder()) {
        Column(Modifier.fillMaxWidth().padding(horizontal = inset, vertical = gap)) {
            Row(horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.Timer, null)
                Text(Ui.expires(clipboard.seconds), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                if (clipboard.seconds > 0) Action(Ui.clear, act = clipboard::clear)
            }
            CountdownBar(clipboard)
        }
    }
}

@Composable
private fun CountdownBar(clipboard: SecretClipboard) {
    val seconds = clipboard.seconds
    val ratio = seconds.toFloat() / clipboard.timeoutSeconds
    var progress by remember(clipboard) { mutableFloatStateOf(clipboard.remainingFraction) }
    LaunchedEffect(clipboard, seconds > 0, clipboard.timeoutSeconds, clipboard.copiedAt) {
        progress = clipboard.remainingFraction
        while (progress > 0f) withInfiniteAnimationFrameMillis { progress = clipboard.remainingFraction }
    }
    PillBar(Modifier.height(countdownHeight).progressSemantics(ratio), MaterialTheme.colorScheme.primary) { progress }
}
