import json

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from . import engine
from .controls import ToggleSwitch
from .key2_profiles import ProfileManager
from .palettes import COLOR_TOKENS, DEFAULT_THEME, PRESETS, THEME_NAMES, supported_color
from .theme import TOKENS
from .widgets import PrivateNoteEdit, StyledComboBox, StyledSpinBox, add_button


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
        self.build_appearance(appearance, copy)
        self.build_session(session, change_key)
        self.profiles = ProfileManager(vault, copy)
        layout.addWidget(self.profiles, 1)
        self.setWidget(body)

    def build_appearance(self, layout, copy):
        section(layout, "Appearance")
        self.theme = StyledComboBox()
        self.theme.setAccessibleName("Theme")
        for theme, name in THEME_NAMES.items():
            self.theme.addItem(name, theme)
        stored = self.settings["theme"]
        self.theme.setCurrentIndex(self.theme.findData(stored if stored in THEME_NAMES else DEFAULT_THEME))
        self.theme.currentIndexChanged.connect(self.select_theme)
        self.theme.activated.connect(self.select_theme)
        layout.addWidget(self.theme)

        title = "Custom UI Color JSON"
        layout.addWidget(QLabel(title))
        self.colors = PrivateNoteEdit(copy)
        self.colors.setAccessibleName(title)
        self.colors.setProperty("mono", True)
        self.colors.setFixedHeight(TOKENS["settings_editor_height"])
        self.colors.setPlainText(json.dumps(self.settings["custom_colors"], ensure_ascii=False, separators=(",", ":")))
        layout.addWidget(self.colors)
        self.feedback = hint(layout, "")
        actions = QHBoxLayout()
        self.apply = add_button(actions, "Apply Colors", self.apply_colors)
        self.apply.setProperty("primary", True)
        self.reset = add_button(actions, "Reset Custom Colors", self.reset_colors)
        actions.addStretch()
        layout.addLayout(actions)
        hint(layout, "Available tokens · " + ", ".join(COLOR_TOKENS))
        layout.addStretch()
        self.colors.textChanged.connect(self.validate_colors)
        self.validate_colors()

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
        section(layout, "Vault security")
        self.change_key = add_button(layout, "Change Master Key", change_key)
        hint(layout, "Settings are stored inside this encrypted vault.")
        layout.addStretch()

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

    def update_setting(self, key, value):
        if self.settings[key] != value:
            self.settings[key] = value
            self.changed.emit(key)

    def select_theme(self):
        self.update_setting("theme", self.theme.currentData())

    def validate_colors(self):
        try:
            colors = engine.vault_json.parse_json(self.colors.toPlainText().encode("utf-8"))
            engine.vault_fields.read_settings({"custom_colors": colors})
        except json.JSONDecodeError as exc:
            message = f"Invalid JSON at line {exc.lineno}, column {exc.colno}."
        except (ValueError, RecursionError, OverflowError):
            message = "Use a JSON object with unique keys and string values."
        else:
            ignored = sum(not supported_color(key, value) for key, value in colors.items())
            if ignored:
                message = f"{ignored} ignored here. Use listed tokens and #RRGGBB values."
            else:
                example = json.dumps({"accent": PRESETS[DEFAULT_THEME]["accent"]})
                message = f"Use #RRGGBB values, for example {example}."
            self.feedback.setText(message)
            self.apply.setEnabled(colors != self.settings["custom_colors"])
            return colors
        self.feedback.setText(message)
        self.apply.setEnabled(False)
        return None

    def apply_colors(self):
        colors = self.validate_colors()
        if colors is not None:
            self.update_setting("custom_colors", colors)
            self.apply.setEnabled(False)

    def reset_colors(self):
        self.colors.setPlainText("{}")
        self.apply_colors()
