import json
from functools import partial

from PyQt6.QtCore import QSignalBlocker, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QColorDialog, QDialog, QGridLayout, QInputDialog, QLabel, QVBoxLayout, QWidget,
)

from . import engine
from .buttons import ActionButton, CopyButton, THEME_JSON_SOURCE
from .palettes import COLOR_TOKENS, DEFAULT_THEME, PRESETS, THEME_NAMES, resolve_colors, supported_color
from .theme import TOKENS, apply_theme
from .theme_swatches import PREVIEW_SIZE, Swatch, preview_icon
from .widgets import PrivateNoteEdit, StyledComboBox, confirm


JSON_INDENT = 2
CUSTOM = "Custom"
EDITOR_TITLE = "Custom UI Color JSON"
SAVE_THEME = "Save Theme"
UPDATE = "Update"
COPY_JSON = "Copy JSON"
SAVED = "Saved"


def pretty(colors):
    return json.dumps(colors, indent=JSON_INDENT, ensure_ascii=False)


def color_feedback(values):
    ignored = sum(not supported_color(key, value) for key, value in values.items())
    if ignored == 0:
        return "Valid color JSON."
    if ignored == 1:
        return "1 unsupported token or value will be ignored."
    return f"{ignored} unsupported tokens or values will be ignored."


