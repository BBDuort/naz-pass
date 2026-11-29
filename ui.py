"""PyQt6 desktop interface for the encrypted vault."""

import os
import tempfile

from PyQt6.QtCore import QObject, QSignalBlocker, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import engine


def windows_clipboard(owner, text=None, expected_sequence=None):
    """Set or clear the Windows clipboard while holding it open exclusively."""
    import ctypes as c
    from ctypes import wintypes as w

    user = c.windll.user32
    kernel = c.windll.kernel32

    user.OpenClipboard.argtypes = (w.HWND,)
    user.OpenClipboard.restype = w.BOOL
    user.CloseClipboard.argtypes = ()
    user.CloseClipboard.restype = w.BOOL
    sequence = user.GetClipboardSequenceNumber
    sequence.argtypes = ()
    sequence.restype = w.DWORD
    user.GetClipboardOwner.argtypes = ()
    user.GetClipboardOwner.restype = w.HWND
    user.EmptyClipboard.argtypes = ()
    user.EmptyClipboard.restype = w.BOOL
    user.RegisterClipboardFormatW.argtypes = (w.LPCWSTR,)
    user.RegisterClipboardFormatW.restype = w.UINT
    user.SetClipboardData.argtypes = (w.UINT, w.HANDLE)
    user.SetClipboardData.restype = w.HANDLE
    kernel.GlobalAlloc.argtypes = (w.UINT, c.c_size_t)
    kernel.GlobalAlloc.restype = w.HGLOBAL
    kernel.GlobalLock.argtypes = (w.HGLOBAL,)
    kernel.GlobalLock.restype = w.LPVOID
    kernel.GlobalUnlock.argtypes = (w.HGLOBAL,)
    kernel.GlobalUnlock.restype = w.BOOL
    kernel.GlobalFree.argtypes = (w.HGLOBAL,)
    kernel.GlobalFree.restype = w.HGLOBAL

    if not user.OpenClipboard(owner):
        raise OSError("Clipboard busy")
    try:
        if expected_sequence is not None and (
                user.GetClipboardOwner() != owner or sequence() != expected_sequence):
            return
        if not user.EmptyClipboard():
            raise OSError("Could not empty clipboard")
        if text is None:
            return
        private = user.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
        if not private:
            raise OSError("Could not register clipboard privacy format")
        # Publish the history/sync exclusion and Unicode text in the same transaction.
        for fmt, data in ((private, b"\x01"), (13, (text + "\0").encode("utf-16-le"))):
            block = kernel.GlobalAlloc(2, len(data))  # GMEM_MOVEABLE
            if not block:
                raise OSError("Clipboard allocation failed")
            try:
                address = kernel.GlobalLock(block)
                if not address:
                    raise OSError("Clipboard allocation unavailable")
                try:
                    c.memmove(address, data, len(data))
                finally:
                    kernel.GlobalUnlock(block)
                if not user.SetClipboardData(fmt, block):
                    raise OSError("Could not publish clipboard data")
                block = None  # Windows now owns this allocation.
            finally:
                if block:
                    kernel.GlobalFree(block)
    finally:
        user.CloseClipboard()
    # Windows finalizes synthesized formats and their sequence number on close.
    return sequence()


FILE_FILTER = "All Files (*)"
PRIVATE_DIALOG = QFileDialog.Option.DontUseNativeDialog
PROTECTED_NAMES = {"main.py", "ui.py", "engine.py"}


def check_vault_path(path):
    filenames = (os.path.basename(path), os.path.basename(os.path.realpath(path)))
    for filename in filenames:
        if os.name == "nt":
            filename = filename.rstrip(" .")
        if filename.casefold() in PROTECTED_NAMES:
            raise engine.VaultError("Choose a filename other than an app source file.")
    if os.name == "nt" and ":" in filenames[0]:
        raise engine.VaultError("Choose a regular filename.")
    if os.path.isdir(path):
        raise engine.VaultError("Choose a file inside the folder.")


