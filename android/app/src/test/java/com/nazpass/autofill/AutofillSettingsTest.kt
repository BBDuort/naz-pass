package com.nazpass.autofill

import android.app.Activity
import android.content.Intent
import android.provider.Settings
import android.view.autofill.AutofillManager
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import com.nazpass.ui.AutofillSetup
import com.nazpass.ui.Ui
import com.nazpass.ui.VaultTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowAutofillManager

@Implements(AutofillManager::class)
class AutofillStatusShadow : ShadowAutofillManager() {
    var selected = false

    @Implementation
    fun hasEnabledAutofillServices() = selected
}

@RunWith(RobolectricTestRunner::class)
@Config(shadows = [AutofillStatusShadow::class])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AutofillSettingsTest {
    @get:Rule val ui = createAndroidComposeRule<ComponentActivity>()

    private fun show(supported: Boolean): AutofillStatusShadow {
        val manager = ui.activity.getSystemService(AutofillManager::class.java)
        val shadow = Shadow.extract<AutofillStatusShadow>(manager)
        shadow.setAutofillSupported(supported)
        ui.setContent { VaultTheme { AutofillSetup() } }
        return shadow
    }

    @Test fun enableLaunchesPackageSettingsAndRefreshesOnReturn() {
        val status = show(true)
        ui.onNodeWithText(Ui.autofillOff).assertExists()
        ui.onNodeWithText(Ui.chromeHint).assertExists()
        ui.onNodeWithText(Ui.enableAutofill).performClick()
        val activity = shadowOf(ui.activity)
        val request = activity.nextStartedActivityForResult.intent
        assertEquals(Settings.ACTION_REQUEST_SET_AUTOFILL_SERVICE, request.action)
        assertEquals("package:${ui.activity.packageName}", request.dataString)
        ui.runOnIdle {
            status.selected = true
            activity.receiveResult(request, Activity.RESULT_OK, Intent())
        }
        ui.onNodeWithText(Ui.autofillOn).assertExists()
        ui.onNodeWithText(Ui.enableAutofill).assertDoesNotExist()
    }

    @Test fun unsupportedDeviceShowsNoAction() {
        show(false)
        ui.onNodeWithText(Ui.autofillUnavailable).assertExists()
        ui.onNodeWithText(Ui.enableAutofill).assertDoesNotExist()
    }
}