class ThemeStudio(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, settings, copy, *, clipboard=None):
        super().__init__()
        self.settings = settings
        self.copy = copy
        self.clipboard = clipboard
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setTimerType(Qt.TimerType.PreciseTimer)
        self.debounce.setInterval(TOKENS["color_debounce_ms"])
        self.debounce.timeout.connect(self.apply_edit)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["settings_spacing"])
        self.theme = StyledComboBox()
        self.theme.setAccessibleName("Theme")
        self.theme.setIconSize(PREVIEW_SIZE)
        self.theme.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(self.theme)
        self.build_swatches(layout)
        self.build_editor(layout)
        self.build_actions(layout)
        self.refresh()
        self.theme.currentIndexChanged.connect(self.select_theme)
        self.theme.activated.connect(self.select_theme)
        self.colors.textChanged.connect(self.edited)

    def build_swatches(self, layout):
        strip = QGridLayout()
        self.swatches = {}
        for index, token in enumerate(COLOR_TOKENS):
            chip = Swatch(token)
            chip.clicked.connect(partial(self.pick, token))
            self.swatches[token] = chip
            row, column = divmod(index, TOKENS["swatch_columns"])
            strip.addWidget(chip, row, column)
        layout.addLayout(strip)

    def build_editor(self, layout):
        layout.addWidget(QLabel(EDITOR_TITLE))
        self.colors = PrivateNoteEdit(self.copy)
        self.colors.setAccessibleName(EDITOR_TITLE)
        self.colors.setProperty("mono", True)
        self.colors.setFixedHeight(TOKENS["settings_editor_height"])
        layout.addWidget(self.colors)
        self.feedback = QLabel()
        self.feedback.setProperty("muted", True)
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)

    def build_actions(self, layout):
        actions = QGridLayout()
        self.save_theme = CopyButton(self.save_new, SAVE_THEME, label=SAVE_THEME, result=SAVED)
        self.save_theme.setProperty("primary", True)
        self.update_theme = CopyButton(self.update_saved, UPDATE, label=UPDATE, result=SAVED)
        self.copy_json = CopyButton(
            self.copy_current, COPY_JSON, label=COPY_JSON, source=THEME_JSON_SOURCE, clipboard=self.clipboard,
        )
        self.rename = ActionButton("Rename")
        self.rename.clicked.connect(self.rename_saved)
        self.delete = ActionButton("Delete")
        self.delete.clicked.connect(self.delete_saved)
        self.delete.setProperty("danger", True)
        self.reset = ActionButton("Reset")
        self.reset.clicked.connect(self.reset_colors)
        for index, button in enumerate((self.save_theme, self.update_theme, self.copy_json,
                                        self.rename, self.delete, self.reset)):
            actions.addWidget(button, *divmod(index, TOKENS["studio_columns"]))
        layout.addLayout(actions)

    @property
    def themes(self):
        return self.settings["custom_themes"]

    @property
    def active(self):
        target = self.settings["theme"].lower()
        return next((item for item in self.themes if item["id"].lower() == target), None)

    def base(self):
        return resolve_colors(self.settings["theme"], custom_themes=self.themes)

    def resolved(self, overrides):
        colors = resolve_colors(self.settings["theme"], overrides, self.themes)
        return colors | {key: value for key, value in overrides.items() if key not in COLOR_TOKENS}

    def refresh(self):
        overrides = self.settings["custom_colors"]
        colors = self.resolved(overrides)
        active = self.active
        theme = self.settings["theme"]
        scale = self.devicePixelRatioF()
        with QSignalBlocker(self.theme):
            self.theme.clear()
            for key, title in THEME_NAMES.items():
                self.theme.addItem(preview_icon(PRESETS[key], scale), title, key)
            for item in self.themes:
                base = resolve_colors(item["id"], custom_themes=self.themes)
                self.theme.addItem(preview_icon(base, scale), item["name"], item["id"])
            if active is None and (theme not in PRESETS or overrides):
                self.theme.addItem(preview_icon(colors, scale), CUSTOM, None)
                self.theme.setCurrentIndex(self.theme.count() - 1)
            else:
                self.theme.setCurrentIndex(self.theme.findData(active["id"] if active else theme))
        for token, chip in self.swatches.items():
            chip.set_color(colors[token])
        text = pretty(colors)
        if text != self.colors.toPlainText():
            if self.clipboard is not None:
                self.clipboard.clear_clipboard_source(THEME_JSON_SOURCE)
            with QSignalBlocker(self.colors):
                self.colors.setPlainText(text)
        self.show_validation(overrides, color_feedback(overrides))

    def commit(self, key, **values):
        self.debounce.stop()
        changed = any(self.settings[name] != value for name, value in values.items())
        self.settings.update(values)
        if changed:
            self.changed.emit(key)
        self.refresh()
        return True

    def select_theme(self):
        theme = self.theme.currentData()
        if theme is not None:
            self.commit("theme", theme=theme, custom_colors={})

    def edited(self):
        self.debounce.stop()
        if self.clipboard is not None:
            self.clipboard.clear_clipboard_source(THEME_JSON_SOURCE)
        if self.validate_colors() is not None:
            self.debounce.start()

    def validate_colors(self):
        text = self.colors.toPlainText()
        base = self.base()
        pending = None
        try:
            values = engine.vault_json.parse_json(text.encode("utf-8"))
            engine.vault_fields.read_settings({"custom_colors": values})
        except json.JSONDecodeError as exc:
            message = f"Invalid JSON at line {exc.lineno}, column {exc.colno}."
        except (ValueError, RecursionError, OverflowError):
            message = "Use a JSON object with unique keys and string values."
        else:
            pending = {key: value for key, value in values.items()
                       if key not in base or base[key].lower() != value.lower()}
            message = color_feedback(values)
        self.show_validation(pending, message)
        return pending

    def show_validation(self, pending, message):
        self.pending = pending
        valid = pending is not None
        self.feedback.setText(message)
        for field in (self.colors, self.feedback):
            if field.property("invalid") != (not valid):
                field.setProperty("invalid", not valid)
                field.style().unpolish(field)
                field.style().polish(field)
                field.update()
        saved = self.active is not None
        self.save_theme.setEnabled(valid)
        self.update_theme.setEnabled(saved and bool(self.pending))
        self.rename.setEnabled(saved and valid)
        self.delete.setEnabled(saved)
        self.copy_json.setEnabled(valid)
        self.reset.setEnabled(bool(self.settings["custom_colors"]) or self.colors.toPlainText() != pretty(self.base()))
        for chip in self.swatches.values():
            chip.setEnabled(valid)

    def flush(self):
        if self.debounce.isActive():
            self.apply_edit()

    def apply_edit(self):
        if self.pending is not None:
            self.commit("custom_colors", custom_colors=self.pending)

    def reset_colors(self):
        self.commit("custom_colors", custom_colors={})

    def copy_current(self):
        return self.copy(pretty(self.resolved(self.pending)), source=THEME_JSON_SOURCE)

    def prompt_name(self, title, initial):
        name, accepted = QInputDialog.getText(self, title, "Name", text=initial)
        if accepted and name.strip():
            return name.strip()
        return None

    def save_new(self):
        name = self.prompt_name(SAVE_THEME, engine.next_custom_theme_name(self.themes))
        if not name:
            return False
        item = dict(id=engine.new_id(), name=name, colors=self.resolved(self.pending))
        return self.commit("custom_themes", custom_themes=[*self.themes, item], theme=item["id"], custom_colors={})

    def replace_active(self, item, overrides):
        themes = [item if old["id"] == item["id"] else old for old in self.themes]
        return self.commit("custom_themes", custom_themes=themes, custom_colors=overrides)

    def update_saved(self):
        active = self.active
        colors = active["colors"] | self.resolved(self.pending)
        return self.replace_active(active | dict(colors=colors), {})

    def rename_saved(self):
        active = self.active
        name = self.prompt_name("Rename", active["name"])
        if name:
            self.replace_active(active | dict(name=name), self.pending)

    def delete_saved(self):
        active = self.active
        if confirm(self, "Delete this theme?", active["name"]):
            themes = [item for item in self.themes if item is not active]
            self.commit("custom_themes", custom_themes=themes, theme=DEFAULT_THEME, custom_colors={})

    def pick(self, token):
        self.flush()
        chip = self.swatches[token]
        chip.active = True
        window = self.window()
        overrides = self.pending
        initial = self.resolved(overrides)[token]
        dialog = QColorDialog(QColor(initial), self)
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        dialog.setWindowTitle(token)

        def preview(value):
            if value.isValid() and self.settings:
                chip.set_color(value.name())
                apply_theme(window, self.settings | dict(custom_colors=overrides | {token: value.name()}))

        dialog.currentColorChanged.connect(preview)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        value = dialog.currentColor().name()
        dialog.deleteLater()
        if not self.settings:
            return
        chip.active = False
        chip.update()
        if not accepted or value == initial.lower():
            apply_theme(window, self.settings)
            chip.set_color(initial)
            return
        overrides = overrides | {token: value}
        if value == self.base()[token].lower():
            overrides.pop(token)
        self.commit("custom_colors", custom_colors=overrides)

    def dispose(self):
        self.debounce.stop()
        self.pending = None
        self.settings = None
        with QSignalBlocker(self.colors), QSignalBlocker(self.theme):
            self.colors.clear()
            self.theme.clear()
