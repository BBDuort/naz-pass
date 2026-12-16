from PyQt6.QtCore import QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QTableWidget, QVBoxLayout, QWidget,
)

from . import engine
from .generator_panel import GeneratorPanel
from .reveal_widgets import LineReveal
from .theme import TOKENS
from .transitions import FadeTabs, remaining_page_fade
from .widgets import (
    FIELD_HEADERS, AccountNoteEdit, PrivateLineEdit, SecretField, StyledComboBox, StyledSpinBox,
    add_button, make_line_edit,
)


FIELDS_MIN_HEIGHT = 80


def recipe_with_active_minimums(params):
    if params["mode"] != "password":
        return params
    config = params["config"]
    inactive = {f"min_{pool}" for pool in engine.POOLS if not config[pool]}
    return {**params, "config": {name: value for name, value in config.items() if name not in inactive}}


class AccountEditor(QWidget):
    changed = pyqtSignal()
    vault_changed = pyqtSignal()
    message = pyqtSignal(str, str)
    back_requested = pyqtSignal()
    entry_ready = pyqtSignal(dict)

    def __init__(self, copy, run, vault):
        super().__init__()
        self.run_task = run
        self.copy = copy
        self.identifiers = vault["identifiers"]
        self.loading = True
        self.baseline = None
        self.generated_for = None
        self.fresh_preview = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        self.back = add_button(layout, "Back to Details", lambda: self.back_requested.emit())
        self.tabs = FadeTabs()
        self.tabs.setProperty("compact", True)
        layout.addWidget(self.tabs, 1)
        self._build_details(copy)
        self._build_rules(copy, vault["presets"])
        self.tabs.currentChanged.connect(self.reveal_details)

        for field in (self.label, self.note, self.password.entry):
            field.textChanged.connect(self.form_changed)
        self.version.valueChanged.connect(self.form_changed)
        self.identifier.editTextChanged.connect(self.form_changed)
        saved_key = engine.saved_key2(vault)
        self.key2.entry.setText(saved_key)
        self.remember.setChecked(bool(saved_key))
        self.key2.entry.textChanged.connect(self.key_changed)
        self.remember.toggled.connect(self.form_changed)
        self.key_changed(saved_key)

    def _build_details(self, copy):
        details = QWidget()
        self.details = details
        details_layout = QVBoxLayout(details)
        form = QFormLayout()
        details_layout.addLayout(form)
        self.tabs.addTab(details, "Details")
        self.label = make_line_edit()
        self.label.scramble = LineReveal(self.label)
        form.addRow("Service / Label", self.label)

        self.identifier = StyledComboBox()
        self.identifier.setEditable(True)
        self.identifier.setLineEdit(PrivateLineEdit(copy))
        self.identifier.lineEdit().scramble = LineReveal(self.identifier.lineEdit())
        self.identifier.setInsertPolicy(StyledComboBox.InsertPolicy.NoInsert)
        self.identifier.setSizeAdjustPolicy(StyledComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        identifiers = QHBoxLayout()
        identifiers.addWidget(self.identifier, 1)
        add_button(identifiers, "Add", lambda: self.change_identifier(True))
        add_button(identifiers, "Remove", lambda: self.change_identifier(False))
        form.addRow("Primary Login / Identifier", identifiers)

        self.version = StyledSpinBox()
        self.version.setRange(*engine.LIMITS["version"])
        self.version.setAccessibleName("Version")
        version_row = QHBoxLayout()
        version_row.addWidget(self.version, 1)
        self.legacy_version_label = QLabel()
        self.legacy_version_label.setWordWrap(True)
        version_row.addWidget(self.legacy_version_label, 1)
        self.change_version_button = add_button(version_row, "Change Version", self.change_version)
        form.addRow("Version", version_row)
        self.note = AccountNoteEdit(copy)
        form.addRow("Account note", self.note)
        self.fields = QTableWidget(0, len(FIELD_HEADERS))
        self.fields.setAlternatingRowColors(True)
        self.fields.setHorizontalHeaderLabels(FIELD_HEADERS)
        self.fields.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fields.verticalHeader().hide()
        self.fields.setMinimumHeight(FIELDS_MIN_HEIGHT)
        self.fields.setAccessibleName("Custom fields")
        details_layout.addWidget(self.fields, 1)
        field_actions = QHBoxLayout()
        add_button(field_actions, "+ Field", self.add_field)
        add_button(field_actions, "−", self.remove_field).setAccessibleName("Remove field")
        field_actions.addStretch(1)
        details_layout.addLayout(field_actions)

    def _build_rules(self, copy, presets):
        rules = QWidget()
        right_layout = QVBoxLayout(rules)
        right_layout.setSpacing(TOKENS["form_spacing"])
        self.tabs.addTab(rules, "Password && Rules")
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Generator Key (Key 2)"))
        self.key2 = SecretField(copy=copy)
        key_row.addWidget(self.key2, 1)
        right_layout.addLayout(key_row)
        options = QHBoxLayout()
        self.remember = QCheckBox("Remember Key 2 in encrypted vault")
        options.addWidget(self.remember)
        options.addStretch()
        self.fingerprint = QLabel()
        self.fingerprint.setProperty("mono", True)
        self.fingerprint.setAccessibleName("Key 2 fingerprint")
        options.addWidget(self.fingerprint)
        right_layout.addLayout(options)
        self.generator = GeneratorPanel(presets)
        right_layout.addWidget(self.generator)
        self.generator.changed.connect(self.form_changed)
        self.generator.presets_changed.connect(self.vault_changed.emit)
        self.generator.message.connect(lambda message: self.message.emit(message, "warning"))
        output = QFormLayout()
        self.password = SecretField(readonly=True, copy=copy, can_copy=self.can_use_preview)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password, 1)
        self.copy_password = add_button(password_row, "Copy", self.copy_preview)
        self.copy_password.setAccessibleName("Copy generated password")
        self.copy_password.setEnabled(False)
        output.addRow("Generated Password", password_row)
        right_layout.addLayout(output)
        entry_actions = QHBoxLayout()
        add_button(entry_actions, "Generate Password", self.generate)
        add_button(entry_actions, "Save Entry", self.save_entry).setProperty("primary", True)
        right_layout.addLayout(entry_actions)
        right_layout.addStretch(1)

    def show_entry(self, has_account):
        self.back.setText("Back to Details" if has_account else "Cancel")
        self.tabs.setCurrentIndex(0)

    def reveal_details(self):
        if self.tabs.currentWidget() is not self.details or not self.details.isVisible():
            return
        delay = remaining_page_fade(self.details)
        entries = [self.label, self.identifier.lineEdit()]
        entries.extend(self.fields.cellWidget(row, column)
                       for row in range(self.fields.rowCount()) for column in range(len(FIELD_HEADERS)))
        for entry in entries:
            if not entry.hasFocus():
                entry.scramble.play(delay=delay)
        if not self.note.hasFocus():
            self.note.start_reveal()

    def form_changed(self):
        if not self.loading:
            self.update_copy_button()
            self.changed.emit()

    def update_copy_button(self):
        self.copy_password.setEnabled(self.can_use_preview())

    def can_use_preview(self):
        return bool(self.password.entry.text()) and self.generated_for == recipe_with_active_minimums(self.params())

    def copy_preview(self):
        if self.can_use_preview():
            self.copy(self.password.entry.text())

    def snapshot(self):
        return self.params(), self.custom_fields(), self.password.entry.text(), self.note.vault_text()

    def remembered_key(self):
        return self.key2.entry.text() if self.remember.isChecked() else ""

    def key_changed(self, text):
        self.fingerprint.setText(f"Fingerprint  {engine.fingerprint(text)}")
        if self.fresh_preview:
            self.password.reset()
            self.generated_for = None
            self.fresh_preview = False
        self.form_changed()

    def draft(self):
        return self.snapshot() != self.baseline

    def insert_field(self, key, value, original=None):
        row = self.fields.rowCount()
        self.fields.insertRow(row)
        cells = ((key, "e.g. Website, Recovery Email"), (value, "e.g. https://..."))
        for column, (text, example) in enumerate(cells):
            entry = PrivateLineEdit(self.copy)
            entry.original_field = original or {}
            entry.setText(text)
            entry.scramble = LineReveal(entry)
            entry.setPlaceholderText(example)
            label = FIELD_HEADERS[column]
            entry.setAccessibleName(f"Field {row + 1} {label}")
            self.fields.setCellWidget(row, column, entry)
            entry.textChanged.connect(self.form_changed)
        return row

    def add_field(self):
        row = self.insert_field("", "")
        self.fields.setCurrentCell(row, 0)
        self.fields.cellWidget(row, 0).setFocus()
        self.form_changed()

    def remove_field(self):
        row = self.fields.currentRow()
        if row >= 0:
            self.fields.removeRow(row)
            self.form_changed()

    def custom_fields(self):
        return [{**self.fields.cellWidget(row, 0).original_field,
                 "key": self.fields.cellWidget(row, 0).text(), "value": self.fields.cellWidget(row, 1).text()}
                for row in range(self.fields.rowCount())]

    def refresh_identifiers(self, text):
        with QSignalBlocker(self.identifier):
            self.identifier.clear()
            self.identifier.addItems(self.identifiers)
            self.identifier.setEditText(text)

    def load(self, account):
        self.loading = True
        self.fresh_preview = False
        self.note.setPlainText(account["note"] if account else "")
        self.password.reset()
        self.label.setText(account["label"] if account else "")
        self.refresh_identifiers(account["identifier"] if account else "")
        self.load_version(account["version"] if account else self.version.minimum())
        self.generator.load(account["mode"] if account else "password", account["config"] if account else {},
                            reset_modes=True)
        fields = account["custom_fields"] if account else []
        self.fields.setRowCount(0)
        for field in fields:
            self.insert_field(field["key"], field["value"], field)
        if account:
            self.password.entry.setText(account["password"])
        self.stored_derivation = account.get(engine.DERIVATION_FIELD, engine.LEGACY_DERIVATION) if account else engine.FRAMED_DERIVATION
        self.stored_version = account["version"] if account else None
        self.output_derivation = self.stored_derivation
        self.generated_for = recipe_with_active_minimums(self.params()) if account is not None else None
        self.baseline = self.snapshot()
        self.loading = False
        self.update_copy_button()

    def params(self):
        mode, config = self.generator.settings()
        return {
            "label": self.label.text(),
            "identifier": self.identifier.currentText(),
            "version": self.legacy_version or self.version.value(),
            "mode": mode,
            "config": config,
        }

    def load_version(self, version):
        is_legacy = version > self.version.maximum()
        self.legacy_version = version if is_legacy else None
        self.version.setValue(min(version, self.version.maximum()))
        self.version.setVisible(not is_legacy)
        self.legacy_version_label.setText(str(version) if is_legacy else "")
        self.legacy_version_label.setVisible(is_legacy)
        self.change_version_button.setVisible(is_legacy)

    def change_version(self):
        self.load_version(self.version.maximum())
        self.version.setFocus()
        self.form_changed()
        self.message.emit("", "info")

    def change_identifier(self, adding):
        identifier = self.identifier.currentText()
        identifiers = self.identifiers
        if adding and identifier.strip() and identifier not in identifiers:
            identifiers.append(identifier)
        elif not adding and identifier in identifiers:
            identifiers.remove(identifier)
        else:
            self.message.emit("Enter a new identifier to add, or select a saved identifier to remove.", "warning")
            return
        self.refresh_identifiers(identifier)
        self.vault_changed.emit()
        self.message.emit("Identifier list updated.", "success")

    def generate(self):
        params = self.params()
        key2 = self.key2.entry.text()
        derivation = self.stored_derivation if params["version"] == self.stored_version else engine.FRAMED_DERIVATION

        def generated(password):
            self.output_derivation = derivation
            self.fresh_preview = True
            self.generated_for = recipe_with_active_minimums(params)
            self.password.entry.setText(password)
            self.update_copy_button()
            self.message.emit("Password generated. Use Save Entry to keep it.", "success")

        self.run_task("Generating password...",
                      lambda: engine.generate_secret(key2, **params, derivation=derivation), generated)

    def save_entry(self):
        params = self.params()
        password = self.password.entry.text()
        if not self.can_use_preview():
            self.message.emit("Generate a password for the current settings first.", "warning")
            return
        self.entry_ready.emit({
            **params, **({engine.DERIVATION_FIELD: self.output_derivation}
                         if self.output_derivation != engine.LEGACY_DERIVATION else {}),
            "custom_fields": self.custom_fields(), "password": password, "note": self.note.vault_text(),
        })

    def dispose(self):
        self.loading = True
        self.fresh_preview = False
        self.key2.reset()
        self.remember.setChecked(False)
        self.note.clear()
        self.password.reset()
        self.label.setText("")
        self.load_version(self.version.minimum())
        self.identifier.clear()
        self.identifier.lineEdit().setText("")
        self.fields.setRowCount(0)
        self.generator.dispose()
        self.baseline = self.generated_for = None
        self.copy_password.setEnabled(False)
