from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget,
)

from . import engine
from .controls import ToggleSwitch
from .key2_profiles import ProfileManager
from .theme_studio import ThemeStudio
from .theme import TOKENS
from .widgets import StyledSpinBox, add_button


def section(layout, title):
    label = QLabel(title)
    label.setProperty("section", True)
    layout.addWidget(label)


def hint(layout, text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("muted", True)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label


class HotkeyField(QLineEdit):
    def keyPressEvent(self, event):
        modifiers = Qt.KeyboardModifier
        names = [
            name for flag, name in (
                (modifiers.ControlModifier, "Ctrl"), (modifiers.AltModifier, "Alt"),
                (modifiers.ShiftModifier, "Shift"), (modifiers.MetaModifier, "Win"),
            ) if event.modifiers() & flag
        ]
        key = event.key()
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
            primary = f"F{key - Qt.Key.Key_F1 + 1}"
        elif Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            primary = chr(key)
        else:
            return super().keyPressEvent(event)
        if not names:
            return super().keyPressEvent(event)
        self.setText("+".join([*names, primary]))
        self.editingFinished.emit()


class SettingsView(QScrollArea):
    changed = pyqtSignal(str)

    def __init__(self, vault, copy, change_key):
        super().__init__()
        self.settings = vault["settings"]
        self.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("settingsBody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(*TOKENS["settings_margins"])
        layout.setSpacing(TOKENS["settings_spacing"])
        columns = QHBoxLayout()
        layout.addLayout(columns)
        columns.setSpacing(TOKENS["settings_column_spacing"])
        appearance, session = QVBoxLayout(), QVBoxLayout()
        for column in (appearance, session):
            column.setSpacing(TOKENS["settings_spacing"])
            columns.addLayout(column, 1)
        section(appearance, "Appearance")
        self.studio = ThemeStudio(self.settings, copy)
        self.studio.changed.connect(self.changed)
        appearance.addWidget(self.studio)
        self.reveal_animation = ToggleSwitch("Decryption Reveal Animation")
        self.reveal_animation.setChecked(
            self.settings.get("reveal_animation", engine.vault_fields.DEFAULT_REVEAL_ANIMATION)
        )
        self.reveal_animation.toggled.connect(self.set_reveal_animation)
        appearance.addWidget(self.reveal_animation)
        appearance.addStretch()
        self.build_session(session, change_key)
        self.profiles = ProfileManager(vault, copy)
        layout.addWidget(self.profiles, 1)
        self.setWidget(body)

    def build_session(self, layout, change_key):
        section(layout, "Saving")
        self.auto_save = ToggleSwitch("Auto-Save")
        self.auto_save.setChecked(self.settings["auto_save"])
        self.auto_save.toggled.connect(lambda enabled: self.update_setting("auto_save", enabled))
        layout.addWidget(self.auto_save)
        self.save_hint = hint(layout, "")
        self.auto_save.toggled.connect(self.update_save_hint)
        self.update_save_hint()
        section(layout, "Session timers")
        timers = QFormLayout()
        timers.setSpacing(TOKENS["settings_spacing"])
        fields = engine.vault_fields
        self.idle_lock = self.timer_field("idle_lock_minutes", fields.IDLE_LOCK_MINUTES_RANGE, " min")
        self.clipboard_clear = self.timer_field(
            "clipboard_clear_seconds", fields.CLIPBOARD_CLEAR_SECONDS_RANGE, " sec",
        )
        timers.addRow("Idle Auto-Lock", self.idle_lock)
        timers.addRow("Clipboard Auto-Clear", self.clipboard_clear)
        layout.addLayout(timers)
        section(layout, "Global Auto-Type")
        self.hotkey = HotkeyField(self.settings.get("auto_type_hotkey", fields.DEFAULT_AUTO_TYPE_HOTKEY))
        self.hotkey.setAccessibleName("Global Auto-Type hotkey")
        self.hotkey.setPlaceholderText("Press a shortcut or type it and press Enter")
        self.hotkey.editingFinished.connect(lambda: self.set_hotkey(self.hotkey.text()))
        layout.addWidget(self.hotkey)
        shortcuts = QHBoxLayout()
        self.reset_hotkey = add_button(shortcuts, "Reset to Default", lambda: self.set_hotkey(fields.DEFAULT_AUTO_TYPE_HOTKEY))
        self.disable_hotkey = add_button(shortcuts, "Disable", lambda: self.set_hotkey(""))
        layout.addLayout(shortcuts)
        self.hotkey_status = hint(layout, "")
        self.hotkey_error = hint(layout, "")
        self.hotkey_error.setProperty("invalid", True)
        self.hotkey_error.hide()
        section(layout, "Vault security")
        self.protect_screenshots = ToggleSwitch("Protect Screenshots")
        self.protect_screenshots.setChecked(self.settings["protect_screenshots"])
        self.protect_screenshots.toggled.connect(lambda enabled: self.update_setting("protect_screenshots", enabled))
        layout.addWidget(self.protect_screenshots)
        self.change_key = add_button(layout, "Change Master Key", change_key)
        hint(layout, "Settings are stored inside this encrypted vault.")
        layout.addStretch()

    def set_hotkey(self, value):
        fields = engine.vault_fields
        previous = self.settings.get("auto_type_hotkey", fields.DEFAULT_AUTO_TYPE_HOTKEY)
        try:
            shortcut = fields.normalize_hotkey(value)
        except engine.VaultError as error:
            self.hotkey.setText(previous)
            self.hotkey_error.setText(f"{error} Shortcut unchanged.")
            self.hotkey_error.show()
            return
        self.hotkey_error.hide()
        self.hotkey.setText(shortcut)
        if shortcut != previous:
            if shortcut == fields.DEFAULT_AUTO_TYPE_HOTKEY:
                self.settings.pop("auto_type_hotkey", None)
            else:
                self.settings["auto_type_hotkey"] = shortcut
            self.changed.emit("auto_type_hotkey")

    def update_save_hint(self):
        if self.auto_save.isChecked():
            self.save_hint.setText("Use Save Entry to keep account edits. Ctrl+S saves the vault at any time.")
        else:
            self.save_hint.setText("Press Ctrl+S to save this change and any future edits.")

    def timer_field(self, key, bounds, suffix):
        field = StyledSpinBox()
        field.setRange(*bounds)
        field.setSuffix(suffix)
        field.setValue(self.settings[key])
        field.valueChanged.connect(lambda value: self.update_setting(key, value))
        return field

    def set_reveal_animation(self, enabled):
        default = engine.vault_fields.DEFAULT_REVEAL_ANIMATION
        previous = self.settings.get("reveal_animation", default)
        if previous == enabled:
            return
        if enabled is default:
            self.settings.pop("reveal_animation", None)
        else:
            self.settings["reveal_animation"] = enabled
        self.changed.emit("reveal_animation")

    def update_setting(self, key, value):
        if self.settings[key] != value:
            self.settings[key] = value
            self.changed.emit(key)
