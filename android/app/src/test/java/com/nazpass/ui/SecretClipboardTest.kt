package com.nazpass.ui

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.os.Build
import android.os.Looper
import java.time.Duration
import com.nazpass.engine.CLIPBOARD_CLEAR_SECONDS_RANGE
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowClipboardManager

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [Build.VERSION_CODES.BAKLAVA], shadows = [BackgroundClipboardShadow::class])
class SecretClipboardTest {
    @Test fun progressMovesBetweenSecondTicksAndResetsOnRecopy() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        clipboard.copy(TEST_SECRET)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(SECOND / 2))
        assertEquals(CLIP_SECONDS, clipboard.seconds)
        assertEquals(1f - HALF / CLIP_SECONDS, clipboard.remainingFraction, PROGRESS_TOLERANCE)
        clipboard.copy(TEST_SECRET)
        assertEquals(1f, clipboard.remainingFraction, PROGRESS_TOLERANCE)
        clipboard.clear()
        assertEquals(0f, clipboard.remainingFraction, PROGRESS_TOLERANCE)
    }

    @Test fun naturalExpiryBrieflyShowsZeroAndManualClearHidesImmediately() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val looper = shadowOf(Looper.getMainLooper())
        clipboard.copy(TEST_SECRET)
        looper.idleFor(Duration.ofMillis(CLIP_SECONDS * SECOND))
        assertEquals(EXPIRED, clipboard.seconds)
        assertTrue(clipboard.showExpired)
        assertFalse(clipboard.manager.hasPrimaryClip())
        looper.idleFor(Duration.ofMillis(CLIPBOARD_EXPIRY_HOLD_MILLIS))
        assertFalse(clipboard.showExpired)

        clipboard.copy(TEST_SECRET)
        clipboard.clear()
        assertEquals(EXPIRED, clipboard.seconds)
        assertFalse(clipboard.showExpired)
    }

    @Test fun reconfiguringUsesTheOriginalCopyTimeAndNeverClearsAReplacement() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val looper = shadowOf(Looper.getMainLooper())
        val shortest = CLIPBOARD_CLEAR_SECONDS_RANGE.first
        val longest = CLIPBOARD_CLEAR_SECONDS_RANGE.last
        clipboard.copy(TEST_SECRET)
        looper.idleFor(Duration.ofMillis(shortest * SECOND))
        clipboard.configure(longest)
        assertEquals(longest - shortest, clipboard.seconds)
        assertEquals(longest, clipboard.timeoutSeconds)
        clipboard.configure(shortest)
        assertEquals(EXPIRED, clipboard.seconds)
        assertFalse(clipboard.manager.hasPrimaryClip())
        clipboard.configure(longest)
        clipboard.copy(TEST_SECRET)
        val clip = clipboard.manager.primaryClip!!
        val changed = ClipData.newPlainText(OTHER_CLIP_OWNER, OTHER_CLIP_OWNER)
        changed.description.extras = clip.description.extras
        clipboard.manager.setPrimaryClip(changed)
        looper.idleFor(Duration.ofMillis(shortest * SECOND))
        clipboard.configure(shortest)
        assertEquals(OTHER_CLIP_OWNER, clipboard.manager.primaryClipDescription!!.label)
    }

    @Test fun expiryRetriesWhenTheDescriptionBecomesAvailable() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val manager = clipboard.manager
        val shadow = Shadow.extract<BackgroundClipboardShadow>(manager)
        clipboard.copy(TEST_SECRET)
        assertNotNull(manager.primaryClipDescription)
        shadow.descriptionVisible = false

        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(CLIP_SECONDS * SECOND))

        assertNull(manager.primaryClipDescription)
        assertEquals(EXPIRED, clipboard.seconds)
        shadow.descriptionVisible = true
        assertNotNull(manager.primaryClipDescription)
        clipboard.refresh()
        assertFalse(manager.hasPrimaryClip())

        clipboard.copy(TEST_SECRET)
        shadow.descriptionVisible = false
        clipboard.clear()
        manager.setPrimaryClip(ClipData.newPlainText(OTHER_CLIP_OWNER, TEST_SECRET))
        shadow.descriptionVisible = true
        clipboard.refresh()
        assertEquals(OTHER_CLIP_OWNER, manager.primaryClipDescription!!.label)
    }

    @Test fun emptyClipboardWipesTokenAndDigestOnlyWhenWindowHasFocus() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val manager = clipboard.manager
        val shadow = Shadow.extract<BackgroundClipboardShadow>(manager)
        val tokenField = SecretClipboard::class.java.getDeclaredField("token").apply { isAccessible = true }
        val digestField = SecretClipboard::class.java.getDeclaredField("digest").apply { isAccessible = true }

        clipboard.setWindowFocus(false)
        clipboard.copy(TEST_SECRET)
        val backgroundDigest = digestField.get(clipboard) as ByteArray
        shadow.descriptionVisible = false
        clipboard.clear()
        assertNotNull(tokenField.get(clipboard))
        assertNotNull(digestField.get(clipboard))
        assertTrue(backgroundDigest.any { it != ERASED_ZERO })

        shadow.descriptionVisible = true
        clipboard.refresh()
        assertNull(tokenField.get(clipboard))
        assertNull(digestField.get(clipboard))
        assertTrue(backgroundDigest.all { it == ERASED_ZERO })

        clipboard.setWindowFocus(true)
        clipboard.copy(TEST_SECRET)
        val foregroundDigest = digestField.get(clipboard) as ByteArray
        shadow.descriptionVisible = false
        clipboard.clear()
        assertNull(tokenField.get(clipboard))
        assertNull(digestField.get(clipboard))
        assertTrue(foregroundDigest.all { it == ERASED_ZERO })
    }

    @Test fun activeSourceTracksOwnershipAndResetsOnOverwriteExpiryClearAndUnsourcedCopy() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val looper = shadowOf(Looper.getMainLooper())
        try {
            val passwordSource = accountPasswordSource(SAMPLE_ID)
            clipboard.copy(TEST_SECRET, passwordSource)
            assertEquals(passwordSource, clipboard.activeSource)

            val usernameSource = accountUsernameSource(SAMPLE_ID)
            clipboard.copy(TEST_USER, usernameSource)
            assertEquals(usernameSource, clipboard.activeSource)

            clipboard.clearSource(passwordSource)
            assertEquals(usernameSource, clipboard.activeSource)
            clipboard.clearSource(usernameSource)
            assertNull(clipboard.activeSource)

            clipboard.copy(TEST_SECRET, passwordSource)
            clipboard.copy(TEST_USER)
            assertNull(clipboard.activeSource)

            clipboard.copy(TEST_SECRET, passwordSource)
            clipboard.manager.setPrimaryClip(ClipData.newPlainText(OTHER_CLIP_OWNER, OTHER_CLIP_OWNER))
            assertNull(clipboard.activeSource)

            clipboard.copy(TEST_SECRET, passwordSource)
            looper.idleFor(Duration.ofMillis(CLIP_SECONDS * SECOND))
            assertNull(clipboard.activeSource)

            clipboard.copy(TEST_SECRET, passwordSource)
            clipboard.clear()
            assertNull(clipboard.activeSource)
        } finally {
            clipboard.dispose()
        }
    }

    @Test fun externalClipboardClearUnlatchesActiveSourceOnlyWhenFocused() {
        val clipboard = SecretClipboard(RuntimeEnvironment.getApplication())
        val manager = clipboard.manager
        val shadow = Shadow.extract<BackgroundClipboardShadow>(manager)
        try {
            val passwordSource = accountPasswordSource(SAMPLE_ID)
            clipboard.setWindowFocus(false)
            clipboard.copy(TEST_SECRET, passwordSource)
            shadow.descriptionVisible = false
            manager.clearPrimaryClip()
            assertEquals(passwordSource, clipboard.activeSource)

            clipboard.setWindowFocus(true)
            manager.clearPrimaryClip()
            assertNull(clipboard.activeSource)
        } finally {
            clipboard.dispose()
        }
    }

    private companion object {
        const val PROGRESS_TOLERANCE = 0.0001f
        const val EXPIRED = 0
        const val ERASED_ZERO: Byte = 0
        const val SAMPLE_ID = "acc-1"
        const val TEST_SECRET = "test clipboard secret"
        const val TEST_USER = "alice"
        const val OTHER_CLIP_OWNER = "another app"
    }
}

@Implements(ClipboardManager::class)
class BackgroundClipboardShadow : ShadowClipboardManager() {
    var descriptionVisible = true

    @Implementation
    override fun getPrimaryClipDescription(): ClipDescription? =
        if (descriptionVisible) super.getPrimaryClipDescription() else null
}