def create_vault(path, key, replace):
    vault = engine.empty_vault()
    if replace:
        engine.save_vault(path, key, vault)
        return vault

    # Publish the encrypted vault without overwriting a file created in the meantime.
    try:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as directory:
            staged = os.path.join(directory, "vault")
            engine.save_vault(staged, key, vault)
            if os.name == "nt":
                os.rename(staged, path)
            else:
                os.link(staged, path)
    except FileExistsError:
        raise engine.VaultError("A file appeared at this path. Review it and submit again.") from None
    except OSError:
        raise engine.VaultError("Could not create the vault. Check the folder permissions.") from None
    return vault


def add_button(layout, text, action):
    button = QPushButton(text)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


def confirm(parent, title, text):
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle(title)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(text)
    dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    dialog.setDefaultButton(QMessageBox.StandardButton.No)
    return dialog.exec() == QMessageBox.StandardButton.Yes


class SecretField(QWidget):
    def __init__(self, *, readonly=False):
        super().__init__()
        self.entry = QLineEdit()
        self.entry.setMaxLength(2_147_483_647)
        self.entry.setReadOnly(readonly)
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFocusProxy(self.entry)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.entry, 1)
        self.reveal = add_button(layout, "Show", self.toggle)

    def toggle(self):
        visible = self.entry.echoMode() == QLineEdit.EchoMode.Password
        self.entry.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.reveal.setText("Hide" if visible else "Show")

    def reset(self):
        self.entry.setText("")
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.reveal.setText("Show")


class VaultWorker(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, task):
        super().__init__()
        self.task = task

    @pyqtSlot()
    def run(self):
        task, self.task = self.task, None
        try:
            result = task()
        except engine.VaultError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit("Operation failed. Check the file and inputs.")
        else:
            self.finished.emit(result)


