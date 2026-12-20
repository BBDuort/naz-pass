package com.nazpass.autofill

import android.app.PendingIntent
import android.content.Intent
import android.content.IntentSender
import android.os.Build.VERSION_CODES.O
import android.os.Build.VERSION_CODES.R
import android.os.Bundle
import android.service.autofill.Dataset
import android.service.autofill.FillRequest
import android.service.autofill.InlinePresentation
import android.service.autofill.SaveInfo
import android.view.autofill.AutofillId
import android.util.Size
import android.view.inputmethod.InlineSuggestionsRequest
import android.widget.inline.InlinePresentationSpec
import androidx.autofill.inline.UiVersions
import androidx.autofill.inline.v1.InlineSuggestionUi
import com.nazpass.ui.Ui
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.util.ReflectionHelpers.*

private const val REQUEST = 101
private const val FIRST = 0
private const val CHIP_WIDTH = 320
private const val CHIP_HEIGHT = 64

@RunWith(RobolectricTestRunner::class)
class FillDatasetsTest {
    private val app get() = RuntimeEnvironment.getApplication()

    private fun locked(configure: (FillRequest) -> Unit = {}): Dataset {
        val request = callConstructor(FillRequest::class.java)
        setField(request, "mId", REQUEST)
        configure(request)
        val form = structure(NATIVE, node(LOGIN), node(PASSWORD)).fillForm(OWN)!!
        val response = app.lockedResponse(form, request)
        val dataset = callInstanceMethod<List<Dataset>>(response, "getDatasets").single()
        val save = getField<SaveInfo>(response, "mSaveInfo")
        assertEquals(SaveInfo.SAVE_DATA_TYPE_PASSWORD or SaveInfo.SAVE_DATA_TYPE_USERNAME, getField<Int>(save, "mType"))
        assertEquals(Credential.Password, form.fields[getField<Array<AutofillId>>(save, "mRequiredIds").single()])
        assertEquals(Credential.Identifier, form.fields[getField<Array<AutofillId>>(save, "mOptionalIds").single()])
        assertNull(getField<Bundle?>(response, "mClientState"))
        assertEquals(form.fields.keys, dataset.values().keys)
        assertTrue(dataset.values().values.all { it == null })
        assertEquals(Ui.unlockNazPass, dataset.menuTitle())
        val auth = PendingIntent.getActivity(app, REQUEST, Intent(app, AutofillAuthActivity::class.java),
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_NO_CREATE)!!
        assertEquals(auth.intentSender, getField<IntentSender>(dataset, "mAuthentication"))
        assertNull(shadowOf(auth).savedIntent.extras)
        assertEquals(AutofillAuthActivity::class.java.name, shadowOf(auth).savedIntent.component!!.className)
        return dataset
    }

    @Test fun saveRequiresVerifiedOriginAndPassword() {
        fun info(form: FillForm): SaveInfo? =
            getField(app.lockedResponse(form, callConstructor(FillRequest::class.java)), "mSaveInfo")
        val password = node(PASSWORD, DOMAIN) { setFocused(true) }
        val save = info(structure(CHROME, password).fillForm(OWN)!!)!!
        assertEquals(SaveInfo.SAVE_DATA_TYPE_PASSWORD, getField<Int>(save, "mType"))
        assertEquals(password.autofillId, getField<Array<AutofillId>>(save, "mRequiredIds").single())
        assertNull(getField<Any?>(save, "mOptionalIds"))
        assertNull(info(structure(CHROME, node(LOGIN, DOMAIN)).fillForm(OWN)!!))
        assertNull(info(structure(CHROME, node(PASSWORD)).fillForm(OWN)!!))
        assertNull(info(structure(CHROME, node(LOGIN, "other.org"), password).fillForm(OWN)!!))
        assertNull(info(structure(NATIVE, password).fillForm(OWN)!!))
        assertNull(info(structure(CHROME, node(PASSWORD, DOMAIN), password).fillForm(OWN)!!))
    }

    @Config(sdk = [O])
    @Test fun oreoHasOneEmptyAuthenticatedDropdown() {
        locked()
    }

    private fun inline(vararg styles: Bundle): InlinePresentation? {
        val dataset = locked { request ->
            val specs = styles.map {
                InlinePresentationSpec.Builder(Size(0, 0), Size(CHIP_WIDTH, CHIP_HEIGHT)).setStyle(it).build()
            }
            setField(request, "mInlineSuggestionsRequest", InlineSuggestionsRequest.Builder(specs).build())
        }
        return callInstanceMethod(dataset, "getFieldInlinePresentation", ClassParameter.from(Int::class.javaPrimitiveType, FIRST))
    }

    @Test fun missingAndIncompatibleSpecsKeepDropdown() {
        assertNull(getField<InlinePresentation?>(locked(), "mInlinePresentation"))
        assertNull(inline(Bundle.EMPTY))
    }

    private fun assertChip() {
        val style = UiVersions.newStylesBuilder().addStyle(InlineSuggestionUi.newStyleBuilder().build()).build()
        val chip = inline(Bundle.EMPTY, style)!!
        assertFalse(chip.isPinned)
        val content = InlineSuggestionUi.fromSlice(chip.slice)!!
        assertEquals(Ui.unlockNazPass, content.title)
        assertNull(content.subtitle)
        assertEquals(Ui.unlockNazPass, content.contentDescription)
    }

    @Config(sdk = [R])
    @Test fun androidElevenInlineChip() = assertChip()

    @Test fun presentationsIncludeChipAndDropdown() = assertChip()

    @Test fun manualFallbackSetsExtraAndOmitsSaveInfo() {
        val request = callConstructor(FillRequest::class.java)
        setField(request, "mId", REQUEST + 1)
        val field = node { setHint("Portal code"); setFocused(true) }
        val form = structure(NATIVE, field).fillForm(OWN, manual = true)!!
        val response = app.lockedResponse(form, request, manual = true)
        assertNull(getField<SaveInfo?>(response, "mSaveInfo"))
        val auth = PendingIntent.getActivity(app, REQUEST + 1, Intent(app, AutofillAuthActivity::class.java),
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_NO_CREATE)!!
        assertTrue(shadowOf(auth).savedIntent.getBooleanExtra(EXTRA_MANUAL_REQUEST, false))
    }

    @Test fun authenticationResultPopulatesOnlySelectedFillModeFields() {
        val login = node(LOGIN, DOMAIN)
        val password = node(PASSWORD, DOMAIN)
        val twoField = structure(CHROME, login, password).fillForm(OWN)!!
        val account = matchedAccount
        fun values(form: FillForm, mode: FillMode): Map<AutofillId, String?> {
            val intent = app.authenticationResult(form, account, mode)
            val dataset = androidx.core.content.IntentCompat.getParcelableExtra(
                intent, android.view.autofill.AutofillManager.EXTRA_AUTHENTICATION_RESULT, Dataset::class.java,
            )!!
            return dataset.values()
        }
        assertEquals(mapOf(login.autofillId to account.identifier, password.autofillId to account.password),
            values(twoField, FillMode.Both))
        assertEquals(mapOf(login.autofillId to account.identifier), values(twoField, FillMode.Identifier))
        assertEquals(mapOf(password.autofillId to account.password), values(twoField, FillMode.Password))

        val focused = node { setFocused(true) }
        val manualForm = structure(NATIVE, focused).fillForm(OWN, manual = true)!!
        assertEquals(mapOf(focused.autofillId to account.identifier), values(manualForm, FillMode.Identifier))
        assertEquals(mapOf(focused.autofillId to account.password), values(manualForm, FillMode.Password))
    }
}
