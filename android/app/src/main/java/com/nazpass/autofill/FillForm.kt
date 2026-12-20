package com.nazpass.autofill

import android.app.assist.AssistStructure
import android.app.assist.AssistStructure.ViewNode
import android.os.Build
import android.view.View
import android.view.autofill.AutofillId
import com.nazpass.engine.normalizeUri

private val browsers = setOf(
    "com.android.chrome", "com.chrome.beta", "com.chrome.dev", "com.chrome.canary",
    "com.sec.android.app.sbrowser", "com.sec.android.app.sbrowser.beta",
    "org.mozilla.firefox", "org.mozilla.firefox_beta", "org.mozilla.fenix", "org.mozilla.focus",
    "com.microsoft.emmx", "com.brave.browser", "com.opera.browser", "com.opera.mini.native",
    "com.vivaldi.browser", "com.duckduckgo.mobile.android",
)

internal data class FillForm(
    val requester: String,
    val target: String?,
    val fields: Map<AutofillId, Credential>,
    val saveAllowed: Boolean,
)

private fun webOrigin(domain: String?, scheme: String?): String? {
    if (domain.isNullOrEmpty() || domain.any { it in "/?#" }) return null
    val protocol = scheme?.lowercase()
    if (protocol != "https" && protocol != "http") return null
    val uri = normalizeUri("$protocol://$domain") ?: return null
    return "$protocol://${uri.host}" + (uri.port?.let { ":$it" } ?: "")
}

private data class Branch(val node: ViewNode, val origin: String? = null, val conflict: Boolean = false) {
    fun resolve(): Branch {
        val domain = node.webDomain
        val scheme = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) node.webScheme
            else if (domain != null) "https" else null
        if (domain == null && scheme == null) return this
        val next = webOrigin(domain, scheme)
        return copy(origin = next, conflict = conflict || next == null || origin != null && origin != next)
    }
}

private fun ViewNode.role(): Credential? {
    val info = htmlInfo
    if (info != null && !info.tag.equals("input", ignoreCase = true)) return null
    val attributes = info?.attributes.orEmpty().associate { it.first.lowercase() to it.second.orEmpty() }
    return credential(autofillHints.orEmpty().toList(), attributes, inputType, idEntry, hint)
}

internal fun AssistStructure.fillForm(
    ownPackage: String,
    submitted: MutableMap<Credential, ViewNode>? = null,
): FillForm? {
    val requester = activityComponent?.packageName ?: return null
    if (requester == ownPackage) return null
    val application = "androidapp://$requester"
    if (normalizeUri(application) == null) return null
    val browser = requester in browsers
    val pending = ArrayDeque<Branch>()
    repeat(windowNodeCount) { pending.addLast(Branch(getWindowNodeAt(it).rootViewNode)) }
    val origins = mutableSetOf<String?>()
    val fields = linkedMapOf<AutofillId, Credential>()
    var focus: AutofillId? = null
    while (pending.isNotEmpty()) {
        val branch = pending.removeLast()
        val node = branch.node
        if (node.visibility != View.VISIBLE || node.alpha <= 0f || node.isAssistBlocked) continue
        val importance = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) node.importantForAutofill
            else View.IMPORTANT_FOR_AUTOFILL_AUTO
        if (importance == View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS) continue
        val resolved = branch.resolve()
        if (importance != View.IMPORTANT_FOR_AUTOFILL_YES_EXCLUDE_DESCENDANTS) {
            repeat(node.childCount) { pending.addLast(resolved.copy(node = node.getChildAt(it))) }
        }
        val id = node.autofillId ?: continue
        if (!node.isEnabled || importance == View.IMPORTANT_FOR_AUTOFILL_NO || node.autofillType == View.AUTOFILL_TYPE_NONE) continue
        val role = if (node.autofillType == View.AUTOFILL_TYPE_TEXT) node.role() else null
        if (node.isFocused && (submitted == null || role != null)) {
            if (focus != null) return null
            focus = id
        }
        if (role == null) continue
        if (fields.put(id, role) != null) return null
        submitted?.put(role, node)
        if (browser) origins.add(resolved.origin.takeUnless { resolved.conflict })
        else if (resolved.origin != null || resolved.conflict) origins.add(null)
    }
    if (fields.isEmpty() || focus != null && focus !in fields) return null
    val target = if (browser) origins.singleOrNull() else application
    val ambiguous = fields.values.distinct().size != fields.size
    val selected = if (target == null || ambiguous) {
        val single = focus ?: fields.keys.singleOrNull() ?: return null
        mapOf(single to fields.getValue(single))
    } else fields
    return FillForm(requester, target, selected, target != null && !ambiguous && (browser || origins.isEmpty()))
}
