package com.nazpass.autofill

import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.WindowManager.LayoutParams.FLAG_SECURE
import androidx.activity.addCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.OpenDocument
import androidx.compose.ui.platform.ComposeView
import androidx.fragment.app.FragmentActivity
import com.nazpass.ui.AndroidBiometricHost
import com.nazpass.ui.QuickUnlockStore
import com.nazpass.ui.VaultDocuments

class AutofillSaveActivity : FragmentActivity() {
    private var token: String? = null
    private var session: EphemeralUnlock? = null
    private var content: ComposeView? = null
    private val documents by lazy { VaultDocuments(this) }
    private val browse = registerForActivityResult(OpenDocument()) { uri ->
        if (uri == null) finish() else begin(uri)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        window.addFlags(FLAG_SECURE)
        super.onCreate(savedInstanceState)
        token = intent.getStringExtra(SAVE_TOKEN)
        if (!SaveHandoff.available(token)) return finish()
        secureDialogs()
        onBackPressedDispatcher.addCallback(this) { finish() }
        enableEdgeToEdge()
        if (documents.recent() == null) browse.launch(arrayOf(ALL_DOCUMENTS)) else begin(null)
    }

    private fun begin(uri: Uri?) {
        val input = SaveHandoff.claim(token) ?: return finish()
        token = null
        val review = SaveReview(input)
        val unlock = EphemeralUnlock(documents, QuickUnlockStore(this), AndroidBiometricHost(this),
            review.origin, review, ::finish)
        session = unlock
        if (uri != null) unlock.select(uri)
        val screen = ComposeView(this)
        content = screen
        screen.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        screen.setContent { SaveScreen(unlock, review, ::finish) }
        setContentView(screen)
    }

    override fun onStop() {
        if (session != null) finish()
        super.onStop()
    }

    private fun clearSession() {
        SaveHandoff.discard(token)
        token = null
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
