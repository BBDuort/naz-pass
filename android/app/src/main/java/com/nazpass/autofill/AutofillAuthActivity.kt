package com.nazpass.autofill

import android.app.assist.AssistStructure
import android.os.Bundle
import android.view.WindowManager.LayoutParams.FLAG_SECURE
import android.view.autofill.AutofillManager
import androidx.activity.addCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.OpenDocument
import androidx.compose.ui.platform.ComposeView
import androidx.core.content.IntentCompat
import androidx.fragment.app.DialogFragment
import androidx.fragment.app.Fragment
import androidx.fragment.app.FragmentActivity
import androidx.fragment.app.FragmentManager
import com.nazpass.ui.AndroidBiometricHost
import com.nazpass.ui.QuickUnlockStore
import com.nazpass.ui.VaultDocuments

internal const val ALL_DOCUMENTS = "*/*"

internal fun FragmentActivity.secureDialogs() {
    supportFragmentManager.registerFragmentLifecycleCallbacks(object : FragmentManager.FragmentLifecycleCallbacks() {
        override fun onFragmentStarted(fm: FragmentManager, f: Fragment) {
            (f as? DialogFragment)?.dialog?.window?.addFlags(FLAG_SECURE)
        }
    }, true)
}

class AutofillAuthActivity : FragmentActivity() {
    private var session: EphemeralUnlock? = null
    private var content: ComposeView? = null
    private val browse = registerForActivityResult(OpenDocument()) { uri ->
        if (uri != null) session?.select(uri)
        else if (session?.document == null) finish()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        window.addFlags(FLAG_SECURE)
        super.onCreate(savedInstanceState)
        setResult(RESULT_CANCELED)
        val manual = intent.getBooleanExtra(EXTRA_MANUAL_REQUEST, false)
        val form = try {
            IntentCompat.getParcelableExtra(intent, AutofillManager.EXTRA_ASSIST_STRUCTURE, AssistStructure::class.java)
                ?.fillForm(packageName, manual = manual)
        } catch (_: RuntimeException) {
            null
        } ?: return finish()
        secureDialogs()
        val unlock = EphemeralUnlock(
            VaultDocuments(this), QuickUnlockStore(this), AndroidBiometricHost(this), form.target, expired = ::finish,
        )
        session = unlock
        onBackPressedDispatcher.addCallback(this) { finish() }
        enableEdgeToEdge()
        val picker = ComposeView(this)
        content = picker
        picker.setContent {
            AutofillPicker(form, unlock, { browse.launch(arrayOf(ALL_DOCUMENTS)) }, ::finish) { index, mode ->
                unlock.choose(index, mode) { account ->
                    setResult(RESULT_OK, authenticationResult(form, account, mode))
                    finish()
                }
            }
        }
        setContentView(picker)
    }

    override fun onStop() {
        if (session?.let { it.unlocked || it.busy || it.quick.prompting } == true) finish()
        session?.typeKey("")
        super.onStop()
    }

    private fun clearSession() {
        session?.close()
        session = null
        content?.disposeComposition()
        content = null
    }

    override fun finish() {
        clearSession()
        super.finish()
    }

    override fun onDestroy() {
        clearSession()
        super.onDestroy()
    }
}
