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

internal enum class FillMode { Both, Identifier, Password }

internal data class FillForm(
    val requester: String,
    val target: String?,
    val fields: Map<AutofillId, Credential>,
    val saveAllowed: Boolean,
    val manual: Boolean = false,
) {
    fun availableModes(): List<FillMode> =
        if (!manual && Credential.Identifier in fields.values && Credential.Password in fields.values) {
            listOf(FillMode.Both, FillMode.Identifier, FillMode.Password)
        } else {
            listOf(FillMode.Identifier, FillMode.Password)
        }

    fun defaultMode(): FillMode = when {
        !manual && Credential.Identifier in fields.values && Credential.Password in fields.values -> FillMode.Both
        !manual && fields.values.singleOrNull() == Credential.Password -> FillMode.Password
        else -> FillMode.Identifier
    }
}

private fun webOrigin(domain: String?, scheme: String?): String? {
    if (domain.isNullOrEmpty() || domain.any { it in "/?#" }) return null
    val protocol = scheme?.lowercase()
    if (protocol != "https" && protocol != "http") return null
    val uri = normalizeUri("$protocol://$domain") ?: return null
    return "$protocol://${uri.host}" + (uri.port?.let { ":$it" } ?: "")
}

private class NodePath(val id: Int, val parent: NodePath?) {
    fun contains(target: Int): Boolean {
        var current: NodePath? = this
        while (current != null) {
            if (current.id == target) return true
            current = current.parent
        }
        return false
    }
}

private data class FocusedNode(
    val nodeId: Int,
    val autofillId: AutofillId,
    val depth: Int,
    val path: NodePath,
    val isText: Boolean,
    val origin: String?,
    val conflict: Boolean,
)

private data class Branch(
    val node: ViewNode,
    val origin: String? = null,
    val conflict: Boolean = false,
    val depth: Int = 0,
    val path: NodePath? = null,
) {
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
    manual: Boolean = false,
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
    var focus: FocusedNode? = null
    var nextNodeId = 0
    while (pending.isNotEmpty()) {
        val branch = pending.removeLast()
        val node = branch.node
        if (node.visibility != View.VISIBLE || node.alpha <= 0f || node.isAssistBlocked) continue
        val importance = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) node.importantForAutofill
            else View.IMPORTANT_FOR_AUTOFILL_AUTO
        if (!manual && importance == View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS) continue
        val nodeId = nextNodeId++
        val nodePath = NodePath(nodeId, branch.path)
        val resolved = branch.resolve()
        if (importance != View.IMPORTANT_FOR_AUTOFILL_YES_EXCLUDE_DESCENDANTS) {
            repeat(node.childCount) {
                pending.addLast(resolved.copy(node = node.getChildAt(it), depth = branch.depth + 1, path = nodePath))
            }
        }
        val id = node.autofillId ?: continue
        if (!node.isEnabled || (!manual && importance == View.IMPORTANT_FOR_AUTOFILL_NO) || node.autofillType == View.AUTOFILL_TYPE_NONE) continue
        val role = if (node.autofillType == View.AUTOFILL_TYPE_TEXT) node.role() else null
        if (node.isFocused && (submitted == null || role != null)) {
            val candidate = FocusedNode(
                nodeId, id, branch.depth, nodePath, node.autofillType == View.AUTOFILL_TYPE_TEXT,
                resolved.origin, resolved.conflict,
            )
            focus = when {
                focus == null -> candidate
                candidate.depth > focus.depth && candidate.path.contains(focus.nodeId) -> candidate
                focus.depth > candidate.depth && focus.path.contains(candidate.nodeId) -> focus
                else -> return null
            }
        }
        if (role == null) continue
        if (fields.put(id, role) != null) return null
        submitted?.put(role, node)
        if (browser) origins.add(resolved.origin.takeUnless { resolved.conflict })
        else if (resolved.origin != null || resolved.conflict) origins.add(null)
    }
    if (fields.isNotEmpty() && (focus == null || focus.autofillId in fields)) {
        val target = if (browser) origins.singleOrNull() else application
        val ambiguous = fields.values.distinct().size != fields.size
        val selected = if (target == null || ambiguous) {
            val single = focus?.autofillId ?: fields.keys.singleOrNull() ?: return null
            mapOf(single to fields.getValue(single))
        } else fields
        return FillForm(requester, target, selected, target != null && !ambiguous && (browser || origins.isEmpty()))
    }
    if (manual && submitted == null && focus != null && focus.isText) {
        val manualTarget = if (browser) focus.origin.takeUnless { focus.conflict } else application
        return FillForm(requester, manualTarget, mapOf(focus.autofillId to Credential.Identifier), saveAllowed = false, manual = true)
    }
    return null
}
