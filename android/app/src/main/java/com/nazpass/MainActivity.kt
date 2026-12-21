package com.nazpass

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.SideEffect
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.ViewModelProvider
import com.nazpass.ui.AndroidBiometricHost
import com.nazpass.ui.NazPass
import com.nazpass.ui.VaultSession

class MainActivity : FragmentActivity() {
    private val session by lazy { ViewModelProvider(this)[VaultSession::class.java] }
    private val biometrics by lazy { AndroidBiometricHost(this) }
    private val screenshotProtectionObserver: (Boolean) -> Unit = ::applyScreenshotProtection

    private fun applyScreenshotProtection(enabled: Boolean) {
        if (enabled) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        applyScreenshotProtection(true)
        super.onCreate(savedInstanceState)
        session.observeScreenshotProtection(screenshotProtectionObserver)
        enableEdgeToEdge()
        setContent {
            val protect = session.protectScreenshots
            SideEffect { applyScreenshotProtection(protect) }
            NazPass(session)
        }
    }

    override fun onUserInteraction() {
        super.onUserInteraction()
        session.touch()
    }

    override fun onResume() {
        super.onResume()
        session.checkDeadline()
        session.quickUnlock.attach(biometrics, session.document)
        applyScreenshotProtection(session.protectScreenshots)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        session.clipboard.setWindowFocus(hasFocus)
        if (hasFocus) {
            session.checkDeadline()
            applyScreenshotProtection(session.protectScreenshots)
            session.clipboard.refresh()
        }
    }

    override fun finish() {
        session.lock()
        applyScreenshotProtection(true)
        super.finish()
    }

    override fun onDestroy() {
        session.quickUnlock.detach(biometrics)
        session.clearScreenshotProtectionObserver(screenshotProtectionObserver)
        super.onDestroy()
    }
}
