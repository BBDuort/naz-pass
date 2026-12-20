package com.nazpass.autofill

import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.os.CancellationSignal
import android.service.autofill.AutofillService
import android.service.autofill.FillCallback
import android.service.autofill.FillRequest
import android.service.autofill.SaveCallback
import android.service.autofill.SaveRequest

private const val SAVE_REQUEST = 0
private const val SAVE_FLAGS = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_CANCEL_CURRENT

class NazPassAutofillService : AutofillService() {
    override fun onFillRequest(request: FillRequest, cancellationSignal: CancellationSignal, callback: FillCallback) {
        if (cancellationSignal.isCanceled) return
        val manual = (request.flags and FillRequest.FLAG_MANUAL_REQUEST) != 0
        val response = try {
            request.fillContexts.lastOrNull()?.structure?.fillForm(packageName, manual = manual)
                ?.let { lockedResponse(it, request, manual) }
        } catch (_: RuntimeException) {
            null
        }
        if (!cancellationSignal.isCanceled) callback.onSuccess(response)
    }

    override fun onSaveRequest(request: SaveRequest, callback: SaveCallback) {
        val submission = try {
            request.submission(packageName)
        } catch (_: RuntimeException) {
            null
        } ?: return callback.onSuccess()
        val token = SaveHandoff.offer(submission)
        val intent = Intent(this, AutofillSaveActivity::class.java).putExtra(SAVE_TOKEN, token)
        val sender = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                PendingIntent.getActivity(this, SAVE_REQUEST, intent, SAVE_FLAGS).intentSender
            } else {
                startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                null
            }
        } catch (_: RuntimeException) {
            SaveHandoff.discard(token)
            null
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P && sender != null) {
            try {
                callback.onSuccess(sender)
            } catch (_: RuntimeException) {
                SaveHandoff.discard(token)
            }
        } else callback.onSuccess()
    }
}
