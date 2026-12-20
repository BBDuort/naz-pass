package com.nazpass.autofill

import android.app.assist.AssistStructure
import android.app.assist.AssistStructure.ViewNode
import android.app.assist.AssistStructure.WindowNode
import android.content.ComponentName
import android.service.autofill.Dataset
import android.view.View
import android.view.ViewStructure
import android.view.autofill.AutofillId
import android.view.autofill.AutofillValue
import android.widget.FrameLayout
import android.widget.RemoteViews
import android.widget.TextView
import org.robolectric.RuntimeEnvironment
import org.robolectric.util.ReflectionHelpers.*

internal const val CHROME = "com.android.chrome"
internal const val NATIVE = "test.Example"
internal const val OWN = "com.nazpass"
internal const val DOMAIN = "login.example.org"
internal const val ORIGIN = "https://$DOMAIN"
internal const val LOGIN = "username"
internal const val PASSWORD = "password"
private const val FIRST_FIELD = 0

internal fun node(
    hint: String? = null,
    domain: String? = null,
    scheme: String? = "https",
    configure: ViewStructure.() -> Unit = {},
): ViewNode {
    val node = callConstructor(ViewNode::class.java)
    val builder = Class.forName("android.app.assist.AssistStructure\$ViewNodeBuilder")
        .getDeclaredConstructor(AssistStructure::class.java, ViewNode::class.java, Boolean::class.javaPrimitiveType)
        .apply { isAccessible = true }.newInstance(callConstructor(AssistStructure::class.java), node, false) as ViewStructure
    builder.setAutofillType(View.AUTOFILL_TYPE_TEXT)
    builder.setAutofillId(View(RuntimeEnvironment.getApplication()).autofillId)
    if (hint != null) builder.setAutofillHints(arrayOf(hint))
    if (domain != null) {
        setField(node, "mWebDomain", domain)
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.P) setField(node, "mWebScheme", scheme)
    }
    builder.configure()
    return node
}

internal fun structure(requester: String, vararg fields: ViewNode, root: ViewNode = node() {
    setAutofillType(View.AUTOFILL_TYPE_NONE)
}): AssistStructure {
    val structure = callConstructor(AssistStructure::class.java)
    setField(structure, "mHaveData", true)
    setField(structure, "mActivityComponent", ComponentName(requester, "LoginActivity"))
    setField(root, "mChildren", fields)
    val window = callConstructor(WindowNode::class.java)
    setField(window, "mRoot", root)
    setField(structure, "mWindowNodes", arrayListOf(window))
    return structure
}

internal fun Dataset.values(): Map<AutofillId, String?> {
    val ids = getField<List<AutofillId>>(this, "mFieldIds")
    val values = getField<List<AutofillValue?>>(this, "mFieldValues")
    return ids.zip(values.map { it?.textValue?.toString() }).toMap()
}

internal fun Dataset.menuTitle(): String {
    val app = RuntimeEnvironment.getApplication()
    val views = callInstanceMethod<RemoteViews>(this, "getFieldPresentation", ClassParameter.from(Int::class.javaPrimitiveType, FIRST_FIELD))
    return (views.apply(app, FrameLayout(app)) as TextView).text.toString()
}
