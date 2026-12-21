from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QGridLayout,
    QLineEdit, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from . import engine
from .controls import EntropyGauge, ToggleSwitch
from .recipe_presentation import BUILTINS, CUSTOM_PRESET_INDEX, MODE_NAMES, describe_recipe, preset_options
from .theme import TOKENS
from .transitions import FadeStack
from .widgets import CollapsibleSection, StyledComboBox, StyledSpinBox, add_button, confirm, editor_row, make_line_edit


USER_PRESET_START = CUSTOM_PRESET_INDEX + 1 + len(BUILTINS)
PRESET_MIN_CONTENTS_LENGTH = 9
POOL_PAIRS_PER_ROW = 2
POOL_PAIR_COLUMNS = 2
ADVANCED_TITLE = "Advanced Rules"
MODE_TITLE = "Mode"
PRESET_TITLE = "Preset"
SAVE_PRESET = "Save Preset"
DELETE_PRESET = "Delete Preset"


class GeneratorPanel(QWidget):
    changed = pyqtSignal()
    presets_changed = pyqtSignal()
    message = pyqtSignal(str)

    def __init__(self, presets):
        super().__init__()
        self.presets = presets
        self.controls = {}
        self.config_extras = {}
        self.loading = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["form_spacing"])
        row, _ = editor_row(layout, MODE_TITLE)
        self.mode = StyledComboBox()
        self.mode.setAccessibleName(MODE_TITLE)
        self.mode.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for mode, name in MODE_NAMES.items():
            self.mode.addItem(name, mode)
        row.addWidget(self.mode)
        row, self.preset_label = editor_row(layout, PRESET_TITLE)
        self.preset = StyledComboBox()
        self.preset.setProperty("badge", True)
        self.preset.setAccessibleName(PRESET_TITLE)
        self.preset.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset.setMinimumContentsLength(PRESET_MIN_CONTENTS_LENGTH)
        row.addWidget(self.preset, 1)
        self.entropy = QLabel()
        self.entropy.setProperty("mono", True)
        self.entropy.setTextFormat(Qt.TextFormat.PlainText)
        self.entropy.setWordWrap(True)
        self.entropy.setToolTip("Theoretical pool-size estimate. Password minima, starting-letter rules "
                                "and byte-mapping bias can reduce the effective entropy.")
        layout.addWidget(self.entropy)
        self.gauge = EntropyGauge()
        layout.addWidget(self.gauge)
        self.advanced = CollapsibleSection(ADVANCED_TITLE)
        self.advanced.setParent(self)
        self.advanced.content.setContentsMargins(*TOKENS["no_margins"])
        self.stack = FadeStack()
        self.advanced.content.addWidget(self.stack)
        self.build_pages()
        actions = QHBoxLayout()
        add_button(actions, SAVE_PRESET, self.save_preset)
        self.remove = add_button(actions, DELETE_PRESET, self.delete_preset)
        actions.addStretch()
        self.advanced.content.addLayout(actions)
        self.mode.currentIndexChanged.connect(self.show_mode)
        self.show_mode(self.mode.currentIndex())
        self.mode.currentIndexChanged.connect(self.refresh)
        self.preset.activated.connect(self.apply_preset)
        self.fill_presets()
        self.load("password", {})

    def build_pages(self):
        for mode in MODE_NAMES:
            if mode == engine.MANUAL:
                continue
            self.controls[mode] = {}
            page = QWidget()
            fields = QFormLayout(page)
            fields.setContentsMargins(*TOKENS["no_margins"])
            fields.setSpacing(TOKENS["form_spacing"])
            if mode == "password":
                grid = QGridLayout()
                grid.setSpacing(TOKENS["form_spacing"])
                fields.addRow(grid)
                grid.addWidget(QLabel("Length"), 0, 0)
                grid.addWidget(self.make_control(mode, "length", "Length", engine.LIMITS["password_length"]), 0, 1)
                first = self.make_control(mode, "start_with_letter", "Start with letter")
                first.setText("Start with letter")
                grid.addWidget(first, 0, POOL_PAIR_COLUMNS, 1, POOL_PAIR_COLUMNS)
                for i, pool in enumerate(engine.POOLS):
                    rule = self.make_control(mode, pool, pool.title())
                    rule.setText(pool.title())
                    minimum = self.make_control(mode, f"min_{pool}", f"Minimum {pool}", engine.LIMITS["min_pool"])
                    minimum.setPrefix("Min ")
                    rule.toggled.connect(minimum.setEnabled)
                    row, pair = divmod(i, POOL_PAIRS_PER_ROW)
                    column = pair * POOL_PAIR_COLUMNS
                    grid.addWidget(rule, row + 1, column)
                    grid.addWidget(minimum, row + 1, column + 1)
            if mode == "pattern":
                self.add_control(fields, mode, "pattern", "Pattern blueprint")
                hint = QLabel("U uppercase · l lowercase · d digit · S symbol")
                hint.setWordWrap(True)
                fields.addRow(hint)
            if mode in ("password", "pattern"):
                self.add_control(fields, mode, "custom_symbols", "Custom symbols")
                self.add_control(fields, mode, "exclude_chars", "Exclude characters")
                self.add_control(fields, mode, "exclude_lookalikes",
                                 f"Exclude look-alikes ({engine.LOOKALIKE_CHARACTERS})")
            if mode == "passphrase":
                self.add_control(fields, mode, "word_count", "Word count", engine.LIMITS["word_count"])
                self.add_control(fields, mode, "separator", "Separator")
                self.add_control(fields, mode, "capitalize", "Capitalize")
                self.add_control(fields, mode, "append_number", "Append number")
            if mode == "pin":
                self.add_control(fields, mode, "length", "PIN length", engine.LIMITS["pin_length"])
                self.add_control(fields, mode, "no_repeats", "No adjacent repeats")
            self.stack.addWidget(page)

    def show_mode(self, index):
        for widget in (self.preset_label, self.preset, self.entropy, self.gauge, self.advanced):
            widget.setVisible(not self.manual)
        if self.manual:
            return
        for i in range(self.stack.count()):
            policy = QSizePolicy.Policy.Preferred if i == index else QSizePolicy.Policy.Ignored
            self.stack.widget(i).setSizePolicy(QSizePolicy.Policy.Expanding, policy)
        self.stack.setCurrentIndex(index)
        self.stack.updateGeometry()

    @property
    def manual(self):
        return self.mode.currentData() == engine.MANUAL

    def make_control(self, mode, key, label, limits=None):
        default = engine.DEFAULTS[mode][key]
        if isinstance(default, bool):
            widget = ToggleSwitch()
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
        for key, widget in self.controls.get(mode, {}).items():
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
            self.advanced.set_expanded(False)
            for other, defaults in engine.DEFAULTS.items():
                if other != mode:
                    self.set_controls(other, defaults)
            self.config_extras = {key: value for key, value in config.items() if key not in engine.DEFAULTS.get(mode, {})}
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.set_controls(mode, engine.DEFAULTS.get(mode, {}) | config)
        self.loading = False
        self.refresh()

    def set_controls(self, mode, config):
        for key, widget in self.controls.get(mode, {}).items():
            value = config[key]
            if isinstance(widget, QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QSpinBox):
                widget.setValue(value)
            else:
                widget.setText(value)

    def fill_presets(self):
        self.options = preset_options(self.presets)
        self.preset.clear()
        self.preset.addItem("Custom settings")
        for name, mode, config in self.options:
            self.preset.addItem(name, (mode, config))

    def refresh(self):
        if self.loading:
            return
        mode, config = self.settings()
        presentation = describe_recipe(mode, config, self.options, self.preset.currentIndex())
        self.valid = presentation.bits is not None
        self.entropy.setText(presentation.editor_entropy)
        self.gauge.set_bits(presentation.bits)
        self.preset.setCurrentIndex(presentation.preset_index)
        self.remove.setEnabled(self.preset.currentIndex() >= USER_PRESET_START)
        self.changed.emit()

    def apply_preset(self, index):
        if index:
            self.load(*self.preset.itemData(index))
        else:
            self.remove.setEnabled(False)
            self.refresh()

    def save_preset(self):
        mode, config = self.settings()
        presentation = describe_recipe(mode, config, self.options)
        if presentation.bits is None:
            self.message.emit(presentation.summary)
            return
        name, ok = QInputDialog.getText(self, SAVE_PRESET, "Preset name")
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
        index = self.preset.currentIndex() - USER_PRESET_START
        if index >= 0 and confirm(self, "Delete preset?", f"Delete {self.preset.currentText()}?"):
            del self.presets[index]
            self.fill_presets()
            self.refresh()
            self.presets_changed.emit()

    def dispose(self):
        self.loading = True
        self.config_extras = {}
        self.options = ()
        self.preset.clear()
        for widgets in self.controls.values():
            for widget in widgets.values():
                if isinstance(widget, QLineEdit):
                    widget.setText("")
