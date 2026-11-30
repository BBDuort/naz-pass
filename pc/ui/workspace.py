"""Unlocked vault workspace with account and notepad tabs."""

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QScrollArea, QSpinBox, QSplitter, QTableWidget,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import engine
from .accounts_tree import AccountsTree
from .generator_panel import GeneratorPanel
from .notepad import Notepad
from .system import check_vault_path
from .widgets import SecretField, add_button, confirm


class Workspace(QWidget):
    def __init__(self, window, path, vault):
        super().__init__()
        self.window = window
        self.path = path
        self.vault = vault
        self.selected = None
        self.dirty = False
        self.editing = True
        self.baseline = None
        self.generated_for = None

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.indicator = QLabel()
        bar.addWidget(self.indicator)
        bar.addStretch(1)
        add_button(bar, "Save Vault", self.save).setProperty("primary", True)
        add_button(bar, "Lock", self.window.lock)
        layout.addLayout(bar)

        self.tabs = QTabWidget()
        self.accounts = self.build_accounts()
        self.tabs.addTab(self.accounts, "Accounts")
        self.notes = Notepad(vault["notes"])
        self.notes.changed.connect(self.mark_dirty)
        self.tabs.addTab(self.notes, "Encrypted Notepad")
        layout.addWidget(self.tabs, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.generator.message.connect(self.status.setText)
        self.clipboard_status = QLabel()
        self.clipboard_status.setWordWrap(True)
        self.clipboard_status.setAccessibleName("Clipboard status")
        status_bar = QHBoxLayout()
        status_bar.addWidget(self.status, 1)
        status_bar.addWidget(self.clipboard_status)
        layout.addLayout(status_bar)

        self.key2.entry.textChanged.connect(
            lambda text: self.fingerprint.setText(f"Key 2 Fingerprint: {engine.fingerprint(text)}"),
        )
        for key, action in (("Ctrl+S", self.save), ("Ctrl+L", self.window.lock),
                            ("Ctrl+F", self.focus_search), ("Ctrl+N", self.new_entry)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
        self.load_form(None)

    def build_accounts(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.explorer = AccountsTree(self, self.vault["accounts"])
        splitter.addWidget(self.explorer)

        right = QGroupBox("Entry Editor && Generator")
        right_layout = QVBoxLayout(right)
        form = QFormLayout()
        self.key2 = SecretField()
        form.addRow("Generator Key (Key 2)", self.key2)
        self.fingerprint = QLabel("Key 2 Fingerprint: ----")
        form.addRow("", self.fingerprint)

        self.label = QLineEdit()
        self.label.setMaxLength(2_147_483_647)
        form.addRow("Service / Label", self.label)

        self.identifier = QComboBox()
        self.identifier.setEditable(True)
        self.identifier.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.identifier.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.identifier.lineEdit().setMaxLength(2_147_483_647)
        identifiers = QHBoxLayout()
        identifiers.addWidget(self.identifier, 1)
        add_button(identifiers, "Add", lambda: self.change_identifier(True))
        add_button(identifiers, "Remove", lambda: self.change_identifier(False))
        form.addRow("Primary Login / Identifier", identifiers)

        self.version = QSpinBox()
        self.version.setRange(1, 999)
        self.version.setAccessibleName("Version")
        version_row = QHBoxLayout()
        version_row.addWidget(self.version, 1)
        self.legacy_version_label = QLabel()
        self.legacy_version_label.setWordWrap(True)
        version_row.addWidget(self.legacy_version_label, 1)
        self.change_version_button = add_button(version_row, "Change Version", self.change_version)
        form.addRow("Version", version_row)
        self.fields = QTableWidget(0, 2)
        self.fields.setHorizontalHeaderLabels(("Key", "Value"))
        self.fields.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fields.verticalHeader().hide()
        self.fields.setMinimumHeight(80)
        self.fields.setMaximumHeight(130)
        self.fields.setAccessibleName("Custom fields")
        form.addRow("Custom fields", self.fields)
        field_actions = QHBoxLayout()
        add_button(field_actions, "+ Field", self.add_field)
        add_button(field_actions, "−", self.remove_field).setAccessibleName("Remove field")
        field_actions.addStretch(1)
        form.addRow(field_actions)
        right_layout.addLayout(form)

        self.generator = GeneratorPanel(self.vault["presets"])
        right_layout.addWidget(self.generator)
        self.generator.changed.connect(self.update_indicator)
        self.generator.presets_changed.connect(self.mark_dirty)
        output = QFormLayout()
        self.password = SecretField(readonly=True)
        output.addRow("Generated Password", self.password)
        right_layout.addLayout(output)
        add_button(right_layout, "Generate Password", self.generate).setProperty("primary", True)
        entry_actions = QHBoxLayout()
        add_button(entry_actions, "Save Entry", self.save_entry)
        add_button(entry_actions, "Delete Entry", self.delete_entry).setProperty("danger", True)
        right_layout.addLayout(entry_actions)
        right_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(right)
        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([300, 580])

        for field in (self.label, self.password.entry):
            field.textChanged.connect(self.update_indicator)
        self.version.valueChanged.connect(self.update_indicator)
        self.identifier.editTextChanged.connect(self.update_indicator)
        return splitter

    def snapshot(self):
        return self.params(), self.custom_fields(), self.password.entry.text()

    def draft(self):
        return self.snapshot() != self.baseline

    def update_indicator(self):
        if self.editing:
            return
        if self.dirty:
            self.indicator.setText("Unsaved")
        elif self.draft():
            self.indicator.setText("Entry draft")
        else:
            self.indicator.setText("Saved")

    def mark_dirty(self):
        self.dirty = True
        self.status.clear()
        self.update_indicator()

    def insert_field(self, key, value):
        row = self.fields.rowCount()
        self.fields.insertRow(row)
        for column, (label, text) in enumerate((("Key", key), ("Value", value))):
            entry = QLineEdit()
            entry.setMaxLength(2_147_483_647)
            entry.setAccessibleName(f"Field {row + 1} {label}")
            entry.setText(text)
            self.fields.setCellWidget(row, column, entry)
            entry.textChanged.connect(self.update_indicator)
        return row

    def add_field(self):
        row = self.insert_field("", "")
        self.fields.setCurrentCell(row, 0)
        self.fields.cellWidget(row, 0).setFocus()
        self.update_indicator()

    def remove_field(self):
        row = self.fields.currentRow()
        if row >= 0:
            self.fields.removeRow(row)
            self.update_indicator()

    def custom_fields(self):
        return [{"key": self.fields.cellWidget(row, 0).text(), "value": self.fields.cellWidget(row, 1).text()}
                for row in range(self.fields.rowCount())]

    def new_entry(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.explorer.new_entry()

    def focus_search(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.explorer.search.setFocus()

    def refresh_identifiers(self, text):
        with QSignalBlocker(self.identifier):
            self.identifier.clear()
            self.identifier.addItems(self.vault["identifiers"])
            self.identifier.setEditText(text)

    def load_form(self, account):
        self.editing = True
        self.selected = account
        self.password.reset()
        self.label.setText(account["label"] if account else "")
        self.refresh_identifiers(account["identifier"] if account else "")
        self.load_version(account["version"] if account else 1)
        self.generator.load(account["mode"] if account else "password", account["config"] if account else {})
        fields = account["custom_fields"] if account else []
        self.fields.setRowCount(0)
        for field in fields:
            self.insert_field(field["key"], field["value"])
        if account:
            self.password.entry.setText(account["password"])
        self.generated_for = self.params() if account is not None else None
        self.baseline = self.snapshot()
        self.editing = False
        self.update_indicator()

    def select(self, account):
        if account is self.selected and account is not None:
            return True
        if self.draft() and not confirm(self, "Discard entry draft?", "Discard edits to the current entry?"):
            return False
        self.load_form(account)
        self.status.clear()
        return True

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
        self.update_indicator()
        self.status.clear()

    def change_identifier(self, adding):
        identifier = self.identifier.currentText()
        identifiers = self.vault["identifiers"]
        if adding and identifier and identifier not in identifiers:
            identifiers.append(identifier)
        elif not adding and identifier in identifiers:
            identifiers.remove(identifier)
        else:
            self.status.setText("Enter a new identifier to add, or select a saved identifier to remove.")
            return
        self.refresh_identifiers(identifier)
        self.mark_dirty()
        self.status.setText("Identifier list updated.")

    def generate(self):
        params = self.params()
        key2 = self.key2.entry.text()

        def generated(password):
            self.generated_for = params
            self.password.entry.setText(password)
            self.status.setText("Password generated. Use Save Entry to keep it.")

        self.window.run(self, "Generating password...",
                        lambda: engine.generate_secret(key2, **params), generated)

    def save_entry(self):
        params = self.params()
        password = self.password.entry.text()
        if self.generated_for != params or not password:
            self.status.setText("Generate a password for the current entry settings first.")
            return
        if self.selected is None:
            self.selected = {"id": engine.new_id(), "type": "account"}
            self.explorer.parent_folder()["children"].append(self.selected)
        self.selected.update(params, custom_fields=self.custom_fields(), password=password)
        self.baseline = self.snapshot()
        self.mark_dirty()
        with QSignalBlocker(self.explorer.search):
            self.explorer.search.clear()
        self.explorer.rebuild(self.selected["id"])
        self.status.setText("Entry stored in memory. Use Save Vault to write it to disk.")

    def delete_entry(self):
        if self.selected is not None:
            self.explorer.delete()

    def save(self):
        path = self.path
        try:
            check_vault_path(path)
        except engine.VaultError as exc:
            self.status.setText(str(exc))
            return
        appkey, vault = self.window.appkey, self.vault

        def saved(_):
            self.dirty = False
            self.update_indicator()
            if self.draft():
                self.status.setText("Vault saved. Current entry draft is still open.")
            else:
                self.status.setText("Vault saved.")

        self.window.run(self, "Saving encrypted vault...",
                        lambda: engine.save_vault(path, appkey, vault), saved)

    def can_leave(self):
        return not (self.dirty or self.draft()) or confirm(
            self, "Discard unsaved changes?", "Discard unsaved vault changes and entry edits?",
        )

    def dispose(self):
        self.editing = True
        self.key2.reset()
        self.password.reset()
        self.label.setText("")
        self.load_version(1)
        self.identifier.clear()
        self.identifier.lineEdit().setText("")
        self.fields.setRowCount(0)
        self.generator.dispose()
        self.explorer.dispose()
        self.notes.dispose()
        self.status.clear()
        self.indicator.clear()
        self.vault["presets"].clear()
        self.vault.clear()
        self.selected = self.baseline = self.generated_for = None
        self.path = ""
