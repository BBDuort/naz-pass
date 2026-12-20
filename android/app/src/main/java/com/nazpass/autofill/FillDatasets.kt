@file:Suppress("DEPRECATION")

package com.nazpass.autofill

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.service.autofill.Dataset
import android.service.autofill.Field
import android.service.autofill.FillRequest
import android.service.autofill.FillResponse
import android.service.autofill.InlinePresentation
import android.service.autofill.Presentations
import android.service.autofill.SaveInfo
import android.view.autofill.AutofillManager
import android.view.autofill.AutofillValue
import android.widget.RemoteViews
import androidx.annotation.RequiresApi
import androidx.autofill.inline.UiVersions
import androidx.autofill.inline.v1.InlineSuggestionUi
import com.nazpass.MainActivity
import com.nazpass.R
import com.nazpass.engine.AccountNode
import com.nazpass.ui.Ui

private const val ATTRIBUTION_REQUEST = 0
private const val AUTH_FLAGS = PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT

private fun Context.menu(title: String) = RemoteViews(packageName, R.layout.autofill_item).apply {
    setTextViewText(R.id.autofill_title, title)
}

@RequiresApi(Build.VERSION_CODES.R)
private fun Context.inlineChip(request: FillRequest): InlinePresentation? {
    val spec = request.inlineSuggestionsRequest?.inlinePresentationSpecs?.firstOrNull {
        UiVersions.INLINE_UI_VERSION_1 in UiVersions.getVersions(it.style)
    } ?: return null
    val attribution = PendingIntent.getActivity(
        this, ATTRIBUTION_REQUEST, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
    )
    val chip = InlineSuggestionUi.newContentBuilder(attribution)
        .setTitle(Ui.unlockNazPass).setContentDescription(Ui.unlockNazPass).build()
    return InlinePresentation(chip.slice, spec, false)
}

private fun Context.presentation(title: String, request: FillRequest? = null): Dataset.Builder {
    val dropdown = menu(title)
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return Dataset.Builder(dropdown)
    val inline = if (request == null) null else try {
        inlineChip(request)
    } catch (_: RuntimeException) {
        null
    }
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        val views = Presentations.Builder().setMenuPresentation(dropdown)
        if (inline != null) views.setInlinePresentation(inline)
        Dataset.Builder(views.build())
    } else Dataset.Builder(dropdown).apply {
        if (inline != null) setInlinePresentation(inline)
    }
}

private fun Dataset.Builder.populate(form: FillForm, account: AccountNode? = null): Dataset {
    for ((id, role) in form.fields) {
        val value = account?.let {
            AutofillValue.forText(if (role == Credential.Identifier) it.identifier else it.password)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val field = Field.Builder()
            if (value != null) field.setValue(value)
            setField(id, field.build())
        } else setValue(id, value)
    }
    return build()
}

internal fun Context.lockedResponse(form: FillForm, request: FillRequest): FillResponse {
    val auth = PendingIntent.getActivity(this, request.id, Intent(this, AutofillAuthActivity::class.java), AUTH_FLAGS)
    val locked = presentation(Ui.unlockNazPass, request).setAuthentication(auth.intentSender).populate(form)
    val response = FillResponse.Builder().addDataset(locked)
    val password = form.fields.entries.singleOrNull { it.value == Credential.Password }?.key
    if (form.saveAllowed && password != null) {
        val login = form.fields.entries.singleOrNull { it.value == Credential.Identifier }?.key
        val types = if (login == null) SaveInfo.SAVE_DATA_TYPE_PASSWORD
            else SaveInfo.SAVE_DATA_TYPE_PASSWORD or SaveInfo.SAVE_DATA_TYPE_USERNAME
        val save = SaveInfo.Builder(types, arrayOf(password))
        if (login != null) save.setOptionalIds(arrayOf(login))
        response.setSaveInfo(save.build())
    }
    return response.build()
}

internal fun Context.authenticationResult(form: FillForm, account: AccountNode) = Intent().apply {
    putExtra(AutofillManager.EXTRA_AUTHENTICATION_RESULT, presentation(Ui.app).populate(form, account))
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        putExtra(AutofillManager.EXTRA_AUTHENTICATION_RESULT_EPHEMERAL_DATASET, true)
    }
}
