@file:Suppress("DEPRECATION")

package com.nazpass.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.LocalSaveableStateRegistry
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.Clipboard
import androidx.compose.ui.platform.ClipboardManager
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString

private const val PRIMARY_CLIP_ITEM_INDEX = 0

private fun ClipEntry?.primaryText(): String? {
    val clipData = this?.clipData ?: return null
    return if (clipData.itemCount > PRIMARY_CLIP_ITEM_INDEX) {
        clipData.getItemAt(PRIMARY_CLIP_ITEM_INDEX).text?.toString()
    } else null
}

@Composable
internal fun PrivateContent(session: VaultSession, content: @Composable () -> Unit) {
    val epoch = session.generation
    val active = remember(session, epoch) { { session.generation == epoch && session.touch() } }
    CompositionLocalProvider(LocalSaveableStateRegistry provides null, LocalTouch provides active) {
        ClipboardWrites(active, session.clipboard::copy, content)
    }
}

@Composable
internal fun ClipboardWrites(
    allowed: () -> Boolean,
    copyText: ((String) -> Unit)? = null,
    content: @Composable () -> Unit,
) {
    val modern = LocalClipboard.current
    val legacy = LocalClipboardManager.current
    val clipboard = remember(modern, allowed, copyText) {
        object : Clipboard by modern {
            override suspend fun setClipEntry(clipEntry: ClipEntry?) {
                if (!allowed()) return
                if (copyText == null) modern.setClipEntry(clipEntry)
                else clipEntry.primaryText()?.let(copyText)
            }
        }
    }
    val clipboardManager = remember(legacy, allowed, copyText) {
        object : ClipboardManager by legacy {
            override fun setText(annotatedString: AnnotatedString) {
                if (!allowed()) return
                if (copyText == null) legacy.setText(annotatedString)
                else copyText(annotatedString.text)
            }

            override fun setClip(clipEntry: ClipEntry?) {
                if (!allowed()) return
                if (copyText == null) legacy.setClip(clipEntry)
                else clipEntry.primaryText()?.let(copyText)
            }
        }
    }
    CompositionLocalProvider(LocalClipboard provides clipboard, LocalClipboardManager provides clipboardManager, content = content)
}
