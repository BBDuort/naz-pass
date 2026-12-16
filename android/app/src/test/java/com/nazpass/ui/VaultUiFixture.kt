package com.nazpass.ui

import android.app.Activity
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.lifecycle.ViewModelProvider
import com.nazpass.MainActivity
import com.nazpass.engine.*
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.robolectric.Shadows.shadowOf
import java.io.File
import java.time.Duration

abstract class VaultUiFixture {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()
    internal lateinit var provider: TestDocumentProvider
    internal val file: File get() = provider.file
    internal lateinit var session: VaultSession

    @Before fun setup() {
        provider = TestDocumentProvider.install(ui.activity)
        session = ViewModelProvider(ui.activity)[VaultSession::class.java]
    }

    internal fun click(label: String) {
        val matches = ui.onAllNodes(hasText(label) and hasClickAction())
        if (matches.fetchSemanticsNodes().isEmpty()) {
            val menu = when (label) {
                Ui.newFolder, Ui.newEntry, Ui.newNote -> Ui.addItem
                Ui.rename, Ui.delete, Ui.edit, Ui.move -> Ui.itemActions
                else -> null
            }
            if (menu != null) ui.onAllNodesWithContentDescription(menu).onLast().performClick()
        }
        val button = matches.onLast()
        button.performSemanticsAction(SemanticsActions.OnClick)
    }

    internal fun type(label: String, value: String) {
        ui.onNode(hasSetTextAction() and hasContentDescription(label)).performTextReplacement(value)
    }

    internal fun button(label: String) = ui.onAllNodes(hasText(label) and hasClickAction()).onLast()

    internal fun rowMenu(title: String) {
        ui.onNode(hasContentDescription(Ui.itemActions) and hasAnyAncestor(hasText(title)))
            .performSemanticsAction(SemanticsActions.OnClick)
    }

    @OptIn(ExperimentalTestApi::class)
    internal fun shortcut(key: Key) {
        ui.onRoot().performKeyInput { withKeyDown(Key.CtrlLeft) { pressKey(key) } }
    }

    internal fun finishWork() {
        ui.waitUntil(WAIT_MS) {
            shadowOf(Looper.getMainLooper()).idle()
            !session.busy && !session.saving && session.navigation.entry?.generating != true
        }
        ui.waitForIdle()
    }

    internal fun pick(create: Boolean) {
        click(if (create) Ui.create else Ui.open)
        ui.runOnIdle {
            val shadow = shadowOf(ui.activity)
            val request = shadow.nextStartedActivityForResult
            assertEquals(if (create) Intent.ACTION_CREATE_DOCUMENT else Intent.ACTION_OPEN_DOCUMENT, request.intent.action)
            shadow.receiveResult(request.intent, Activity.RESULT_OK, Intent().setData(TestDocumentProvider.uri))
        }
        ui.onNodeWithText(file.name).assertExists()
    }

    internal fun manualVault() = emptyVault().copy(settings = VaultSettings(autoSave = false))

    internal fun open(data: VaultData = emptyVault()) {
        file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), data) }
        pick(false)
        unlock(MASTER)
        button(Ui.lock).assertExists()
    }

    internal fun unlock(key: String) {
        type(Ui.master, key)
        click(Ui.unlock)
        finishWork()
    }

    internal fun name(action: String, value: String) {
        click(action)
        type(Ui.name, value)
        click(action)
    }

    internal fun advance(millis: Long) {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(millis))
        ui.waitForIdle()
    }

    companion object {
        const val WAIT_MS = 45_000L
        const val MASTER = "test vault key"
    }
}
