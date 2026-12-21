package com.nazpass.ui

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PersistableBundle
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.SHA_256
import com.nazpass.engine.VaultSettings
import com.nazpass.engine.CLIPBOARD_CLEAR_SECONDS_RANGE
import java.security.MessageDigest
import java.util.UUID

internal const val SECOND = 1_000L
internal val CLIP_SECONDS = VaultSettings().clipboardClearSeconds
internal const val CLIPBOARD_EXPIRY_HOLD_MILLIS = 600L
internal const val EDITOR_PASSWORD_SOURCE = "editor:password"
internal const val THEME_JSON_SOURCE = "theme:json"
internal fun accountPasswordSource(id: String) = "account:$id:password"
internal fun accountUsernameSource(id: String) = "account:$id:username"
internal fun accountFieldSource(id: String, index: Int) = "account:$id:field:$index"
internal fun accountNoteSource(id: String) = "account:$id:note"
private const val PRIMARY_CLIP_ITEM_INDEX = 0
private const val ERASED_BYTE: Byte = 0

internal class SecretClipboard(context: Context) {
    val manager = context.getSystemService(ClipboardManager::class.java)
    private val handler = Handler(Looper.getMainLooper())
    private var token: String? = null
    private var digest: ByteArray? = null
    private var hasWindowFocus = false
    private var writing = false
    var activeSource by mutableStateOf<String?>(null)
        private set
    private val clipChanged = ClipboardManager.OnPrimaryClipChangedListener {
        if (!writing) checkExternalOverwrite()
    }
    var copiedAt by mutableStateOf<Long?>(null)
        private set
    private val remainingMillis get() = copiedAt?.let { it + timeoutSeconds * SECOND - SystemClock.elapsedRealtime() } ?: 0L
    val remainingFraction get() = (remainingMillis.toFloat() / (timeoutSeconds * SECOND)).coerceIn(0f, 1f)
    var timeoutSeconds by mutableIntStateOf(CLIP_SECONDS)
        private set
    private val tick = Runnable { refresh() }
    private val hideExpired = Runnable { showExpired = false }
    var seconds by mutableIntStateOf(0)
        private set
    var showExpired by mutableStateOf(false)
        private set

    init {
        manager.addPrimaryClipChangedListener(clipChanged)
    }

    fun dispose() {
        manager.removePrimaryClipChangedListener(clipChanged)
    }

    fun copy(value: String, sourceKey: String? = null) {
        if (value.isEmpty()) return
        val marker = UUID.randomUUID().toString()
        val clip = ClipData.newPlainText(Ui.app, value)
        clip.description.extras = PersistableBundle().apply {
            putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)
            putString(OWNER, marker)
        }
        writing = true
        try {
            manager.setPrimaryClip(clip)
        } finally {
            writing = false
        }
        resetExpiryDisplay()
        digest?.fill(ERASED_BYTE)
        digest = digestOf(value)
        token = marker
        activeSource = sourceKey
        copiedAt = SystemClock.elapsedRealtime()
        refresh()
    }

    fun clearSource(sourceKey: String) {
        if (activeSource == sourceKey) activeSource = null
    }

    private fun checkExternalOverwrite() {
        val owned = token ?: return
        try {
            val description = manager.primaryClipDescription
            if (description == null) {
                if (hasWindowFocus) activeSource = null
                return
            }
            if (description.extras?.getString(OWNER) != owned) activeSource = null
        } catch (_: SecurityException) {
        }
    }

    fun setWindowFocus(focused: Boolean) {
        hasWindowFocus = focused
    }

    fun configure(seconds: Int) {
        timeoutSeconds = seconds.coerceIn(CLIPBOARD_CLEAR_SECONDS_RANGE)
        refresh()
    }

    fun refresh() {
        handler.removeCallbacks(tick)
        if (token == null) return
        val remaining = remainingMillis
        if (remaining <= 0L) {
            val wasCountingDown = seconds > 0
            clear()
            if (wasCountingDown) {
                showExpired = true
                handler.postDelayed(hideExpired, CLIPBOARD_EXPIRY_HOLD_MILLIS)
            }
        } else {
            checkExternalOverwrite()
            seconds = ((remaining + SECOND - 1) / SECOND).toInt()
            handler.postDelayed(tick, minOf(remaining, SECOND))
        }
    }

    fun clear() {
        handler.removeCallbacks(tick)
        resetExpiryDisplay()
        seconds = 0
        activeSource = null
        val owned = token ?: return
        copiedAt = null
        try {
            val description = manager.primaryClipDescription
            if (description == null) {
                if (!hasWindowFocus) return
            } else if (description.extras?.getString(OWNER) == owned) {
                val clipData = manager.primaryClip ?: if (hasWindowFocus) null else return
                val text = if (clipData != null && clipData.itemCount > PRIMARY_CLIP_ITEM_INDEX) {
                    clipData.getItemAt(PRIMARY_CLIP_ITEM_INDEX).text
                } else null
                if (clipData != null && clipData.description.extras?.getString(OWNER) == owned && text != null &&
                    MessageDigest.isEqual(digest, digestOf(text.toString()))) {
                    writing = true
                    try {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) manager.clearPrimaryClip()
                        else manager.setPrimaryClip(ClipData.newPlainText("", ""))
                    } finally {
                        writing = false
                    }
                    if (manager.primaryClipDescription?.extras?.getString(OWNER) == owned) return
                }
            }
        } catch (_: SecurityException) {
            return
        }
        token = null
        digest?.fill(ERASED_BYTE)
        digest = null
    }

    private fun resetExpiryDisplay() {
        handler.removeCallbacks(hideExpired)
        showExpired = false
    }

    private fun digestOf(text: String): ByteArray {
        val bytes = text.toByteArray()
        return try { MessageDigest.getInstance(SHA_256).digest(bytes) } finally { bytes.fill(ERASED_BYTE) }
    }

    companion object {
        private const val OWNER = "com.nazpass.clip.id"
    }
}
