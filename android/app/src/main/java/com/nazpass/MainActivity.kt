package com.nazpass

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.ViewModelProvider
import com.nazpass.ui.NazPass
import com.nazpass.ui.VaultSession

class MainActivity : ComponentActivity() {
    private val session by lazy { ViewModelProvider(this)[VaultSession::class.java] }

    override fun onCreate(savedInstanceState: Bundle?) {
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { NazPass(session) }
    }

    override fun onUserInteraction() {
        super.onUserInteraction()
        session.touch()
    }

    override fun onResume() {
        super.onResume()
        session.checkDeadline()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            session.checkDeadline()
            session.clipboard.refresh()
        }
    }

    override fun finish() {
        session.lock()
        super.finish()
    }
}
