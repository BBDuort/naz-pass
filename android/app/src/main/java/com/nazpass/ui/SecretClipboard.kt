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
import androidx.compose.runtime.setValue
import com.nazpass.engine.SHA_256
import java.security.MessageDigest
import java.util.UUID

internal const val SECOND = 1_000L
internal const val CLIP_SECONDS = 20
private const val PRIMARY_CLIP_ITEM_INDEX = 0
private const val HASH_ALGORITHM = SHA_256
private const val ERASED_BYTE: Byte = 0

internal class SecretClipboard(context: Context) {
    val manager = context.getSystemService(ClipboardManager::class.java)
    private val handler = Handler(Looper.getMainLooper())
    private var token: String? = null
    private var digest: ByteArray? = null
    private var expires = 0L
    private val tick = Runnable { refresh() }
    var seconds by mutableIntStateOf(0)
        private set

    fun copy(value: String) {
        if (value.isEmpty()) return
        val marker = UUID.randomUUID().toString()
        val clip = ClipData.newPlainText(Ui.app, value)
        clip.description.extras = PersistableBundle().apply {
            putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)
            putString(OWNER, marker)
        }
        manager.setPrimaryClip(clip)
        digest?.fill(ERASED_BYTE)
        digest = digestOf(value)
        token = marker
        expires = SystemClock.elapsedRealtime() + CLIP_SECONDS * SECOND
        refresh()
    }

    fun refresh() {
        handler.removeCallbacks(tick)
        if (token == null) return
        val remaining = expires - SystemClock.elapsedRealtime()
        if (remaining <= 0L) clear() else {
            seconds = ((remaining + SECOND - 1) / SECOND).toInt()
            handler.postDelayed(tick, minOf(remaining, SECOND))
        }
    }

    fun clear() {
        handler.removeCallbacks(tick)
        seconds = 0
        val owned = token ?: return
        expires = 0L
        try {
            val description = manager.primaryClipDescription
            if (description == null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) manager.clearPrimaryClip()
            } else if (description.extras?.getString(OWNER) == owned) {
                val clipData = manager.primaryClip ?: return
                if (clipData.itemCount > PRIMARY_CLIP_ITEM_INDEX && clipData.description.extras?.getString(OWNER) == owned) {
                    val text = clipData.getItemAt(PRIMARY_CLIP_ITEM_INDEX).text
                    if (text != null && MessageDigest.isEqual(digest, digestOf(text.toString()))) {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) manager.clearPrimaryClip()
                        else manager.setPrimaryClip(ClipData.newPlainText("", ""))
                    }
                }
            }
        } catch (_: SecurityException) {
        } finally {
            token = null
            digest?.fill(ERASED_BYTE)
            digest = null
        }
    }

    private fun digestOf(text: String): ByteArray {
        val bytes = text.toByteArray()
        return try { MessageDigest.getInstance(HASH_ALGORITHM).digest(bytes) } finally { bytes.fill(ERASED_BYTE) }
    }

    companion object {
        private const val OWNER = "com.nazpass.clip.id"
    }
}
