import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import engine
from .banner import NotificationBanner
from .gate_icons import GateToggle
from .motion import Shake
from .system import check_vault_path, clear_recent_vault_path, create_vault, load_recent_vault_path
from .widgets import APP_NAME, FILE_FILTER, PRIVATE_DIALOG, SecretField, add_button, confirm, encode_utf8_bytes, make_line_edit


PANEL_MIN_WIDTH = 460
PANEL_MARGINS = (20, 17, 20, 20)
PANEL_SPACING = 10
GATE_MARGINS = (14, 12, 14, 12)
CLEAR_RECENT = "Clear recent vault"
RECENT_CLEARED = "Remembered vault selection cleared."


class Gate(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        panel = QFrame()
        self.shake = Shake(panel)
        panel.setProperty("card", True)
        panel.setMinimumWidth(PANEL_MIN_WIDTH)
        form = QVBoxLayout(panel)
        form.setContentsMargins(*PANEL_MARGINS)
        form.setSpacing(PANEL_SPACING)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*GATE_MARGINS)
        layout.addWidget(panel, 1, alignment=Qt.AlignmentFlag.AlignCenter)
        title = QLabel(APP_NAME)
        title.setProperty("heading", True)
        header = QHBoxLayout()
        header.addWidget(title, 1)
        self.theme_toggle = GateToggle(window)
        header.addWidget(self.theme_toggle)
        form.addLayout(header)

        actions = QHBoxLayout()
        add_button(actions, "Open Existing Vault...", self.browse)
        add_button(actions, "Create New Vault...", self.choose_new)
        self.clear_recent_button = add_button(actions, CLEAR_RECENT, self.clear_recent)
        form.addLayout(actions)

        self.path_field = make_line_edit(placeholder="No vault selected")
        self.path_field.setReadOnly(True)
        self.path_field.setAccessibleName("Selected vault path")
        form.addWidget(self.path_field)

        self.key = SecretField(copy=window.copy_password, animate=False)
        self.confirm_key = SecretField(copy=window.copy_password, animate=False)
        keys = QFormLayout()
        keys.addRow("Vault master key (Key 1)", self.key)
        keys.addRow("Confirm master key", self.confirm_key)
        self.confirm_label = keys.labelForField(self.confirm_key)
        form.addLayout(keys)
        self.replace = QCheckBox("Replace the selected file with an empty vault")
        form.addWidget(self.replace)
        self.submit_button = add_button(form, "Unlock Vault", self.submit)
        self.submit_button.setProperty("primary", True)
        self.banner = NotificationBanner(window.clear_clipboard)
        layout.addWidget(self.banner)
        self.key.entry.returnPressed.connect(self.submit)
        self.confirm_key.entry.returnPressed.connect(self.submit)
        self.reset()

    def reset(self):
        recent = load_recent_vault_path()
        if recent and os.path.isfile(recent):
            self.set_path(recent, creating=False)
        else:
            self.set_path("", creating=False)

    def clear_recent(self):
        clear_recent_vault_path()
        self.set_path("", creating=False)
        self.banner.notify(RECENT_CLEARED)

    def set_path(self, path, *, creating):
        self.path = path
        self.creating = creating
        self.path_field.setText(os.path.normpath(path) if path else "")
        self.confirm_label.setVisible(creating)
        self.confirm_key.setVisible(creating)
        self.replace.setChecked(False)
        self.replace.setVisible(creating and os.path.isfile(path))
        self.clear_recent_button.setVisible(bool(load_recent_vault_path()))
        self.submit_button.setText("Create Vault" if creating else "Unlock Vault")
        self.key.reset()
        self.confirm_key.reset()
        self.banner.clear()
        self.key.setFocus()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Existing Vault", os.getcwd(), FILE_FILTER, options=PRIVATE_DIALOG,
        )
        if path:
            self.set_path(os.path.realpath(path), creating=False)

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
            self.invalid(str(exc), "error")
            return
        self.set_path(path, creating=True)

    def invalid(self, message, severity):
        self.banner.notify(message, severity)
        self.shake.trigger()

    def submit(self):
        if self.window.thread is not None:
            return
        path = self.path
        key = self.key.entry.text()
        if not path or not key:
            self.invalid("Choose a vault file and enter the vault master key (Key 1).", "warning")
            return
        if self.creating and self.confirm_key.entry.text() != key:
            self.invalid("The master keys do not match.", "warning")
            return
        encoded = encode_utf8_bytes(key)
        if encoded is None:
            self.invalid("Vault master key (Key 1) contains invalid UTF-8 characters.", "warning")
            return

        try:
            creating = self.creating
            replace = False
            if creating:
                try:
                    check_vault_path(path)
                except engine.VaultError as exc:
                    self.invalid(str(exc), "error")
                    return
                replace = os.path.isfile(path)
                if not replace and os.path.lexists(path):
                    self.invalid("Choose a regular filename.", "warning")
                    return
                if replace and not self.replace.isChecked():
                    self.replace.show()
                    self.invalid("Confirm replacement or choose a different filename.", "warning")
                    return

            if replace:
                path = os.path.realpath(path)
            try:
                revision = engine.vault_revision(path) if replace else None
            except engine.VaultError as exc:
                self.invalid(str(exc), "error")
                return
            if replace and not confirm(
                self, "Confirm file replacement",
                f"Are you absolutely sure?\nThis will permanently overwrite all existing contents of:\n{path}",
            ):
                return

            appkey = self.window.appkey
            appkey[:] = encoded
        finally:
            encoded[:] = bytes(len(encoded))

        def open_file():
            if creating:
                return create_vault(path, appkey, replace, expected_revision=revision)
            return engine.load_vault_revision(path, appkey)

        self.window.run(self, "Deriving vault key...", open_file,
                        lambda result: self.window.open_vault(path, *result))
