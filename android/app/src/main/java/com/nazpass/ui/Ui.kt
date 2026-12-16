package com.nazpass.ui

import android.icu.lang.UCharacter
import com.nazpass.engine.*

internal fun String.caseFold() = UCharacter.foldCase(this, UCharacter.FOLD_CASE_DEFAULT)

internal val modes = mapOf(PASSWORD to "Password", PATTERN to "Pattern", PHRASE to "Passphrase", PIN to "PIN")
internal val builtins = listOf(
    PresetItem("Standard ($STANDARD_PASSWORD_LENGTH)", PASSWORD, emptyMap()),
    PresetItem("Max Entropy ($DEFAULT_PASSWORD_LENGTH)", PASSWORD, mapOf(LENGTH_KEY to DEFAULT_PASSWORD_LENGTH)),
    PresetItem("No Look-Alikes ($STANDARD_PASSWORD_LENGTH)", PASSWORD, mapOf(EXCLUDE_LOOKALIKES_KEY to true)),
    PresetItem("Alphanumeric ($STANDARD_PASSWORD_LENGTH)", PASSWORD, mapOf(SYMBOLS_KEY to false)),
    PresetItem("Memorable Passphrase", PHRASE, emptyMap()),
    PresetItem("$DEFAULT_PIN_LENGTH-Digit PIN", PIN, emptyMap()),
)
internal val settingLabels = mapOf(
    LENGTH_KEY to "Length", UPPER_KEY to "Uppercase", LOWER_KEY to "Lowercase",
    DIGITS_KEY to "Digits", SYMBOLS_KEY to "Symbols", CUSTOM_SYMBOLS_KEY to "Custom symbols",
    EXCLUDE_CHARS_KEY to "Exclude characters", EXCLUDE_LOOKALIKES_KEY to "Exclude look-alikes",
    START_WITH_LETTER_KEY to "Start with letter", minimumKey(UPPER_KEY) to "Minimum uppercase",
    minimumKey(LOWER_KEY) to "Minimum lowercase", minimumKey(DIGITS_KEY) to "Minimum digits",
    minimumKey(SYMBOLS_KEY) to "Minimum symbols",
    PATTERN_KEY to "Pattern blueprint", WORD_COUNT_KEY to WORD_COUNT_LABEL, SEPARATOR_KEY to "Separator",
    CAPITALIZE_KEY to "Capitalize", APPEND_NUMBER_KEY to "Append number", NO_REPEATS_KEY to "No adjacent repeats",
)

