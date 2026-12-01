package com.nazpass.ui

import android.app.Application
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import com.nazpass.engine.emptyVault
import com.nazpass.engine.fingerprint
import com.nazpass.engine.generateSecret
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlin.coroutines.coroutineContext

private const val IDLE_MINUTES = 5L
private const val SECONDS_PER_MINUTE = 60L
internal const val IDLE_TIMEOUT = IDLE_MINUTES * SECONDS_PER_MINUTE * SECOND
private const val ERASED = '\u0000'

internal class VaultSession(application: Application) : AndroidViewModel(application) {
    private val documents = VaultDocuments(application)
    val clipboard = SecretClipboard(application)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val handler = Handler(Looper.getMainLooper())
    private val timeout = Runnable { checkDeadline() }
    private var deadline = 0L
    private var job: Job? = null
    private var master = charArrayOf()
    private var workingKey: CharArray? = null
    private var generatorKey = charArrayOf()
    var navigation = WorkspaceState()
        private set

    var generation by mutableIntStateOf(0)
        private set
    var document by mutableStateOf(documents.recent())
        private set
    var creating by mutableStateOf(false)
        private set
    var vault by mutableStateOf<VaultData?>(null)
        private set
    var dirty by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf("")
    var keyRevision by mutableIntStateOf(0)
        private set
    var rememberKey by mutableStateOf(false)
        private set

    fun touch(): Boolean {
        if (checkDeadline()) return false
        deadline = SystemClock.elapsedRealtime() + IDLE_TIMEOUT
        handler.removeCallbacks(timeout)
        handler.postDelayed(timeout, IDLE_TIMEOUT)
        return true
    }

    fun checkDeadline(): Boolean {
        if (deadline == 0L || SystemClock.elapsedRealtime() < deadline) return false
        lock()
        notice = Ui.timedOut
        return true
    }

    fun select(uri: Uri?, create: Boolean) {
        if (uri == null || busy || vault != null) return
        try {
            document = documents.select(uri)
            creating = create
            generation++
            notice = ""
            touch()
        } catch (_: Exception) {
            notice = Ui.fileError
        }
    }

    fun generatorText(): String {
        keyRevision
        return generatorKey.concatToString()
    }

    fun keyFingerprint(): String {
        keyRevision
        return try { fingerprint(generatorKey) } catch (_: VaultError) { Ui.invalidKey }
    }

    fun changeGeneratorKey(text: String) {
        if (vault == null || busy || checkDeadline()) return
        generatorKey.fill(ERASED)
        generatorKey = text.toCharArray()
        keyRevision++
        if (rememberKey) updateRemembered()
    }

    fun rememberGeneratorKey(enabled: Boolean) {
        if (vault == null || busy || checkDeadline()) return
        rememberKey = enabled
        updateRemembered()
    }

    private fun updateRemembered() {
        edit { it.copy(savedKey2 = if (rememberKey) generatorText() else "") }
    }

    fun edit(change: (VaultData) -> VaultData): Boolean {
        val current = vault ?: return false
        if (busy || checkDeadline()) return false
        val updated = change(current)
        if (updated != current) {
            vault = updated
            dirty = true
            notice = ""
        }
        return true
    }

    fun commitNote(): Boolean {
        val draft = navigation.noteDraft ?: return true
        val committed = edit { data ->
            if (draft.changed) data.copy(notes = data.notes.replace(draft.original.copy(content = draft.text))) else data
        }
        if (committed) navigation.noteDraft = null
        return committed
    }

    fun open(password: String, confirmation: String) {
        val target = document ?: return
        if (busy || vault != null || password.isEmpty()) return
        val create = creating
        if (create && password != confirmation) {
            notice = Ui.mismatch
            return
        }
        run(password.toCharArray(), { key, active ->
            if (create) emptyVault().also { documents.write(target, key, it, true, active) }
            else documents.read(target, key)
        }) { data, key ->
            master = key.copyOf()
            generatorKey.fill(ERASED)
            generatorKey = data.savedKey2.toCharArray()
            keyRevision++
            rememberKey = data.savedKey2.isNotEmpty()
            vault = data
            creating = false
            documents.remember(target)
        }
    }

    fun save() = write(null)

    fun copy(value: String) {
        if (vault != null && touch()) clipboard.copy(value)
    }

    fun rotate(current: String, replacement: String, confirm: String): Boolean {
        val typed = current.toCharArray()
        val correct = try { typed.contentEquals(master) } finally { typed.fill(ERASED) }
        notice = when {
            !correct -> Ui.wrongKey
            replacement.isEmpty() -> Ui.enterKey
            replacement != confirm -> Ui.mismatch
            else -> ""
        }
        if (notice.isNotEmpty()) return false
        write(replacement)
        return true
    }

    private fun write(replacement: String?) {
        val target = document ?: return
        if (!commitNote()) return
        val snapshot = vault ?: return
        val rotating = replacement != null
        run(replacement?.toCharArray() ?: master.copyOf(), { key, active ->
            documents.write(target, key, snapshot, false, active)
        }) { _, key ->
            if (rotating) {
                master.fill(ERASED)
                master = key.copyOf()
            }
            dirty = false
            notice = if (rotating) Ui.rotated else Ui.vaultSaved
        }
    }

    fun generate(recipe: Recipe, accept: (String) -> Unit) {
        if (vault == null) return
        run(generatorKey.copyOf(), { key, _ ->
            generateSecret(key, recipe.label, recipe.login, recipe.version, recipe.mode, recipe.config)
        }) { password, _ -> accept(password) }
    }

    private fun <T> run(key: CharArray, work: (CharArray, () -> Unit) -> T, done: (T, CharArray) -> Unit) {
        if (busy || !touch()) {
            key.fill(ERASED)
            return
        }
        busy = true
        notice = ""
        workingKey = key
        val started = generation
        job = scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    val context = coroutineContext
                    io.withLock { work(key) { context.ensureActive() } }
                }
                if (started == generation && !checkDeadline()) done(result, key)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                if (started == generation) notice = when (failure) {
                    is VaultError -> failure.message ?: Ui.fileError
                    is IllegalStateException -> if (failure.message == Ui.chooseEmpty) Ui.chooseEmpty else Ui.fileError
                    else -> Ui.fileError
                }
            } finally {
                key.fill(ERASED)
                if (started == generation) {
                    workingKey = null
                    busy = false
                    job = null
                }
            }
        }
    }

    fun lock() {
        generation++
        handler.removeCallbacks(timeout)
        deadline = 0L
        job?.cancel()
        job = null
        workingKey?.fill(ERASED)
        workingKey = null
        master.fill(ERASED)
        generatorKey.fill(ERASED)
        generatorKey = charArrayOf()
        keyRevision++
        rememberKey = false
        vault = null
        navigation = WorkspaceState()
        creating = false
        dirty = false
        busy = false
        notice = ""
        clipboard.clear()
    }

    override fun onCleared() {
        lock()
        scope.cancel()
    }

    private companion object {
        val io = Mutex()
    }
}
