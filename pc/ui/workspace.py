"""Unlocked vault workspace with account and notepad tabs."""

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import engine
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
        self.rows = []
        self.dirty = False
        self.editing = False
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
        self.refresh_table()

    def build_accounts(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QGroupBox("Saved Accounts")
        left_layout = QVBoxLayout(left)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by label or email")
        self.search.setAccessibleName("Search by label or email")
        left_layout.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Service / Label", "Account Email", "Ver", "Copy"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        for column in (0, 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        for column in (2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        left_layout.addWidget(self.table, 1)
        add_button(left_layout, "New / Clear", self.new_entry)
        splitter.addWidget(left)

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

        self.email = QComboBox()
        self.email.setEditable(True)
        self.email.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.email.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.email.lineEdit().setMaxLength(2_147_483_647)
        emails = QHBoxLayout()
        emails.addWidget(self.email, 1)
        add_button(emails, "Add", lambda: self.change_email(True))
        add_button(emails, "Remove", lambda: self.change_email(False))
        form.addRow("Account Email", emails)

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
        self.length = QSpinBox()
        self.length.setRange(4, 64)
        form.addRow("Length", self.length)

        rules = QHBoxLayout()
        self.rules = {name: QCheckBox(name.title()) for name in engine.POOLS}
        for checkbox in self.rules.values():
            rules.addWidget(checkbox)
        form.addRow("Character Rules", rules)
        self.password = SecretField(readonly=True)
        form.addRow("Generated Password", self.password)
        right_layout.addLayout(form)
        add_button(right_layout, "Generate Password", self.generate).setProperty("primary", True)
        entry_actions = QHBoxLayout()
        add_button(entry_actions, "Save Entry", self.save_entry)
        add_button(entry_actions, "Delete Entry", self.delete_entry).setProperty("danger", True)
        right_layout.addLayout(entry_actions)
        right_layout.addStretch(1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 480])

        self.search.textChanged.connect(self.refresh_table)
        self.table.currentCellChanged.connect(self.choose_row)
        for field in (self.label, self.password.entry):
            field.textChanged.connect(self.update_indicator)
        for field in (self.version, self.length):
            field.valueChanged.connect(self.update_indicator)
        self.email.editTextChanged.connect(self.update_indicator)
        for checkbox in self.rules.values():
            checkbox.toggled.connect(self.update_indicator)
        return splitter

    def snapshot(self):
        return self.params(), self.password.entry.text()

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

    def refresh_table(self):
        query = self.search.text().casefold()
        self.rows = [
            account for account in self.vault["accounts"]
            if query in account["label"].casefold() or query in account["email"].casefold()
        ]
        with QSignalBlocker(self.table):
            self.table.clearContents()
            self.table.setRowCount(len(self.rows))
            for row, account in enumerate(self.rows):
                for column, name in enumerate(("label", "email", "version")):
                    self.table.setItem(row, column, QTableWidgetItem(str(account[name])))
                copy = QPushButton("Copy")
                copy.clicked.connect(lambda _, account=account: self.copy(account))
                self.table.setCellWidget(row, 3, copy)
            self.restore_selection()

    def restore_selection(self):
        with QSignalBlocker(self.table):
            if self.selected in self.rows:
                self.table.selectRow(self.rows.index(self.selected))
            else:
                self.table.setCurrentCell(-1, -1)
                self.table.clearSelection()

    def choose_row(self, row, _column, _previous_row, _previous_column):
        account = self.rows[row] if row >= 0 else None
        if not self.select(account):
            self.restore_selection()

    def new_entry(self):
        if self.select(None):
            self.restore_selection()
            self.tabs.setCurrentWidget(self.accounts)
            self.label.setFocus()

    def focus_search(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.search.setFocus()

    def refresh_emails(self, text):
        with QSignalBlocker(self.email):
            self.email.clear()
            self.email.addItems(self.vault["emails"])
            self.email.setEditText(text)

    def load_form(self, account):
        self.editing = True
        self.selected = account
        self.password.reset()
        if account is None:
            self.label.setText("")
            self.refresh_emails("")
            self.load_version(1)
            self.length.setValue(16)
            for checkbox in self.rules.values():
                checkbox.setChecked(True)
        else:
            self.label.setText(account["label"])
            self.refresh_emails(account["email"])
            self.load_version(account["version"])
            self.length.setValue(account["length"])
            for name, checkbox in self.rules.items():
                checkbox.setChecked(account["rules"][name])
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
        return {
            "label": self.label.text(),
            "email": self.email.currentText(),
            "version": self.legacy_version or self.version.value(),
            "length": self.length.value(),
            "rules": {name: checkbox.isChecked() for name, checkbox in self.rules.items()},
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

    def change_email(self, adding):
        email = self.email.currentText()
        emails = self.vault["emails"]
        if adding and email and email not in emails:
            emails.append(email)
        elif not adding and email in emails:
            emails.remove(email)
        else:
            self.status.setText("Enter a new email to add, or select a listed email to remove.")
            return
        self.refresh_emails(email)
        self.mark_dirty()
        self.status.setText("Email list updated.")

    def generate(self):
        params = self.params()
        key2 = self.key2.entry.text()

        def generated(password):
            self.generated_for = params
            self.password.entry.setText(password)
            self.status.setText("Password generated. Use Save Entry to keep it.")

        self.window.run(self, "Generating password...",
                        lambda: engine.generate_password(key2, **params), generated)

    def save_entry(self):
        params = self.params()
        password = self.password.entry.text()
        if self.generated_for != params or not password:
            self.status.setText("Generate a password for the current entry settings first.")
            return
        if self.selected is None:
            self.selected = {"id": engine.new_id()}
            self.vault["accounts"].append(self.selected)
        self.selected.update(params, password=password)
        self.baseline = self.snapshot()
        self.mark_dirty()
        self.refresh_table()
        self.status.setText("Entry stored in memory. Use Save Vault to write it to disk.")

    def delete_entry(self):
        if self.selected is None:
            return
        if confirm(self, "Delete entry?", "Delete the selected entry and its password?"):
            self.vault["accounts"].remove(self.selected)
            self.selected["rules"].clear()
            self.selected.clear()
            self.load_form(None)
            self.mark_dirty()
            self.refresh_table()
            self.status.setText("Entry deleted from memory.")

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

    def copy(self, account):
        self.window.copy_password(account["password"])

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
        self.length.setValue(16)
        self.email.clear()
        self.email.lineEdit().setText("")
        for checkbox in self.rules.values():
            checkbox.setChecked(False)
        with QSignalBlocker(self.search), QSignalBlocker(self.table):
            self.search.setText("")
            self.table.setRowCount(0)
        self.notes.dispose()
        self.status.clear()
        self.indicator.clear()
        for account in self.vault["accounts"]:
            account["rules"].clear()
            account.clear()
        self.vault["accounts"].clear()
        self.vault["emails"].clear()
        self.vault.clear()
        self.rows.clear()
        self.selected = self.baseline = self.generated_for = None
        self.path = ""
