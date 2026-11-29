"""Main window, background task lifecycle and clipboard countdown."""

import os

from PyQt6.QtCore import QThread, QTimer, Qt, pyqtSlot
from PyQt6.QtWidgets import QApplication, QStackedWidget, QVBoxLayout, QWidget

from .gate import Gate
from .system import VaultWorker, windows_clipboard
from .widgets import APP_NAME, STYLESHEET
from .workspace import Workspace


class VaultWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setStyleSheet(STYLESHEET)
        self.resize(940, 610)
        self.setMinimumSize(840, 550)
        self.appkey = bytearray()
        self.thread = None
        self.worker = None
        self.close_pending = False
        self.closing = False

        self.clipboard_sequence = None
        self.clipboard_text = None
        self.clipboard_remaining = 0
        self.clipboard_timer = QTimer(self)
        self.clipboard_timer.setInterval(1000)
        self.clipboard_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.clipboard_timer.timeout.connect(self.tick_clipboard)
        self.clipboard_retry = QTimer(self)
        self.clipboard_retry.setSingleShot(True)
        self.clipboard_retry.setInterval(200)
        self.clipboard_retry.timeout.connect(self.retry_clipboard_clear)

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
        self.setWindowTitle(f"{APP_NAME} — {os.path.basename(path)}")
        self.gate.reset()
        self.workspace.key2.setFocus()

    def wipe_key(self):
        self.appkey[:] = bytes(len(self.appkey))

    def reset(self):
        self.wipe_key()
        self.gate.reset()
        self.stack.setCurrentWidget(self.gate)
        self.setWindowTitle(APP_NAME)
        if self.workspace is not None:
            workspace, self.workspace = self.workspace, None
            workspace.dispose()
            self.stack.removeWidget(workspace)
            workspace.deleteLater()

    def lock(self):
        if self.thread is None and self.workspace is not None and self.workspace.can_leave():
            self.clear_clipboard()
            self.reset()

    def copy_password(self, password):
        try:
            if os.name == "nt":
                self.clipboard_sequence = windows_clipboard(int(self.winId()), password)
            else:
                QApplication.clipboard().setText(password)
                self.clipboard_text = password
        except OSError:
            self.workspace.clipboard_status.setText("Clipboard unavailable.")
            return
        self.clipboard_retry.stop()
        self.clipboard_remaining = 20
        self.show_clipboard_countdown()
        self.clipboard_timer.start()

    def show_clipboard_countdown(self):
        self.workspace.clipboard_status.setText(
            f"Password copied — clearing in {self.clipboard_remaining}s..."
        )

    def tick_clipboard(self):
        self.clipboard_remaining -= 1
        if self.clipboard_remaining > 0:
            self.show_clipboard_countdown()
        else:
            self.clear_clipboard()

    def clear_clipboard(self):
        self.clipboard_timer.stop()
        self.clipboard_remaining = 0
        if self.clipboard_sequence is None and self.clipboard_text is None:
            return True
        try:
            if os.name == "nt":
                cleared = windows_clipboard(int(self.winId()), expected_sequence=self.clipboard_sequence)
            else:
                clipboard = QApplication.clipboard()
                cleared = clipboard.text() == self.clipboard_text
                if cleared:
                    clipboard.clear()
        except OSError:
            if self.workspace is not None:
                self.workspace.clipboard_status.setText("Clipboard busy. Retrying...")
            self.clipboard_retry.start()
            return False
        self.clipboard_retry.stop()
        self.clipboard_sequence = self.clipboard_text = None
        if self.workspace is not None:
            message = "Clipboard cleared." if cleared else "Clipboard changed externally; left untouched."
            self.workspace.clipboard_status.setText(message)
        return True

    def retry_clipboard_clear(self):
        if self.closing:
            self.close()
        else:
            self.clear_clipboard()

    def closeEvent(self, event):
        if self.thread is not None:
            self.clear_clipboard()
            self.close_pending = True
            event.ignore()
            return
        if not self.closing and self.workspace is not None and not self.workspace.can_leave():
            event.ignore()
            return
        cleared = self.clear_clipboard()
        if not self.closing:
            self.closing = True
            self.reset()
            self.gate.setEnabled(False)
        if cleared:
            event.accept()
        else:
            event.ignore()
