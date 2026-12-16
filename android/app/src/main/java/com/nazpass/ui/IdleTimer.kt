package com.nazpass.ui

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import com.nazpass.engine.VaultSettings

internal val DEFAULT_IDLE_MINUTES = VaultSettings().idleLockMinutes
internal const val MINUTE = 60L * SECOND
internal val IDLE_TIMEOUT = DEFAULT_IDLE_MINUTES * MINUTE

internal class IdleTimer(private val expired: () -> Unit) {
    private val handler = Handler(Looper.getMainLooper())
    private val timeout = Runnable { schedule() }
    private var lastActivity: Long? = null
    var minutes = DEFAULT_IDLE_MINUTES
        private set

    fun touch(): Boolean {
        if (checkDeadline()) return false
        lastActivity = SystemClock.elapsedRealtime()
        schedule()
        return true
    }

    fun configure(value: Int) {
        minutes = value
        schedule()
    }

    private fun remaining(start: Long) = start + minutes * MINUTE - SystemClock.elapsedRealtime()

    fun checkDeadline(): Boolean {
        val start = lastActivity ?: return false
        if (remaining(start) > 0L) return false
        expired()
        return true
    }

    private fun schedule() {
        handler.removeCallbacks(timeout)
        val start = lastActivity ?: return
        val delay = remaining(start)
        if (delay <= 0L) expired() else handler.postDelayed(timeout, delay)
    }

    fun stop() {
        handler.removeCallbacks(timeout)
        lastActivity = null
        minutes = DEFAULT_IDLE_MINUTES
    }
}
