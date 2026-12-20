package com.nazpass.autofill

import android.app.PendingIntent
import android.app.assist.AssistStructure
import android.content.ComponentName
import android.content.Intent
import android.content.IntentSender
import android.content.pm.ActivityInfo
import android.os.Build.VERSION_CODES.O
import android.os.CancellationSignal
import android.os.Looper
import android.service.autofill.FillCallback
import android.service.autofill.FillContext
import android.service.autofill.FillRequest
import android.service.autofill.FillResponse
import android.service.autofill.SaveCallback
import android.service.autofill.SaveRequest
import android.view.View
import android.view.autofill.AutofillValue
import com.nazpass.ui.ERASED
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadow.api.Shadow
import org.robolectric.util.ReflectionHelpers.*
import java.time.Duration
import java.util.UUID

private const val REQUEST_CODE = 0
internal const val SUBMITTED = "synthetic submitted password"
internal const val USERNAME = "alex"

internal fun submission(login: String = USERNAME, target: String = ORIGIN) =
    Submission(target, login.toCharArray(), SUBMITTED.toCharArray())

@Implements(SaveCallback::class)
class SaveRecorder {
    val responses = mutableListOf<IntentSender?>()

    @Implementation fun onSuccess() {
        responses.add(null)
    }

    @Implementation fun onSuccess(sender: IntentSender) {
        responses.add(sender)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(shadows = [SaveRecorder::class, FillRecorder::class])
class SaveRequestTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val component get() = ComponentName(app, AutofillSaveActivity::class.java)

    private fun context(form: AssistStructure) =
        callConstructor(FillContext::class.java).also { setField(it, "mStructure", form) }

    private fun fill(form: AssistStructure): FillResponse? {
        val request = callConstructor(FillRequest::class.java)
        setField(request, "mFillContexts", listOf(context(form)))
        val callback = callConstructor(FillCallback::class.java)
        val service = Robolectric.buildService(NazPassAutofillService::class.java).create()
        service.get().onFillRequest(request, CancellationSignal(), callback)
        service.destroy()
        return Shadow.extract<FillRecorder>(callback).responses.single()
    }

    private fun submit(vararg forms: AssistStructure): IntentSender? {
        val request = callConstructor(SaveRequest::class.java)
        setField(request, "mFillContexts", forms.map(::context))
        val callback = callConstructor(SaveCallback::class.java)
        val service = Robolectric.buildService(NazPassAutofillService::class.java).create()
        service.get().onSaveRequest(request, callback)
        service.destroy()
        return Shadow.extract<SaveRecorder>(callback).responses.single()
    }

    private fun field(role: String, value: String, domain: String? = null) =
        node(role, domain) { setAutofillValue(AutofillValue.forText(value)) }

    private fun focusedToggle() = node {
        setAutofillType(View.AUTOFILL_TYPE_TOGGLE)
        setAutofillValue(AutofillValue.forToggle(true))
        setFocused(true)
    }

    private fun focusedSearch() = node("search", "other.org") {
        setAutofillValue(AutofillValue.forText("unrelated query"))
        setFocused(true)
    }

    private fun claim(intent: Intent, target: String, login: String) {
        assertEquals(component, intent.component)
        assertEquals(setOf(SAVE_TOKEN), intent.extras!!.keySet())
        val token = intent.getStringExtra(SAVE_TOKEN)!!
        assertEquals(token, UUID.fromString(token).toString())
        val captured = SaveHandoff.claim(token)!!
        assertEquals(target, captured.target)
        assertEquals(login, captured.identifier.concatToString())
        assertEquals(SUBMITTED, captured.password.concatToString())
        assertNull(SaveHandoff.claim(token))
        captured.clear()
    }

    private fun pendingReview() = PendingIntent.getActivity(app, REQUEST_CODE, Intent().setComponent(component),
        PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_ONE_SHOT)!!

    private fun assertSaved(vararg forms: AssistStructure) {
        val sender = submit(*forms)
        assertNotNull(sender)
        val pending = pendingReview()
        assertEquals(sender, pending.intentSender)
        claim(shadowOf(pending).savedIntent, ORIGIN, USERNAME)
    }

    @Test fun nonCredentialFocusBlocksFillButAllowsSubmittedCredentials() {
        val login = field(LOGIN, USERNAME, DOMAIN)
        val password = field(PASSWORD, SUBMITTED, DOMAIN)
        assertNotNull(fill(structure(CHROME, login, password)))
        for (extra in listOf(focusedToggle(), focusedSearch())) {
            val form = structure(CHROME, login, password, extra)
            assertNull(fill(form))
            assertSaved(form)
        }
    }

    @Test fun twoStepSubmissionIgnoresNonCredentialFocusInEitherSnapshot() {
        val login = field(LOGIN, USERNAME, DOMAIN)
        val password = field(PASSWORD, SUBMITTED, DOMAIN)
        assertSaved(structure(CHROME, login, focusedToggle()), structure(CHROME, password, focusedSearch()))
        assertSaved(structure(CHROME, login, focusedSearch()), structure(CHROME, password, focusedToggle()))
    }

    @Test fun multipleFocusedNonCredentialsDoNotDiscardSubmission() {
        val form = structure(CHROME, field(LOGIN, USERNAME, DOMAIN), field(PASSWORD, SUBMITTED, DOMAIN),
            focusedToggle(), focusedSearch())
        assertNull(fill(form))
        assertSaved(form)
    }

    @Suppress("DEPRECATION")
    @Test fun onlySystemSenderCanStartPrivateReviewWithOpaqueToken() {
        val info = app.packageManager.getActivityInfo(component, 0)
        assertFalse(info.exported)
        assertTrue(info.flags and ActivityInfo.FLAG_EXCLUDE_FROM_RECENTS != 0)
        val sender = submit(structure(CHROME, field(LOGIN, USERNAME, DOMAIN)),
            structure(CHROME, field(PASSWORD, SUBMITTED, DOMAIN.uppercase())))!!
        assertNull(shadowOf(app).nextStartedActivity)
        val pending = pendingReview()
        assertEquals(sender, pending.intentSender)
        val flags = shadowOf(pending).flags
        assertTrue(flags and PendingIntent.FLAG_ONE_SHOT != 0)
        assertTrue(flags and PendingIntent.FLAG_IMMUTABLE != 0)
        claim(shadowOf(pending).savedIntent, ORIGIN, USERNAME)
    }

    @Config(sdk = [O])
    @Test fun oreoOpensNewTaskAndAcknowledgesWithoutSender() {
        assertNull(submit(structure(NATIVE, field(PASSWORD, SUBMITTED))))
        val intent = shadowOf(app).nextStartedActivity
        assertTrue(intent.flags and Intent.FLAG_ACTIVITY_NEW_TASK != 0)
        claim(intent, "androidapp://$NATIVE", "")
    }

    @Test fun invalidFormsAreAcknowledgedWithoutLaunchingOrReplacingTheSlot() {
        val token = SaveHandoff.offer(submission())
        val password = field(PASSWORD, SUBMITTED, DOMAIN)
        val login = field(LOGIN, USERNAME, DOMAIN)
        val valid = structure(CHROME, password)
        assertNull(submit())
        assertNull(submit(structure(OWN, field(PASSWORD, SUBMITTED))))
        assertNull(submit(structure(NATIVE, password)))
        assertNull(submit(structure(NATIVE, field(PASSWORD, SUBMITTED), root = node(domain = DOMAIN))))
        assertNull(submit(structure(CHROME, field(PASSWORD, SUBMITTED))))
        assertNull(submit(structure(CHROME, login)))
        assertNull(submit(structure(CHROME, node(PASSWORD, DOMAIN))))
        assertNull(submit(structure(CHROME, field(LOGIN, USERNAME, "other.org"), password)))
        val focusedPassword = node(PASSWORD, DOMAIN) {
            setAutofillValue(AutofillValue.forText(SUBMITTED))
            setFocused(true)
        }
        assertNull(submit(structure(CHROME, field(LOGIN, USERNAME, "other.org"), focusedPassword, focusedToggle())))
        assertNull(submit(structure(CHROME, login, field(LOGIN, "another", DOMAIN), focusedPassword, focusedSearch())))
        assertNull(submit(structure(CHROME, login, password, focusedPassword, focusedToggle())))
        assertNull(submit(structure(CHROME, field(LOGIN, USERNAME, "other.org")), valid))
        assertNull(submit(structure("org.mozilla.firefox", login), valid))
        assertNull(submit(structure(NATIVE, field(LOGIN, USERNAME)), valid))
        assertNull(submit(valid, structure(CHROME, field(PASSWORD, "", DOMAIN))))
        assertNull(submit(valid, structure(CHROME, login)))
        assertNull(shadowOf(app).nextStartedActivity)
        assertTrue(SaveHandoff.available(token))
        SaveHandoff.discard(token)
    }

    private fun assertErased(input: Submission) {
        assertTrue(input.identifier.all { it == ERASED })
        assertTrue(input.password.all { it == ERASED })
    }

    @Test fun claimReplaceDiscardAndExpiryEraseMutableBuffers() {
        val first = submission()
        val stale = SaveHandoff.offer(first)
        val second = submission()
        val current = SaveHandoff.offer(second)
        assertErased(first)
        assertNull(SaveHandoff.claim(stale))
        val claimed = SaveHandoff.claim(current)!!
        assertErased(second)
        assertEquals(SUBMITTED, claimed.password.concatToString())
        SaveHandoff.discard(SaveHandoff.offer(claimed))
        assertErased(claimed)
        val last = submission()
        val token = SaveHandoff.offer(last)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(HANDOFF_TIMEOUT))
        assertErased(last)
        assertNull(SaveHandoff.claim(token))
    }
}
