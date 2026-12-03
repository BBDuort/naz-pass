"""Main window, background task lifecycle and clipboard countdown."""

import os

from PyQt6.QtCore import QElapsedTimer, QEvent, QThread, QTimer, Qt, pyqtSlot
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication, QDialog, QMenu, QVBoxLayout, QWidget

from .gate import Gate
from . import engine
from .system import VaultWorker, windows_clipboard
from .theme import TOKENS, apply_theme
from .transitions import FadeStack, ThemeTransition
from .widgets import (
    APP_TITLE, CLIPBOARD_RETRY_MS, CLIPBOARD_TICK_MS, CLIPBOARD_TIMEOUT_MS, IDLE_LOCK_MS,
    MILLISECONDS_PER_MINUTE, add_button,
)
from .workspace import Workspace


WINDOW_DEFAULT_SIZE = (840, 540)
WINDOW_MIN_SIZE = (700, 480)
THEME_TOGGLE_MIN_WIDTH = 112


class VaultWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setObjectName("vaultWindow")
        self.dark = True
        apply_theme(self, self.dark)
        self.resize(*WINDOW_DEFAULT_SIZE)
        self.setMinimumSize(*WINDOW_MIN_SIZE)
        self.appkey = bytearray()
        self.thread = None
        self.worker = None
        self.close_pending = False
        self.closing = False

        self.clipboard_sequence = None
        self.clipboard_text = None
        self.clipboard_elapsed = QElapsedTimer()
        self.clipboard_timer = QTimer(self)
        self.clipboard_timer.setInterval(CLIPBOARD_TICK_MS)
        self.clipboard_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.clipboard_timer.timeout.connect(self.tick_clipboard)
        self.clipboard_retry = QTimer(self)
        self.clipboard_retry.setSingleShot(True)
        self.clipboard_retry.setInterval(CLIPBOARD_RETRY_MS)
        self.clipboard_retry.timeout.connect(self.retry_clipboard_clear)

        self.idle_timer = QTimer(self)
        self.idle_timer.setSingleShot(True)
        self.idle_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.idle_timer.setInterval(IDLE_LOCK_MS)
        self.idle_timer.timeout.connect(self.auto_lock)
        self.pending_key = None
        self.stack = FadeStack()
        self.gate = Gate(self)
        self.workspace = None
        self.stack.addWidget(self.gate)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.addWidget(self.stack)
        self.theme_transition = ThemeTransition(self)

        QApplication.instance().installEventFilter(self)

    def toggle_theme(self):
        self.dark = not self.dark
        self.theme_transition.set_dark(self.dark)
        self.gate.theme_button.setText(self.theme_label())
        if self.workspace is not None:
            self.workspace.theme_button.setText(self.theme_label())

    def add_theme_toggle(self, layout):
        button = add_button(layout, self.theme_label(), self.toggle_theme)
        button.setMinimumWidth(THEME_TOGGLE_MIN_WIDTH)
        return button

    def theme_label(self):
        return "Switch to Light" if self.dark else "Switch to Dark"

    def eventFilter(self, watched, event):
        if self.workspace is not None and event.type() in (
            QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel, QEvent.Type.TouchBegin,
            QEvent.Type.TouchUpdate,
        ):
            self.idle_timer.start()
        return super().eventFilter(watched, event)

    def run(self, screen, message, task, done, *, new_key=None, commit=None):
        if self.thread is not None:
            return
        self.pending_key = new_key
        self.commit = commit
        self.lock_notice = None
        self.write_cancelled = False
        self.work_screen = screen
        self.work_done = done
        self.work_result = None
        screen.banner.notify(message)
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
        if screen is None:
            self.gate.setEnabled(True)
            if self.commit is not None and not self.write_cancelled:
                message = self.commit.outcome(success, result == engine.vault_crypto.KEY_STATE_UNVERIFIED)
                self.gate.banner.notify(f"{self.lock_notice} {message}", "success" if success else "error")
        else:
            screen.setEnabled(True)
            screen.banner.clear()
            if success:
                if self.pending_key is not None:
                    self.wipe_key()
                    self.appkey = self.pending_key
                    self.pending_key = None
                done(result)
            else:
                if screen is self.gate:
                    self.wipe_key()
                screen.banner.notify(result, "error")
        self.wipe_pending_key()
        self.commit = None
        if self.close_pending:
            self.close_pending = False
            self.close()

    def open_vault(self, path, vault, revision=None):
        self.workspace = Workspace(self, path, vault, revision)
        self.stack.addWidget(self.workspace)
        self.stack.setCurrentWidget(self.workspace)
        self.setWindowTitle(f"{APP_TITLE} — {os.path.basename(path)}")
        self.gate.reset()
        self.gate.banner.countdown(None)
        if self.clipboard_timer.isActive():
            self.tick_clipboard()
        self.workspace.explorer.search.setFocus()
        self.idle_timer.start()

    def wipe_key(self):
        self.appkey[:] = bytes(len(self.appkey))

    def wipe_pending_key(self):
        if self.pending_key is not None:
            self.pending_key[:] = bytes(len(self.pending_key))
            self.pending_key = None

    def auto_lock(self):
        self.lock_workspace(timed_out=True)

    def lock_workspace(self, *, timed_out=False):
        if self.workspace is None:
            return
        path = self.workspace.path
        QDrag.cancel()
        for popup in self.workspace.findChildren(QMenu):
            popup.close()
        for dialog in self.workspace.findChildren(QDialog):
            dialog.reject()
        minutes = IDLE_LOCK_MS // MILLISECONDS_PER_MINUTE
        notice = f"Vault locked after {minutes} minutes of inactivity." if timed_out else "Vault locked."
        if self.thread is not None:
            self.work_screen = self.work_done = None
            self.gate.setEnabled(False)
            self.lock_notice = notice
            if self.commit is not None:
                self.write_cancelled = self.commit.cancel_pending()
                status = "was cancelled before commit." if self.write_cancelled else "is finishing."
                notice = f"{notice} {self.commit.operation} {status}"
        self.clear_clipboard()
        self.reset()
        if timed_out or self.thread is not None:
            self.gate.set_path(path, creating=False)
            self.gate.banner.notify(notice)

    def reset(self):
        self.idle_timer.stop()
        self.wipe_pending_key()
        self.wipe_key()
        self.gate.reset()
        self.stack.setCurrentWidget(self.gate)
        self.setWindowTitle(APP_TITLE)
        if self.workspace is not None:
            workspace, self.workspace = self.workspace, None
            workspace.dispose()
            self.stack.removeWidget(workspace)
            workspace.deleteLater()

    def lock(self):
        if self.workspace is None:
            return
        if self.thread is not None:
            if self.commit is not None:
                self.lock_workspace()
        elif self.workspace.can_leave():
            self.lock_workspace()

    @property
    def active_banner(self):
        return self.stack.currentWidget().banner

    def copy_password(self, password):
        if not password:
            return False
        try:
            if os.name == "nt":
                self.clipboard_sequence = windows_clipboard(int(self.winId()), password)
            else:
                QApplication.clipboard().setText(password)
                self.clipboard_text = password
        except OSError:
            self.active_banner.notify("Clipboard unavailable.", "error")
            return False
        self.clipboard_retry.stop()
        self.clipboard_elapsed.start()
        self.active_banner.notify("Copied to clipboard.", "success")
        self.active_banner.countdown(CLIPBOARD_TIMEOUT_MS)
        self.clipboard_timer.start()
        return True

    def tick_clipboard(self):
        remaining = max(0, CLIPBOARD_TIMEOUT_MS - self.clipboard_elapsed.elapsed())
        if remaining or self.clear_clipboard():
            self.active_banner.countdown(remaining)

    def clear_clipboard(self):
        self.clipboard_timer.stop()
        report = self.workspace is not None or self.gate.banner.clip.isVisible()
        self.active_banner.countdown(None)
        self.gate.banner.countdown(None)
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
            if report:
                self.active_banner.notify("Clipboard busy. Retrying...", "warning")
            self.clipboard_retry.start()
            return False
        self.clipboard_retry.stop()
        self.clipboard_sequence = self.clipboard_text = None
        if report:
            message = "Clipboard cleared." if cleared else "Clipboard now contains a different item."
            self.active_banner.notify(message)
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
