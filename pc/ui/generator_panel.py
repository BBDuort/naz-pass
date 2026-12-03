"""Generator settings, vault presets and live pool-size estimates."""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QGridLayout,
    QLineEdit, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from . import engine
from .theme import TOKENS
from .transitions import FadeStack, FadeTabs
from .widgets import StyledComboBox, StyledSpinBox, add_button, confirm, make_line_edit


BUILTINS = (
    ("Standard (16)", "password", {}),
    ("Max Entropy (24)", "password", {"length": 24}),
    ("No Look-Alikes (16)", "password", {"exclude_lookalikes": True}),
    ("Alphanumeric (16)", "password", {"symbols": False}),
    ("Memorable Passphrase", "passphrase", {}),
    ("6-Digit PIN", "pin", {}),
)
PRESET_MIN_CONTENTS_LENGTH = 9


class GeneratorPanel(QWidget):
    changed = pyqtSignal()
    presets_changed = pyqtSignal()
    message = pyqtSignal(str)

    def __init__(self, presets):
        super().__init__()
        self.presets = presets
        self.controls = {}
        self.loading = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        row = QHBoxLayout()
        self.mode = StyledComboBox()
        self.mode.setAccessibleName("Generator mode")
        row.addWidget(self.mode)
        self.preset = StyledComboBox()
        self.preset.setProperty("badge", True)
        self.preset.setAccessibleName("Generation preset")
        self.preset.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset.setMinimumContentsLength(PRESET_MIN_CONTENTS_LENGTH)
        row.addWidget(self.preset, 1)
        add_button(row, "Save Preset", self.save_preset)
        self.remove = add_button(row, "Delete Preset", self.delete_preset)
        layout.addLayout(row)
        self.stack = FadeStack()
        layout.addWidget(self.stack)
        for mode, name in (("password", "Password"), ("pattern", "Pattern"),
                           ("passphrase", "Passphrase"), ("pin", "PIN")):
            self.mode.addItem(name, mode)
            self.controls[mode] = {}
            page = QWidget()
            fields = QFormLayout(page)
            fields.setContentsMargins(*TOKENS["no_margins"])
            if mode == "password":
                rules = FadeTabs()
                rules.setProperty("compact", True)
                fields.addRow(rules)
                pool_page = QWidget()
                grid = QGridLayout(pool_page)
                grid.setContentsMargins(*TOKENS["form_margins"])
                grid.addWidget(QLabel("Length"), 0, 0)
                grid.addWidget(self.make_control(mode, "length", "Length", engine.LIMITS["password_length"]), 0, 1)
                first = self.make_control(mode, "start_with_letter", "Start with letter")
                first.setText("Start with letter")
                grid.addWidget(first, 0, 2, 1, 2)
                for i, pool in enumerate(engine.POOLS):
                    rule = self.make_control(mode, pool, pool.title())
                    rule.setText(pool.title())
                    minimum = self.make_control(mode, f"min_{pool}", f"Minimum {pool}", engine.LIMITS["min_pool"])
                    minimum.setPrefix("Min ")
                    rule.toggled.connect(minimum.setEnabled)
                    grid.addWidget(rule, 1 + i // 2, (i % 2) * 2)
                    grid.addWidget(minimum, 1 + i // 2, (i % 2) * 2 + 1)
                rules.addTab(pool_page, "Length && pools")
                options = QWidget()
                fields = QFormLayout(options)
                fields.setContentsMargins(*TOKENS["form_margins"])
                rules.addTab(options, "Symbols && exclusions")
            if mode == "pattern":
                self.add_control(fields, mode, "pattern", "Pattern Blueprint")
                hint = QLabel("U uppercase · l lowercase · d digit · S symbol")
                fields.addRow(hint)
            if mode in ("password", "pattern"):
                self.add_control(fields, mode, "custom_symbols", "Custom Symbols")
                self.add_control(fields, mode, "exclude_chars", "Exclude Chars")
                self.add_control(fields, mode, "exclude_lookalikes",
                                 f"Exclude Look-Alikes ({engine.LOOKALIKE_CHARACTERS})")
            if mode == "passphrase":
                self.add_control(fields, mode, "word_count", "Word Count", engine.LIMITS["word_count"])
                self.add_control(fields, mode, "separator", "Separator")
                self.add_control(fields, mode, "capitalize", "Capitalize")
                self.add_control(fields, mode, "append_number", "Append Number")
            if mode == "pin":
                self.add_control(fields, mode, "length", "PIN Length", engine.LIMITS["pin_length"])
                self.add_control(fields, mode, "no_repeats", "No Adjacent Repeats")
            self.stack.addWidget(page)
        self.entropy = QLabel()
        self.entropy.setProperty("mono", True)
        self.entropy.setWordWrap(True)
        self.entropy.setToolTip("Theoretical pool-size estimate. Password minima, starting-letter rules "
                                "and byte-mapping bias can reduce the effective entropy.")
        layout.addWidget(self.entropy)
        self.mode.currentIndexChanged.connect(self.show_mode)
        self.show_mode(self.mode.currentIndex())
        self.mode.currentIndexChanged.connect(self.refresh)
        self.preset.activated.connect(self.apply_preset)
        self.fill_presets()
        self.load("password", {})

    def show_mode(self, index):
        for i in range(self.stack.count()):
            policy = QSizePolicy.Policy.Preferred if i == index else QSizePolicy.Policy.Ignored
            self.stack.widget(i).setSizePolicy(QSizePolicy.Policy.Expanding, policy)
        self.stack.setCurrentIndex(index)
        self.stack.updateGeometry()

    def make_control(self, mode, key, label, limits=None):
        default = engine.DEFAULTS[mode][key]
        if isinstance(default, bool):
            widget = QCheckBox()
            widget.setChecked(default)
            signal = widget.toggled
        elif limits:
            widget = StyledSpinBox()
            widget.setRange(*limits)
            widget.setValue(default)
            signal = widget.valueChanged
        else:
            widget = make_line_edit(default, mono=key == "pattern")
            signal = widget.textChanged
        widget.setAccessibleName(label)
        signal.connect(self.refresh)
        self.controls[mode][key] = widget
        return widget

    def add_control(self, form, mode, key, label, limits=None):
        widget = self.make_control(mode, key, label, limits)
        if isinstance(widget, QCheckBox):
            widget.setText(label)
            form.addRow(widget)
        else:
            form.addRow(label, widget)

    def settings(self):
        mode = self.mode.currentData()
        config = {}
        for key, widget in self.controls[mode].items():
            if isinstance(widget, QCheckBox):
                config[key] = widget.isChecked()
            elif isinstance(widget, QSpinBox):
                config[key] = widget.value()
            else:
                config[key] = widget.text()
        return mode, config

    def load(self, mode, config, *, reset_modes=False):
        self.loading = True
        if reset_modes:
            for other, defaults in engine.DEFAULTS.items():
                if other != mode:
                    self.set_controls(other, defaults)
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.set_controls(mode, engine.DEFAULTS[mode] | config)
        self.loading = False
        self.refresh()

    def set_controls(self, mode, config):
        for key, value in config.items():
            widget = self.controls[mode][key]
            if isinstance(widget, QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QSpinBox):
                widget.setValue(value)
            else:
                widget.setText(value)

    def fill_presets(self):
        self.preset.clear()
        self.preset.addItem("Custom settings")
        for name, mode, config in BUILTINS:
            self.preset.addItem(name, (mode, engine.DEFAULTS[mode] | config))
        for preset in self.presets:
            mode = preset["mode"]
            self.preset.addItem(preset["name"], (mode, engine.DEFAULTS[mode] | preset["config"]))

    def preset_index(self, settings):
        return next((i for i in range(1, self.preset.count()) if self.preset.itemData(i) == settings), 0)

    def preset_name(self, mode, config):
        index = self.preset_index((mode, engine.DEFAULTS[mode] | config))
        return self.preset.itemText(index) if index else "Custom"

    def refresh(self):
        if self.loading:
            return
        mode, config = self.settings()
        try:
            bits, summary = engine.estimate_entropy(mode, config)
            self.entropy.setText(f"Entropy: {bits:.1f} bits · {summary}")
        except engine.VaultError as exc:
            self.entropy.setText(f"Entropy: — · {exc}")
        if self.preset.currentData() != (mode, config):
            self.preset.setCurrentIndex(self.preset_index((mode, config)))
        self.remove.setEnabled(self.preset.currentIndex() > len(BUILTINS))
        self.changed.emit()

    def apply_preset(self, index):
        if index:
            self.load(*self.preset.itemData(index))
        else:
            self.remove.setEnabled(False)

    def save_preset(self):
        mode, config = self.settings()
        try:
            engine.estimate_entropy(mode, config)
        except engine.VaultError as exc:
            self.message.emit(str(exc))
            return
        name, ok = QInputDialog.getText(self, "Save Preset", "Preset name")
        if not ok:
            return
        name = name.strip()
        if not name or any(self.preset.itemText(i).casefold() == name.casefold()
                           for i in range(self.preset.count())):
            self.message.emit("Enter a unique preset name.")
            return
        self.presets.append({"name": name, "mode": mode, "config": config})
        self.fill_presets()
        self.preset.setCurrentIndex(self.preset.count() - 1)
        self.refresh()
        self.presets_changed.emit()

    def delete_preset(self):
        index = self.preset.currentIndex() - len(BUILTINS) - 1
        if index >= 0 and confirm(self, "Delete preset?", f"Delete {self.preset.currentText()}?"):
            del self.presets[index]
            self.fill_presets()
            self.refresh()
            self.presets_changed.emit()

    def dispose(self):
        self.loading = True
        self.preset.clear()
        for widgets in self.controls.values():
            for widget in widgets.values():
                if isinstance(widget, QLineEdit):
                    widget.setText("")
