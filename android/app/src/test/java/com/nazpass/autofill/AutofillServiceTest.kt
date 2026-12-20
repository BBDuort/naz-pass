package com.nazpass.autofill

import android.app.assist.AssistStructure
import android.content.ComponentName
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.os.CancellationSignal
import android.service.autofill.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadow.api.Shadow
import org.robolectric.util.ReflectionHelpers.*

@Implements(FillCallback::class)
class FillRecorder {
    val responses = mutableListOf<FillResponse?>()

    @Implementation
    fun onSuccess(response: FillResponse?) {
        responses.add(response)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(shadows = [FillRecorder::class])
class AutofillServiceTest {
    private fun fill(
        vararg forms: AssistStructure,
        cancelled: Boolean = false,
        flags: Int = 0,
    ): List<FillResponse?> {
        val service = Robolectric.buildService(NazPassAutofillService::class.java).create()
        val contexts = forms.map { form -> callConstructor(FillContext::class.java).also { setField(it, "mStructure", form) } }
        val request = callConstructor(FillRequest::class.java)
        setField(request, "mFillContexts", contexts)
        setField(request, "mFlags", flags)
        val callback = callConstructor(FillCallback::class.java)
        val signal = CancellationSignal()
        if (cancelled) signal.cancel()
        service.get().onFillRequest(request, signal, callback)
        service.destroy()
        return Shadow.extract<FillRecorder>(callback).responses
    }

    @Test fun onlyLatestFormCanTriggerAuthentication() {
        val form = structure(NATIVE, node(PASSWORD))
        assertNotNull(fill(form).single())
        assertNull(fill(form, structure(OWN, node(PASSWORD))).single())
        assertNull(fill(form, structure(NATIVE, node("search"))).single())
        assertNull(fill().single())
        assertTrue(fill(form, cancelled = true).isEmpty())
    }

    @Test fun manualFlagReturnsFallbackWithoutSaveInfo() {
        val unknown = structure(NATIVE, node { setHint("Portal code"); setFocused(true) })
        assertNull(fill(unknown).single())
        val response = fill(unknown, flags = FillRequest.FLAG_MANUAL_REQUEST).single()!!
        assertNull(getField<SaveInfo?>(response, "mSaveInfo"))
        assertEquals(1, callInstanceMethod<List<Dataset>>(response, "getDatasets").size)
    }

    @Suppress("DEPRECATION")
    @Test fun systemOnlyBindingAndPrivatePicker() {
        val app = RuntimeEnvironment.getApplication()
        val manager = app.packageManager
        val service = manager.getServiceInfo(ComponentName(app, NazPassAutofillService::class.java), PackageManager.GET_META_DATA)
        assertTrue(service.exported)
        assertEquals(android.Manifest.permission.BIND_AUTOFILL_SERVICE, service.permission)
        assertEquals(com.nazpass.R.xml.autofill_service, service.metaData.getInt("android.autofill"))
        val picker = manager.getActivityInfo(ComponentName(app, AutofillAuthActivity::class.java), PackageManager.GET_META_DATA)
        assertFalse(picker.exported)
        assertTrue(picker.flags and ActivityInfo.FLAG_EXCLUDE_FROM_RECENTS != 0)
    }
}
