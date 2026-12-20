package com.nazpass.autofill

import android.app.assist.AssistStructure.ViewNode
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.service.autofill.SaveRequest
import com.nazpass.ui.ERASED
import com.nazpass.ui.MINUTE
import java.util.UUID

internal const val SAVE_TOKEN = "com.nazpass.autofill.SAVE_TOKEN"
internal const val HANDOFF_TIMEOUT = MINUTE

internal class Submission(val target: String, val identifier: CharArray, val password: CharArray) {
    fun clear() {
        identifier.fill(ERASED)
        password.fill(ERASED)
    }
}

private fun ViewNode.submittedText() = autofillValue?.takeIf { it.isText }?.textValue

private fun CharSequence.buffer() = CharArray(length) { get(it) }

internal fun SaveRequest.submission(ownPackage: String): Submission? {
    var origin: String? = null
    var requester: String? = null
    var identifier: CharSequence? = null
    var password: CharSequence? = null
    for (context in fillContexts) {
        val nodes = mutableMapOf<Credential, ViewNode>()
        val form = context.structure.fillForm(ownPackage, submitted = nodes) ?: return null
        if (!form.saveAllowed || form.target == null) return null
        if (origin != null && (origin != form.target || requester != form.requester)) return null
        origin = form.target
        requester = form.requester
        nodes[Credential.Identifier]?.submittedText()?.let { identifier = it }
        password = nodes[Credential.Password]?.submittedText()
    }
    if (password.isNullOrEmpty()) return null
    return Submission(origin ?: return null, identifier?.buffer() ?: charArrayOf(), password.buffer())
}

internal object SaveHandoff {
    private class Pending(val token: String, val submission: Submission, val deadline: Long)

    private val handler = Handler(Looper.getMainLooper())
    private var pending: Pending? = null
    private val timeout = Runnable { clear() }

    private fun clear() {
        handler.removeCallbacks(timeout)
        pending?.submission?.clear()
        pending = null
    }

    fun offer(submission: Submission): String {
        clear()
        val token = UUID.randomUUID().toString()
        pending = Pending(token, submission, SystemClock.elapsedRealtime() + HANDOFF_TIMEOUT)
        handler.postDelayed(timeout, HANDOFF_TIMEOUT)
        return token
    }

    fun available(token: String?): Boolean {
        val current = pending ?: return false
        if (SystemClock.elapsedRealtime() >= current.deadline) {
            clear()
            return false
        }
        return token == current.token
    }

    fun claim(token: String?): Submission? {
        if (!available(token)) return null
        val input = checkNotNull(pending).submission
        return try {
            Submission(input.target, input.identifier.copyOf(), input.password.copyOf())
        } finally {
            clear()
        }
    }

    fun discard(token: String?) {
        if (available(token)) clear()
    }
}
