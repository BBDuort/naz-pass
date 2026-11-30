"""Unlocked vault workspace with account and notepad tabs."""

import hmac
from copy import deepcopy

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QSpinBox, QSplitter, QTableWidget,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import engine
from .account_detail import AccountDetailCard
from .banner import NotificationBanner
from .accounts_tree import AccountsTree
from .generator_panel import GeneratorPanel
from .notepad import Notepad
from .system import check_vault_path
from .theme import TOKENS
from .widgets import (
    FIELD_HEADERS, AccountNoteEdit, FadeStack, PrivateLineEdit, SecretField, add_button, confirm, make_line_edit,
)


def clear_containers(value):
    """Release nested vault values even when another component holds a container reference."""
    if isinstance(value, (dict, list)):
        children = value.values() if isinstance(value, dict) else value
        for child in children:
            clear_containers(child)
        value.clear()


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
        self.banner = NotificationBanner(window.clear_clipboard)

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.indicator = QLabel()
        self.indicator.setProperty("badge", True)
        bar.addWidget(self.indicator)
        bar.addStretch(1)
        add_button(bar, "Save Vault", self.save).setProperty("primary", True)
        add_button(bar, "Change Key 1", self.change_master_key)
        add_button(bar, "Dark / Light", self.window.toggle_theme)
        add_button(bar, "Lock", self.window.lock)
        layout.addLayout(bar)

        self.tabs = QTabWidget()
        self.accounts = self.build_accounts()
        self.tabs.addTab(self.accounts, "Accounts")
        self.notes = Notepad(vault["notes"])
        self.notes.changed.connect(self.mark_dirty)
        self.tabs.addTab(self.notes, "Encrypted Notepad")
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.banner)
        self.generator.message.connect(lambda message: self.banner.notify(message, "warning"))
        self.notes.warning.connect(lambda message: self.banner.notify(message, "warning"))
        self.key2.entry.setText(vault.get("saved_key2", ""))
        self.remember.setChecked(bool(self.key2.entry.text()))
        self.key2.entry.textChanged.connect(self.key_changed)
        self.remember.toggled.connect(self.update_indicator)
        self.key_changed(self.key2.entry.text())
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

        self.panes = FadeStack()
        empty = QFrame()
        empty.setProperty("card", True)
        placeholder = QVBoxLayout(empty)
        placeholder.addStretch()
        prompt = QLabel("Select an account to view its details.")
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.addWidget(prompt)
        placeholder.addStretch()
        self.panes.addWidget(empty)
        self.detail = AccountDetailCard(self.window.copy_password, self.edit_entry, self.delete_entry)
        self.panes.addWidget(self.detail)
        self.editor = QWidget()
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        self.back = add_button(editor_layout, "Back to Details", self.back_to_details)
        self.edit_tabs = QTabWidget()
        editor_layout.addWidget(self.edit_tabs, 1)
        self.panes.addWidget(self.editor)
        details = QWidget()
        details_layout = QVBoxLayout(details)
        form = QFormLayout()
        details_layout.addLayout(form)
        self.edit_tabs.addTab(details, "Details")
        self.label = make_line_edit()
        form.addRow("Service / Label", self.label)

        self.identifier = QComboBox()
        self.identifier.setEditable(True)
        self.identifier.setLineEdit(PrivateLineEdit(self.window.copy_password))
        self.identifier.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.identifier.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        identifiers = QHBoxLayout()
        identifiers.addWidget(self.identifier, 1)
        add_button(identifiers, "Add", lambda: self.change_identifier(True))
        add_button(identifiers, "Remove", lambda: self.change_identifier(False))
        form.addRow("Primary Login / Identifier", identifiers)

        self.version = QSpinBox()
        self.version.setRange(*engine.LIMITS["version"])
        self.version.setAccessibleName("Version")
        version_row = QHBoxLayout()
        version_row.addWidget(self.version, 1)
        self.legacy_version_label = QLabel()
        self.legacy_version_label.setWordWrap(True)
        version_row.addWidget(self.legacy_version_label, 1)
        self.change_version_button = add_button(version_row, "Change Version", self.change_version)
        form.addRow("Version", version_row)
        self.note = AccountNoteEdit(self.window.copy_password)
        form.addRow("Account note", self.note)
        self.fields = QTableWidget(0, 2)
        self.fields.setHorizontalHeaderLabels(FIELD_HEADERS)
        self.fields.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fields.verticalHeader().hide()
        self.fields.setMinimumHeight(80)
        self.fields.setAccessibleName("Custom fields")
        details_layout.addWidget(self.fields, 1)
        field_actions = QHBoxLayout()
        add_button(field_actions, "+ Field", self.add_field)
        add_button(field_actions, "−", self.remove_field).setAccessibleName("Remove field")
        field_actions.addStretch(1)
        details_layout.addLayout(field_actions)

        rules = QWidget()
        right_layout = QVBoxLayout(rules)
        right_layout.setSpacing(TOKENS["form_spacing"])
        self.edit_tabs.addTab(rules, "Password && Rules")
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Generator Key (Key 2)"))
        self.key2 = SecretField(copy=self.window.copy_password)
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
        self.generator = GeneratorPanel(self.vault["presets"])
        right_layout.addWidget(self.generator)
        self.generator.changed.connect(self.update_indicator)
        self.generator.presets_changed.connect(self.mark_dirty)
        output = QFormLayout()
        self.password = SecretField(readonly=True, copy=self.window.copy_password)
        output.addRow("Generated Password", self.password)
        right_layout.addLayout(output)
        entry_actions = QHBoxLayout()
        add_button(entry_actions, "Generate Password", self.generate)
        add_button(entry_actions, "Save Entry", self.save_entry).setProperty("primary", True)
        right_layout.addLayout(entry_actions)
        right_layout.addStretch(1)
        splitter.addWidget(self.panes)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([255, 565])

        for field in (self.label, self.note, self.password.entry):
            field.textChanged.connect(self.update_indicator)
        self.version.valueChanged.connect(self.update_indicator)
        self.identifier.editTextChanged.connect(self.update_indicator)
        return splitter

    def snapshot(self):
        return self.params(), self.custom_fields(), self.password.entry.text(), self.note.toPlainText()

    def remembered_key(self):
        return self.key2.entry.text() if self.remember.isChecked() else ""

    def key_changed(self, text):
        self.fingerprint.setText(f"Fingerprint  {engine.fingerprint(text)}")
        if getattr(self, "fresh_preview", False):
            self.password.reset()
            self.generated_for = None
            self.fresh_preview = False
        self.update_indicator()

    def draft(self):
        return self.snapshot() != self.baseline

    def update_indicator(self):
        if self.editing:
            return
        if self.dirty or self.remembered_key() != self.vault.get("saved_key2", ""):
            self.indicator.setText("Unsaved")
        elif self.draft():
            self.indicator.setText("Entry draft")
        else:
            self.indicator.setText("Saved")

    def mark_dirty(self):
        self.dirty = True
        self.banner.clear()
        self.update_indicator()

    def insert_field(self, key, value):
        row = self.fields.rowCount()
        self.fields.insertRow(row)
        cells = ((key, "e.g. Website, Recovery Email"), (value, "e.g. https://..."))
        for column, (text, example) in enumerate(cells):
            entry = make_line_edit(text, placeholder=example)
            label = FIELD_HEADERS[column]
            entry.setAccessibleName(f"Field {row + 1} {label}")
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
        self.fresh_preview = False
        self.note.setPlainText(account["note"] if account else "")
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
        if account is None:
            self.detail.clear()
            self.panes.setCurrentIndex(0)
        else:
            self.refresh_detail()
            self.panes.setCurrentWidget(self.detail)
        self.update_indicator()

    def select(self, account):
        if account is self.selected and account is not None:
            return True
        if self.draft() and not confirm(self, "Discard entry draft?", "Discard edits to the current entry?"):
            return False
        self.load_form(account)
        self.banner.clear()
        return True

    def refresh_detail(self):
        if self.selected is None:
            return
        item = self.explorer.items.get(self.selected["id"])
        if item is None:
            return
        parent = item.parent()
        path = []
        while parent is not None:
            path.append(parent.text(0))
            parent = parent.parent()
        preset = self.generator.preset
        mode = self.selected["mode"]
        settings = mode, engine.DEFAULTS[mode] | self.selected["config"]
        name = next((preset.itemText(i) for i in range(1, preset.count())
                     if preset.itemData(i) == settings), "Custom")
        self.detail.show_account(self.selected, reversed(path), name)

    def edit_entry(self):
        self.detail.password.reset()
        self.back.setVisible(self.selected is not None)
        self.edit_tabs.setCurrentIndex(0)
        self.panes.setCurrentWidget(self.editor)

    def back_to_details(self):
        if not self.draft() or confirm(self, "Discard entry edits?", "Discard edits to this account?"):
            if self.selected is not None:
                self.load_form(self.selected)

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
        self.banner.clear()

    def change_identifier(self, adding):
        identifier = self.identifier.currentText()
        identifiers = self.vault["identifiers"]
        if adding and identifier and identifier not in identifiers:
            identifiers.append(identifier)
        elif not adding and identifier in identifiers:
            identifiers.remove(identifier)
        else:
            self.banner.notify("Enter a new identifier to add, or select a saved identifier to remove.", "warning")
            return
        self.refresh_identifiers(identifier)
        self.mark_dirty()
        self.banner.notify("Identifier list updated.", "success")

    def generate(self):
        params = self.params()
        key2 = self.key2.entry.text()

        def generated(password):
            self.fresh_preview = True
            self.generated_for = params
            self.password.entry.setText(password)
            self.banner.notify("Password generated. Use Save Entry to keep it.", "success")

        self.window.run(self, "Generating password...",
                        lambda: engine.generate_secret(key2, **params), generated)

    def save_entry(self):
        params = self.params()
        password = self.password.entry.text()
        if self.generated_for != params or not password:
            self.banner.notify("Generate a password for the current settings first.", "warning")
            return
        if self.selected is None:
            self.selected = {"id": engine.new_id(), "type": "account"}
            self.explorer.parent_folder()["children"].append(self.selected)
        self.selected.update(params, custom_fields=self.custom_fields(), password=password, note=self.note.toPlainText())
        self.baseline = self.snapshot()
        self.mark_dirty()
        with QSignalBlocker(self.explorer.search):
            self.explorer.search.clear()
        self.explorer.rebuild(self.selected["id"])
        self.load_form(self.selected)
        self.banner.notify("Entry updated. Use Save Vault to write it to disk.", "success")

    def delete_entry(self):
        if self.selected is not None:
            self.explorer.delete()

    def change_master_key(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Change Key 1")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        current = SecretField(copy=self.window.copy_password)
        new = SecretField(copy=self.window.copy_password)
        repeat = SecretField(copy=self.window.copy_password)
        form.addRow("Current master key", current)
        form.addRow("New master key", new)
        form.addRow("Confirm new master key", repeat)
        layout.addLayout(form)
        feedback = NotificationBanner()
        layout.addWidget(feedback)

        def submit():
            if not hmac.compare_digest(current.entry.text().encode("utf-8"), bytes(self.window.appkey)):
                feedback.notify("Current master key is incorrect.", "warning")
            elif not new.entry.text():
                feedback.notify("Enter a new master key.", "warning")
            elif new.entry.text() != repeat.entry.text():
                feedback.notify("The master keys do not match.", "warning")
            else:
                dialog.accept()

        actions = QHBoxLayout()
        add_button(actions, "Cancel", dialog.reject)
        add_button(actions, "Change Key 1", submit).setDefault(True)
        layout.addLayout(actions)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            key = bytearray(new.entry.text(), "utf-8")
        else:
            key = None
        current.reset()
        new.reset()
        repeat.reset()
        dialog.deleteLater()
        if key is not None:
            self.write_vault(key)

    def save(self):
        self.write_vault()

    def write_vault(self, new_key=None):
        path = self.path
        try:
            check_vault_path(path)
        except engine.VaultError as exc:
            if new_key is not None:
                new_key[:] = bytes(len(new_key))
            self.banner.notify(str(exc), "error")
            return

        # The worker can finish an atomic write even if inactivity disposes this session.
        snapshot = deepcopy(self.vault)
        snapshot["saved_key2"] = self.remembered_key()
        worker_key = bytearray(self.window.appkey if new_key is None else new_key)

        def write():
            try:
                engine.save_vault(path, worker_key, snapshot)
            finally:
                worker_key[:] = bytes(len(worker_key))
                clear_containers(snapshot)

        rotating = new_key is not None

        def saved(_):
            self.vault["saved_key2"] = self.remembered_key()
            self.dirty = False
            self.update_indicator()
            message = "Master key changed and vault saved." if rotating else "Vault saved."
            if self.draft():
                message += " Your entry draft is still open."
            self.banner.notify(message, "success")

        self.window.run(self, "Saving encrypted vault…", write, saved, new_key=new_key)

    def can_leave(self):
        pending = self.dirty or self.draft() or self.remembered_key() != self.vault.get("saved_key2", "")
        return not pending or confirm(
            self, "Discard unsaved changes?", "Discard unsaved vault changes and entry edits?",
        )

    def dispose(self):
        self.editing = True
        self.fresh_preview = False
        self.detail.clear()
        self.key2.reset()
        self.remember.setChecked(False)
        self.note.clear()
        self.password.reset()
        self.label.setText("")
        self.load_version(1)
        self.identifier.clear()
        self.identifier.lineEdit().setText("")
        self.fields.setRowCount(0)
        self.generator.dispose()
        self.explorer.dispose()
        self.notes.dispose()
        self.banner.clear()
        self.indicator.clear()
        clear_containers(self.vault)
        self.selected = self.baseline = self.generated_for = None
        self.path = ""