class Gate(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        panel = QWidget()
        form = QVBoxLayout(panel)
        layout = QVBoxLayout(self)
        layout.addWidget(panel, alignment=Qt.AlignmentFlag.AlignCenter)

        actions = QHBoxLayout()
        add_button(actions, "Browse...", self.browse)
        add_button(actions, "Create New Vault", self.choose_new)
        form.addLayout(actions)

        self.path_label = QLabel()
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.path_label.setWordWrap(True)
        form.addWidget(self.path_label)

        self.key = SecretField()
        self.confirm_key = SecretField()
        keys = QFormLayout()
        keys.addRow("Vault key", self.key)
        keys.addRow("Confirm vault key", self.confirm_key)
        self.confirm_label = keys.labelForField(self.confirm_key)
        form.addLayout(keys)
        self.submit_button = add_button(form, "Unlock", self.submit)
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
        self.path_label.setText(os.path.normpath(path) if path else "")
        self.confirm_label.setVisible(creating)
        self.confirm_key.setVisible(creating)
        self.submit_button.setText("Create and Open" if creating else "Unlock")
        self.key.reset()
        self.confirm_key.reset()
        self.status.clear()
        self.key.setFocus()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Vault", os.getcwd(), FILE_FILTER, options=PRIVATE_DIALOG,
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
            self.status.setText("Choose a vault file and enter a vault key.")
            return
        if self.creating and self.confirm_key.entry.text() != key:
            self.status.setText("The vault keys do not match.")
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
        bar.addWidget(QLabel("Key 2"))
        self.key2 = SecretField()
        bar.addWidget(self.key2, 1)
        self.fingerprint = QLabel("----")
        bar.addWidget(self.fingerprint)
        self.indicator = QLabel()
        bar.addWidget(self.indicator)
        add_button(bar, "Save Vault", self.save)
        add_button(bar, "Lock", self.window.lock)
        layout.addLayout(bar)

        tabs = QTabWidget()
        tabs.addTab(self.build_accounts(), "Accounts")
        self.notes = QPlainTextEdit()
        self.notes.setUndoRedoEnabled(False)
        self.notes.setPlainText(vault["notes"])
        tabs.addTab(self.notes, "Encrypted Notepad")
        layout.addWidget(tabs, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.key2.entry.textChanged.connect(
            lambda text: self.fingerprint.setText(engine.fingerprint(text)),
        )
        self.notes.textChanged.connect(self.sync_notes)
        self.load_form(None)
        self.refresh_table()

    def build_accounts(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by label or email")
        self.search.setAccessibleName("Search by label or email")
        left_layout.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Label", "Email", "Version", "Copy"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        for column in (0, 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        for column in (2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        left_layout.addWidget(self.table, 1)
        add_button(left_layout, "New / Clear", self.new_entry)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        form = QFormLayout()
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
        form.addRow("Email", emails)

        self.version = QLineEdit()
        version_row = QHBoxLayout()
        version_row.addWidget(self.version, 1)
        add_button(version_row, "+1", self.increment_version)
        form.addRow("Version", version_row)
        self.length = QLineEdit()
        form.addRow("Length", self.length)

        rules = QHBoxLayout()
        self.rules = {name: QCheckBox(name.title()) for name in engine.POOLS}
        for checkbox in self.rules.values():
            rules.addWidget(checkbox)
        form.addRow("Rules", rules)
        self.password = SecretField(readonly=True)
        form.addRow("Password", self.password)
        right_layout.addLayout(form)
        add_button(right_layout, "Generate Password", self.generate)
        entry_actions = QHBoxLayout()
        add_button(entry_actions, "Save Entry", self.save_entry)
        add_button(entry_actions, "Delete Entry", self.delete_entry)
        right_layout.addLayout(entry_actions)
        right_layout.addStretch(1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

        self.search.textChanged.connect(self.refresh_table)
        self.table.currentCellChanged.connect(self.choose_row)
        for field in (self.label, self.version, self.length, self.password.entry):
            field.textChanged.connect(self.update_indicator)
        self.email.editTextChanged.connect(self.update_indicator)
        for checkbox in self.rules.values():
            checkbox.toggled.connect(self.update_indicator)
        return splitter

    def snapshot(self):
        return (self.label.text(), self.email.currentText(), self.version.text(),
                self.length.text(), *(box.isChecked() for box in self.rules.values()),
                self.password.entry.text())

    def draft(self):
        return self.snapshot() != self.baseline

    def update_indicator(self):
        if self.editing:
            return
        if self.draft():
            self.indicator.setText("Entry draft")
        else:
            self.indicator.setText("Unsaved" if self.dirty else "Saved")

    def mark_dirty(self):
        self.dirty = True
        self.update_indicator()

    def sync_notes(self):
        notes = self.notes.document().toRawText().replace("\u2029", "\n")
        if notes != self.vault["notes"]:
            self.vault["notes"] = notes
            self.mark_dirty()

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
            self.version.setText("1")
            self.length.setText("16")
            for checkbox in self.rules.values():
                checkbox.setChecked(True)
        else:
            self.label.setText(account["label"])
            self.refresh_emails(account["email"])
            self.version.setText(str(account["version"]))
            self.length.setText(str(account["length"]))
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
        try:
            version = int(self.version.text())
            length = int(self.length.text())
        except ValueError:
            raise engine.VaultError("Version and length must be integers.") from None
        return {
            "label": self.label.text(),
            "email": self.email.currentText(),
            "version": version,
            "length": length,
            "rules": {name: checkbox.isChecked() for name, checkbox in self.rules.items()},
        }

    def increment_version(self):
        try:
            version = int(self.version.text())
            if version < 1:
                raise ValueError
            self.version.setText(str(version + 1))
        except ValueError:
            self.status.setText("Version must be a positive integer.")
            return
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
        try:
            params = self.params()
        except engine.VaultError as exc:
            self.status.setText(str(exc))
            return
        key2 = self.key2.entry.text()

        def generated(password):
            self.generated_for = params
            self.password.entry.setText(password)
            self.status.setText("Password generated. Use Save Entry to keep it.")

        self.window.run(self, "Generating password...",
                        lambda: engine.generate_password(key2, **params), generated)

    def save_entry(self):
        try:
            params = self.params()
        except engine.VaultError as exc:
            self.status.setText(str(exc))
            return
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
        self.status.setText(self.window.copy_password(account["password"]))

    def can_leave(self):
        return not (self.dirty or self.draft()) or confirm(
            self, "Discard unsaved changes?", "Discard unsaved vault changes and entry edits?",
        )

    def dispose(self):
        self.editing = True
        self.key2.reset()
        self.password.reset()
        self.label.setText("")
        self.version.setText("")
        self.length.setText("")
        self.email.clear()
        self.email.lineEdit().setText("")
        for checkbox in self.rules.values():
            checkbox.setChecked(False)
        with QSignalBlocker(self.search), QSignalBlocker(self.notes), QSignalBlocker(self.table):
            self.search.setText("")
            self.notes.clear()
            self.table.setRowCount(0)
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



class VaultWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Password vault")
        self.resize(940, 610)
        self.setMinimumSize(840, 550)
        self.appkey = bytearray()
        self.thread = None
        self.worker = None
        self.close_pending = False
        self.closing = False

        self.clipboard_sequence = None
        self.clipboard_text = None
        self.clipboard_timer = QTimer(self)
        self.clipboard_timer.setSingleShot(True)
        self.clipboard_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.clipboard_timer.timeout.connect(self.expire_clipboard)

        self.stack = QStackedWidget()
        self.gate = Gate(self)
        self.workspace = None
        self.stack.addWidget(self.gate)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

    def run(self, screen, message, task, done):
        if self.thread is not None:
            return
        self.work_screen = screen
        self.work_done = done
        self.work_result = None
        screen.status.setText(message)
        screen.setEnabled(False)

        self.thread = thread = QThread(self)
        self.worker = worker = VaultWorker(task)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self.work_succeeded)
        worker.failed.connect(self.work_failed)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self.finish_work)
        thread.start()

    @pyqtSlot(object)
    def work_succeeded(self, result):
        self.work_result = (True, result)
        self.thread.quit()

    @pyqtSlot(str)
    def work_failed(self, message):
        self.work_result = (False, message)
        self.thread.quit()

    @pyqtSlot()
    def finish_work(self):
        self.thread.deleteLater()
        self.thread = self.worker = None
        screen, done = self.work_screen, self.work_done
        success, result = self.work_result
        self.work_screen = self.work_done = self.work_result = None
        screen.setEnabled(True)
        screen.status.clear()
        if success:
            done(result)
        else:
            if screen is self.gate:
                self.wipe_key()
            screen.status.setText(result)
        if self.close_pending:
            self.close_pending = False
            self.close()

    def open_vault(self, path, vault):
        self.workspace = Workspace(self, path, vault)
        self.stack.addWidget(self.workspace)
        self.stack.setCurrentWidget(self.workspace)
        self.gate.reset()
        self.workspace.key2.setFocus()

    def wipe_key(self):
        self.appkey[:] = bytes(len(self.appkey))

    def reset(self):
        self.wipe_key()
        self.gate.reset()
        self.stack.setCurrentWidget(self.gate)
        if self.workspace is not None:
            workspace, self.workspace = self.workspace, None
            workspace.dispose()
            self.stack.removeWidget(workspace)
            workspace.deleteLater()
        self.clipboard_sequence = self.clipboard_text = None

    def lock(self):
        if self.thread is None and self.workspace is not None and self.workspace.can_leave():
            self.reset()
            self.clear_clipboard()

    def copy_password(self, password):
        try:
            if os.name == "nt":
                self.clipboard_sequence = windows_clipboard(int(self.winId()), password)
            else:
                QApplication.clipboard().setText(password)
                self.clipboard_text = password
        except OSError:
            return "Clipboard unavailable."
        self.clipboard_timer.start(20_000)
        return "Password copied for 20 seconds."

    def clear_clipboard(self):
        try:
            if os.name == "nt":
                windows_clipboard(int(self.winId()), expected_sequence=self.clipboard_sequence)
            else:
                clipboard = QApplication.clipboard()
                if self.clipboard_text is None or clipboard.text() == self.clipboard_text:
                    clipboard.clear()
        except OSError:
            self.clipboard_timer.start(200)
            return False
        self.clipboard_timer.stop()
        self.clipboard_sequence = self.clipboard_text = None
        return True

    def expire_clipboard(self):
        if self.closing:
            self.close()
        else:
            self.clear_clipboard()

    def closeEvent(self, event):
        if self.thread is not None:
            self.close_pending = True
            event.ignore()
            return
        if not self.closing:
            if self.workspace is not None and not self.workspace.can_leave():
                event.ignore()
                return
            self.closing = True
            self.reset()
            self.gate.setEnabled(False)
        if self.clear_clipboard():
            event.accept()
        else:
            event.ignore()