internal object Ui {
    const val addItem = "Add item"
    const val emptyNotes = "Tap + to add a note or folder."
    const val emptyAccounts = "Tap + to add an entry or folder."
    const val itemActions = "Item actions"
    fun itemCount(count: Int) = if (count == 1) "1 item" else "$count items"
    fun folderDisclosure(name: String, expanded: Boolean) = if (expanded) "Collapse $name" else "Expand $name"
    const val app = "NazPass"
    const val open = "Open existing vault"
    const val create = "Create new vault"
    const val unlock = "Unlock vault"
    const val createVault = "Create vault"
    const val noFile = "No vault selected"
    const val forgetRecent = "Clear recent vault"
    const val recentCleared = "Remembered vault selection cleared."
    const val master = "Vault master key (Key 1)"
    const val confirmKey = "Confirm master key"
    const val currentKey = "Current master key"
    const val newKey = "New master key"
    const val wrongKey = "Current master key is incorrect."
    const val mismatch = "The master keys do not match."
    const val enterKey = "Enter a new master key."
    const val invalidKey = "Invalid key text"
    const val untitled = "(untitled)"
    const val fileError = "Could not access the vault. Check the document and its permissions."
    const val documentSizeMismatch = "The document provider saved an unexpected number of bytes. Vault save failed."
    const val documentContentMismatch = "The document provider changed the saved bytes. Vault save failed."
    const val documentChanged = "The vault document changed. Reopen it before saving."
    const val documentRestoreFailed = "Vault save failed and the previous document could not be restored. An encrypted recovery copy was kept."
    const val recoveredDocument = "Opened the encrypted recovery copy. Save to repair the vault document."
    const val chooseEmpty = "Choose a new, empty document to create a vault."
    fun timedOut(minutes: Int) = "Vault locked after $minutes ${if (minutes == 1) "minute" else "minutes"} of inactivity."
    val timedOut = timedOut(DEFAULT_IDLE_MINUTES)
    const val changeOperation = "Key 1 change"
    const val saveOperation = "Vault save"
    fun cancelled(prefix: String, operation: String) = "$prefix $operation was cancelled before commit."
    fun finishing(prefix: String) = "$prefix Vault save is finishing."
    const val locked = "Vault locked."
    const val sameKey = "The new Key 1 must differ from the current Key 1."
    const val saveFailed = "Vault save failed. Unlock with the previous Key 1."
    const val saveUnverified = "Vault save failed. The active Key 1 could not be verified."
    const val lockedRotating = "Vault locked. Waiting for the Key 1 change to finish."
    const val lockedRotated = "Master key changed. Unlock with the new Key 1."
    const val lockedRotationFailed = "The Key 1 change failed. Unlock with the previous Key 1."
    const val lockedRotationUnverified = "The vault could not be restored. The active Key 1 could not be verified."
    fun timedOutRotating(minutes: Int) = "${timedOut(minutes)} Waiting for the Key 1 change to finish."
    val timedOutRotating = timedOutRotating(DEFAULT_IDLE_MINUTES)
    fun timedOutRotated(minutes: Int) = "${timedOut(minutes)} Unlock with the new Key 1."
    val timedOutRotated = timedOutRotated(DEFAULT_IDLE_MINUTES)
    fun timedOutRotationFailed(minutes: Int) = "${timedOut(minutes)} The Key 1 change failed. Unlock with the previous Key 1."
    val timedOutRotationFailed = timedOutRotationFailed(DEFAULT_IDLE_MINUTES)
    fun timedOutRotationUnverified(minutes: Int) = "${timedOut(minutes)} The vault could not be restored. The active Key 1 could not be verified."
    const val rotate = "Change Master Key"
    const val rotated = "Master key changed and vault saved."
    const val vaultSaved = "Vault saved."
    const val saved = "Saved"
    const val unsaved = "Unsaved"
    const val draft = "Entry draft"
    const val save = "Save"
    const val saveVault = "Save Vault"
    const val saving = "Saving…"
    const val lock = "Lock"
    const val lockConfirmation = "Are you sure you want to lock?"
    const val lockDiscardsChanges = "Unsaved changes will be discarded."
    const val theme = "Theme"
    const val vaultSettings = "Settings"
    const val appearance = "Appearance"
    const val colorJson = "Custom UI Color JSON"
    const val applyColors = "Apply Colors"
    const val resetColors = "Reset Custom Colors"
    const val duplicateColor = "Each color token can appear only once."
    const val invalidColorJson = "Invalid JSON. Check the quotes, commas and braces."
    const val invalidColors = "Enter a JSON object with string values."
    val colorHint = "Use #RRGGBB for " + Token.entries.joinToString { it.field } + "."
    fun colorFeedback(ignored: Int) = when (ignored) {
        0 -> "Valid color JSON."
        1 -> "1 unsupported token or value will be ignored."
        else -> "$ignored unsupported tokens or values will be ignored."
    }
    const val savingSection = "Saving"
    const val autoSave = "Auto-Save"
    const val automaticHint = "Changes save in the background. Notepad saves after a pause in typing."
    const val manualHint = "Use Save or Ctrl+S to keep changes, including this setting."
    const val pausedHint = "Auto-Save paused. Retry with Save Vault or Ctrl+S."
    const val timers = "Session Timers"
    const val idle = "Idle Auto-Lock (minutes)"
    const val clipboard = "Clipboard Auto-Clear (seconds)"
    const val security = "Vault Security"
    fun timerRange(range: IntRange) = "Enter a whole number from ${range.first} to ${range.last}."
    const val options = "Vault options"
    const val accounts = ACCOUNTS_ROOT_NAME
    const val notes = "Notepad"
    const val newEntry = "New entry"
    const val newFolder = "New folder"
    const val newNote = "New note"
    const val name = "Name"
    const val rename = "Rename"
    const val edit = "Edit entry"
    const val move = "Move"
    const val earlier = "Move earlier"
    const val later = "Move later"
    const val noDestination = "No other folder can hold this item."
    const val delete = "Delete"
    const val clear = "Clear clipboard"
    const val copy = "Copy"
    const val back = "Back"
    const val cancel = "Cancel"
    const val discard = "Discard"
    const val discardChanges = "Discard unsaved changes?"
    const val deleteItem = "Delete this item and its contents?"
    const val search = "Search accounts"
    const val noResults = "No matching accounts."
    const val selectItem = "Select an item to view its details."
    const val noteText = "Note content"
    const val label = "Service / label"
    const val login = "Primary login / identifier"
    const val version = "Version"
    const val changeVersion = "Change version"
    const val accountNote = "Account note"
    const val fieldName = "Field name"
    const val fieldValue = "Field value"
    const val addField = "Add field"
    const val removeField = "Remove field"
    const val addLogin = "Add identifier"
    const val removeLogin = "Remove identifier"
    const val logins = "Saved identifiers"
    const val details = "Details"
    const val rules = "Password & rules"
    const val key2 = "Generator key (Key 2)"
    const val remember = "Remember Key 2 in encrypted vault"
    const val mode = "Generator mode"
    const val preset = "Generation preset"
    const val savePreset = "Save preset"
    const val deletePreset = "Delete preset"
    const val custom = "Custom settings"
    const val generate = "Generate password"
    const val password = "Generated password"
    const val storedPassword = "Stored password"
    const val saveEntry = "Save entry"
    const val show = "Show"
    const val hide = "Hide"
    const val patternHint = "U uppercase · l lowercase · d digit · S symbol"
    const val settings = "Generator settings"
    const val lengthAndPools = "Length & pools"
    const val symbolsAndExclusions = "Symbols & exclusions"
    const val pathSeparator = " / "
    fun expires(seconds: Int) = "Clipboard clears in ${seconds}s"
    fun fingerprint(value: String) = "Fingerprint  $value"
    const val depth = TREE_DEPTH_ERROR
    fun entropy(bits: Double, summary: String) = "%.1f bits · %s".format(bits, summary)
    private val poolLabels = mapOf(UPPER_KEY to "A–Z", LOWER_KEY to "a–z", DIGITS_KEY to "0–9", SYMBOLS_KEY to "#")
    const val wordPool = "Words"
    const val noEntropy = "Entropy unavailable"
    const val unavailable = "—"
    fun versionBadge(version: Number) = "v$version"
    fun characters(count: Any) = "$count characters"
    fun words(count: Any) = "$count words"
    fun estimatedBits(bits: Double) = "≈ %.1f bits".format(bits)
    fun poolSummary(pools: List<String>) = pools.joinToString(" · ") { poolLabels[it] ?: it }.ifEmpty { "No character pools" }
    fun invalidNumericInput(label: String) = "Enter a valid integer for $label."
    fun numericRange(label: String, range: IntRange) = "$label must be between ${range.first} and ${range.last}."
}
