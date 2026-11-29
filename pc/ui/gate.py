"""Vault creation and unlock screen."""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from . import engine
from .system import check_vault_path, create_vault
from .widgets import FILE_FILTER, PRIVATE_DIALOG, SecretField, add_button, confirm


class Gate(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        panel = QWidget()
        panel.setMinimumWidth(440)
        form = QVBoxLayout(panel)
        layout = QVBoxLayout(self)
        layout.addWidget(panel, alignment=Qt.AlignmentFlag.AlignCenter)

        actions = QHBoxLayout()
        add_button(actions, "Open Existing Vault...", self.browse)
        add_button(actions, "Create New Vault...", self.choose_new)
        form.addLayout(actions)

        self.path_field = QLineEdit()
        self.path_field.setReadOnly(True)
        self.path_field.setPlaceholderText("No vault selected")
        self.path_field.setAccessibleName("Selected vault path")
        form.addWidget(self.path_field)

        self.key = SecretField()
        self.confirm_key = SecretField()
        keys = QFormLayout()
        keys.addRow("Vault Master Key (Key 1)", self.key)
        keys.addRow("Confirm Vault Master Key", self.confirm_key)
        self.confirm_label = keys.labelForField(self.confirm_key)
        form.addLayout(keys)
        self.submit_button = add_button(form, "Unlock Vault", self.submit)
        self.submit_button.setProperty("primary", True)
        self.status = QLabel()
        self.status.setWordWrap(True)
        form.addWidget(self.status)
        self.key.entry.returnPressed.connect(self.submit)
        self.confirm_key.entry.returnPressed.connect(self.submit)
        self.set_path("", creating=False)

    def reset(self):
        self.set_path("", creating=False)

    def set_path(self, path, *, creating):
        self.path = path
        self.creating = creating
        self.path_field.setText(os.path.normpath(path) if path else "")
        self.confirm_label.setVisible(creating)
        self.confirm_key.setVisible(creating)
        self.submit_button.setText("Create Vault" if creating else "Unlock Vault")
        self.key.reset()
        self.confirm_key.reset()
        self.status.clear()
        self.key.setFocus()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Existing Vault", os.getcwd(), FILE_FILTER, options=PRIVATE_DIALOG,
        )
        if path:
            self.set_path(os.path.abspath(path), creating=False)

    def choose_new(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Create New Vault", os.path.join(os.getcwd(), "vault.json"), FILE_FILTER,
            options=PRIVATE_DIALOG | QFileDialog.Option.DontConfirmOverwrite,
        )
        if not path:
            return
        path = os.path.abspath(path)
        try:
            check_vault_path(path)
        except engine.VaultError as exc:
            self.status.setText(str(exc))
            return
        self.set_path(path, creating=True)

    def submit(self):
        if self.window.thread is not None:
            return
        path = self.path
        key = self.key.entry.text()
        if not path or not key:
            self.status.setText("Choose a vault file and enter the Vault Master Key (Key 1).")
            return
        if self.creating and self.confirm_key.entry.text() != key:
            self.status.setText("The vault master keys do not match.")
            return

        creating = self.creating
        replace = False
        if creating:
            try:
                check_vault_path(path)
            except engine.VaultError as exc:
                self.status.setText(str(exc))
                return
            replace = os.path.isfile(path)
            if not replace and os.path.lexists(path):
                self.status.setText("Choose a regular filename.")
                return
            if replace and not confirm(
                self, "Replace existing file?", f"Replace this file with an empty vault?\n{path}",
            ):
                return

        appkey = self.window.appkey
        appkey[:] = key.encode("utf-8")

        def open_file():
            if creating:
                return create_vault(path, appkey, replace)
            return engine.load_vault(path, appkey)

        self.window.run(self, "Deriving vault key...", open_file,
                        lambda vault: self.window.open_vault(path, vault))
