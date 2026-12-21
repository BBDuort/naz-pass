package com.nazpass.engine

import java.io.File
import java.util.concurrent.TimeUnit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class LiveVaultRoundTripTest {
    @get:Rule val temporary = TemporaryFolder()

    @Test
    fun pcAndroidPcPreservesDataAndFormattingAcrossKeyRotation() {
        val python = System.getenv("NAZPASS_PC_PYTHON").orEmpty()
        assumeTrue("Set NAZPASS_PC_PYTHON to the PC virtual environment's Python executable.", python.isNotEmpty())
        val vectors = File(requireNotNull(System.getProperty("nazpass.vectors"))).absoluteFile
        val specDirectory = requireNotNull(vectors.parentFile)
        val repo = requireNotNull(specDirectory.parentFile)
        val directory = temporary.root
        runPc(python, repo, directory, "generate")
        val pc = VaultCrypto.loadVault(File(directory, "pc.json"), ORIGINAL_KEY)
        val work = pc.accounts.children.single() as FolderNode
        val accounts = work.children.map { it as AccountNode }
        assertEquals(DEFAULTS.keys + MANUAL, accounts.map { it.mode }.toSet())
        val manual = accounts.single { it.mode == MANUAL }
        assertEquals(manual.customKey2, pc.resolveKey2(manual))
        assertTrue(manual.customKey2.isNotEmpty() && manual.key2ProfileId.isNotEmpty())
        assertTrue(pc.extras.isNotEmpty() && pc.settings.extras.isNotEmpty())
        assertTrue(pc.key2Profiles.first().extras.isNotEmpty() && work.extras.isNotEmpty())
        assertTrue(!pc.settings.protectScreenshots && pc.settings.customThemes.first().extras.isNotEmpty())
        assertTrue(pc.settings.revealAnimation)
        assertTrue(pc.settings.confirmPasswordCopy)
        assertTrue(REVEAL_ANIMATION_FIELD !in pc.settings.toJsonObject())
        assertTrue(CONFIRM_PASSWORD_COPY_FIELD !in pc.settings.toJsonObject())
        assertTrue(REVEAL_ANIMATION_FIELD !in pc.settings.extras)
        assertTrue(CONFIRM_PASSWORD_COPY_FIELD !in pc.settings.extras)
        assertTrue(accounts.first().explicitLegacyDerivation)
        for (account in accounts.filterNot { it.mode == MANUAL }) {
            assertEquals(account.password, generateSecret(pc.resolveKey2(account), account.label, account.identifier,
                account.version, account.mode, account.config, account.derivation))
        }
        val first = accounts.first()
        val updated = first.copy(customFields = listOf(first.customFields.single().copy(value = ANDROID_VALUE)))
        val journal = pc.notes.children.single() as FolderNode
        val note = (journal.children.single() as NoteNode).copy(content = ANDROID_NOTE)
        val edited = pc.copy(
            settings = pc.settings.copy(
                autoSave = true,
                protectScreenshots = !pc.settings.protectScreenshots,
                customThemes = listOf(pc.settings.customThemes.first().copy(name = ANDROID_THEME_NAME)) +
                    pc.settings.customThemes.drop(1),
                revealAnimation = false,
                confirmPasswordCopy = false,
            ),
            key2Profiles = listOf(pc.key2Profiles.first().copy(name = "Renamed on Android")) + pc.key2Profiles.drop(1),
            accounts = pc.accounts.copy(children = listOf(work.copy(children = listOf(updated) + accounts.drop(1)))),
            notes = pc.notes.copy(children = listOf(journal.copy(children = listOf(note)))),
        )
        val exchanged = File(directory, "android.json")
        VaultCrypto.saveVault(exchanged, ROTATED_KEY, edited)
        assertVaultError(INCORRECT_VAULT_KEY) { VaultCrypto.loadVault(exchanged, ORIGINAL_KEY) }
        runPc(python, repo, directory, "verify")
        val reloaded = VaultCrypto.loadVault(exchanged, ROTATED_KEY)
        assertEquals(edited, reloaded)
        val reset = reloaded.settings.copy(revealAnimation = true, confirmPasswordCopy = true).toJsonObject()
        assertTrue(REVEAL_ANIMATION_FIELD !in reset)
        assertTrue(CONFIRM_PASSWORD_COPY_FIELD !in reset)
    }

    private fun runPc(python: String, repo: File, directory: File, phase: String) {
        val log = File(directory, "$phase.log")
        val process = ProcessBuilder(python, "-B", "-m", "spec.round_trip", phase, directory.absolutePath)
            .directory(repo).redirectErrorStream(true).redirectOutput(log).start()
        if (!process.waitFor(PROCESS_TIMEOUT_SECONDS, TimeUnit.SECONDS)) {
            process.destroyForcibly()
            error("PC interoperability step timed out: $phase")
        }
        assertEquals(log.readText(), 0, process.exitValue())
    }

    private companion object {
        const val PROCESS_TIMEOUT_SECONDS = 30L
        const val ORIGINAL_KEY = "PC interoperability fixture key"
        const val ROTATED_KEY = "Android interoperability fixture key"
        const val ANDROID_VALUE = "Modified on Android 🔒"
        const val ANDROID_NOTE = "Updated on Android\r\nUnicode stays exact: 🔑\u2028e\u0301"
        const val ANDROID_THEME_NAME = "Studio Renamed on Android"
    }
}
