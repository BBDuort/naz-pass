import math
import os
from time import monotonic

from PyQt6.QtCore import QElapsedTimer, QEvent, QThread, QTimer, Qt, pyqtSlot
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication, QDialog, QMenu, QStackedWidget, QVBoxLayout, QWidget

from .auto_type import AutoType
from .gate import Gate
from .reveal import set_reveal_animations_enabled
from .reveal_dialogs import fade_dialog
from . import engine
from .system import VaultWorker, load_gate_theme, save_gate_theme, set_screenshot_protection, windows_clipboard
from .theme import TOKENS, apply_theme
from .theme_morph import ThemeMorph
from .motion import stop_motion
from .vault_commit import WRITE_CANCELLED
from .widgets import (
    APP_TITLE, CLIPBOARD_RETRY_MS, CLIPBOARD_TICK_MS, CLIPBOARD_TIMEOUT_MS, IDLE_LOCK_MS,
    MILLISECONDS_PER_MINUTE, MILLISECONDS_PER_SECOND,
)
from .workspace import Workspace


WINDOW_DEFAULT_SIZE = (840, 540)
WINDOW_MIN_SIZE = (700, 480)


class VaultWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setObjectName("vaultWindow")
        self.gate_theme = load_gate_theme()
        self.workspace = None
        apply_theme(self, self.gate_settings())
        self.resize(*WINDOW_DEFAULT_SIZE)
        self.setMinimumSize(*WINDOW_MIN_SIZE)
        self.appkey = bytearray()
        self.thread = None
        self.worker = None
        self.close_pending = False
        self.lock_pending = False
        self.closing = False
        self.queued_work = None
        self.final_write = None
        self.clipboard_timeout_ms = CLIPBOARD_TIMEOUT_MS

        self.clipboard_sequence = None
        self.clipboard_owner = None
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

        self.idle_timeout_ms = IDLE_LOCK_MS
        self.last_activity = None
        self.idle_timer = QTimer(self)
        self.idle_timer.setSingleShot(True)
        self.idle_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.idle_timer.setInterval(IDLE_LOCK_MS)
        self.idle_timer.timeout.connect(self.auto_lock)
        self.idle_deadline_timer = QTimer(self)
        self.idle_deadline_timer.setSingleShot(True)
        self.idle_deadline_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.idle_deadline_timer.timeout.connect(self.schedule_idle_deadline)
        self.pending_key = None
        self.stack = QStackedWidget()
        self.gate = Gate(self)
        self.stack.addWidget(self.gate)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.addWidget(self.stack)

        self.morph = ThemeMorph(self)
        self.auto_type = auto_type = AutoType(self)
        self.destroyed.connect(auto_type.unregister_hotkey)
        set_reveal_animations_enabled(engine.vault_fields.DEFAULT_REVEAL_ANIMATION)
        QApplication.instance().installEventFilter(self)

    def gate_settings(self):
        return engine.default_settings() | {"theme": self.gate_theme}

    def set_gate_theme(self, theme_id):
        self.gate_theme = save_gate_theme(theme_id)
        if self.workspace is None:
            self.apply_settings(self.gate_settings(), "theme")

    def toggle_gate_theme(self):
        fields = engine.vault_fields
        target = fields.THEME_CLEAN_LIGHT if self.gate_theme == fields.THEME_CARBON else fields.THEME_CARBON
        self.set_gate_theme(target)

    def screenshot_protection_enabled(self):
        if self.workspace is None:
            return True
        return self.workspace.vault["settings"]["protect_screenshots"]

    def apply_screenshot_protection(self):
        enabled = self.screenshot_protection_enabled()
        set_screenshot_protection(self, enabled)
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, QDialog) and widget.isVisible():
                set_screenshot_protection(widget, enabled)

    def showEvent(self, event):
        super().showEvent(event)
        self.apply_screenshot_protection()
        if not self.closing:
            self.auto_type.refresh()

    def bring_to_foreground(self):
        if self.isMinimized():
            self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        hwnd = self.effectiveWinId()
        if hwnd and self.auto_type.backend is not None:
            self.auto_type.backend.focus_window(int(hwnd))
        self.raise_()
        self.activateWindow()

    def apply_settings(self, settings, key=None):
        if key == "auto_type_hotkey":
            self.auto_type.refresh()
        if key in (None, "reveal_animation"):
            set_reveal_animations_enabled(
                settings.get("reveal_animation", engine.vault_fields.DEFAULT_REVEAL_ANIMATION)
            )
        if key in (None, "theme", "custom_colors", "custom_themes"):
            visible = self.gate.isVisible() if self.workspace is None else self.workspace.settings.isVisible()
            if key is not None and visible:
                self.morph.capture()
            elif key is None:
                self.morph.clear()
            if self.workspace is None:
                self.gate.theme_toggle.sync(self.gate_theme, animate=key is not None)
            apply_theme(self, settings)
            if self.workspace is not None:
                self.workspace.explorer.tree.refresh_icons()
                self.workspace.notes.tree.refresh_icons()
        if key in (None, "protect_screenshots"):
            self.apply_screenshot_protection()
        if key in (None, "idle_lock_minutes"):
            self.idle_timeout_ms = settings["idle_lock_minutes"] * MILLISECONDS_PER_MINUTE
            self.idle_timer.setInterval(self.idle_timeout_ms)
            if self.workspace is not None and key is not None:
                self.schedule_idle_deadline()
        if key in (None, "clipboard_clear_seconds"):
            self.clipboard_timeout_ms = settings["clipboard_clear_seconds"] * MILLISECONDS_PER_SECOND
            self.active_banner.set_timeout(self.clipboard_timeout_ms)
            if self.clipboard_timer.isActive():
                self.tick_clipboard()

    def eventFilter(self, watched, event):
        event_type = event.type()
        if isinstance(watched, QDialog) and event_type in (QEvent.Type.Show, QEvent.Type.WinIdChange):
            set_screenshot_protection(watched, self.screenshot_protection_enabled())
            if event_type == QEvent.Type.Show:
                fade_dialog(watched, self)
        elif watched is self and event_type == QEvent.Type.WinIdChange:
            set_screenshot_protection(self, self.screenshot_protection_enabled())
            if not self.closing:
                self.auto_type.refresh()
        if self.workspace is not None:
            if event_type in (QEvent.Type.WindowActivate, QEvent.Type.ApplicationStateChange):
                self.check_idle_deadline()
            elif event_type in (
                QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.MouseMove,
                QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel, QEvent.Type.TouchBegin,
                QEvent.Type.TouchUpdate,
            ):
                if self.check_idle_deadline():
                    return True
                self.reset_idle_activity()
        return super().eventFilter(watched, event)

    def remaining_idle_ms(self):
        if self.last_activity is None:
            return self.idle_timeout_ms
        elapsed_ms = (monotonic() - self.last_activity) * MILLISECONDS_PER_SECOND
        return self.idle_timeout_ms - elapsed_ms

    def check_idle_deadline(self):
        if self.workspace is None or self.last_activity is None:
            return False
        if self.remaining_idle_ms() <= 0:
            self.auto_lock()
            return True
        return False

    def schedule_idle_deadline(self):
        self.idle_deadline_timer.stop()
        if self.workspace is None or self.last_activity is None:
            return
        remaining = self.remaining_idle_ms()
        if remaining <= 0:
            self.auto_lock()
        else:
            self.idle_deadline_timer.start(math.ceil(remaining))

    def reset_idle_activity(self):
        self.last_activity = monotonic()
        self.idle_deadline_timer.stop()
        self.idle_timer.start()

    def run(self, screen, message, task, done, *, new_key=None, commit=None, background=False):
        if self.thread is not None:
            if self.background and commit is None:
                self.queued_work = (screen, message, task, done)
                screen.setEnabled(False)
            return
        self.background = background
        self.pending_key = new_key
        self.commit = commit
        self.write_cancelled = False
        self.work_screen = screen
        self.work_done = done
        self.work_result = None
        if not background:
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
            self.finish_locked_work(success, result)
        else:
            screen.setEnabled(True)
            if not self.background:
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
                    self.gate.shake.trigger()
                elif self.commit is not None:
                    screen.saves.failure(result)
                    self.close_pending = self.lock_pending = False
                    if not self.auto_type.enabled:
                        self.auto_type.resume()
                screen.banner.notify(result, "error")
        self.wipe_pending_key()
        if self.thread is not None:
            return
        self.commit = None
        self.resume_session(success)

    def resume_session(self, success):
        if self.queued_work is not None:
            work, self.queued_work = self.queued_work, None
            self.run(*work)
        elif self.workspace is not None:
            self.workspace.saves.resume()
            if self.workspace.saves.error and success:
                self.workspace.banner.notify(self.workspace.saves.error, "error")
        if self.thread is not None:
            if self.workspace is not None and (self.close_pending or self.lock_pending):
                self.workspace.setEnabled(False)
        elif self.close_pending:
            self.close_pending = self.lock_pending = False
            self.close()
        elif self.lock_pending:
            self.lock_pending = False
            self.lock()

    def finish_locked_work(self, success, result):
        write, self.final_write = self.final_write, None
        if write is not None:
            if success or self.commit is None:
                if self.commit is not None:
                    write.revision = result
                self.run(None, None, write, None, commit=write.commit, background=True)
                return
            write.clear()
        self.gate.setEnabled(True)
        if self.commit is not None and not (self.write_cancelled and result == WRITE_CANCELLED):
            message = self.commit.outcome(success, result == engine.vault_crypto.KEY_STATE_UNVERIFIED)
            if not success:
                self.close_pending = False
                message = f"{message} {result}"
            self.gate.banner.notify(f"{self.lock_notice} {message}", "success" if success else "error")

    def open_vault(self, path, vault, revision=None, *, creating=False):
        self.workspace = Workspace(self, path, vault, revision)
        self.workspace.tabs.currentChanged.connect(self.morph.clear)
        self.stack.addWidget(self.workspace)
        self.stack.setCurrentWidget(self.workspace)
        self.setWindowTitle(f"{APP_TITLE} — {os.path.basename(path)}")
        self.gate.reset()
        self.gate.banner.countdown(None)
        self.apply_settings(vault["settings"])
        self.workspace.explorer.search.setFocus()
        self.reset_idle_activity()
        self.auto_type.resume()
        if creating:
            self.auto_type.clear_ephemeral()
        else:
            self.auto_type.complete_ephemeral_unlock()

    def wipe_key(self):
        self.appkey[:] = bytes(len(self.appkey))

    def wipe_pending_key(self):
        if self.pending_key is not None:
            self.pending_key[:] = bytes(len(self.pending_key))
            self.pending_key = None

    def auto_lock(self):
        self.lock_workspace(timed_out=True)

    def lock_workspace(self, *, timed_out=False, preserve_clipboard=False):
        if self.workspace is None:
            return
        self.last_activity = None
        self.auto_type.suspend()
        path = self.workspace.path
        QDrag.cancel()
        for popup in self.workspace.findChildren(QMenu):
            popup.close()
        for dialog in self.workspace.findChildren(QDialog):
            dialog.reject()
        minutes = self.workspace.vault["settings"]["idle_lock_minutes"]
        unit = "minute" if minutes == 1 else "minutes"
        notice = f"Vault locked after {minutes} {unit} of inactivity." if timed_out else "Vault locked."
        self.workspace.settings.studio.flush()
        saves = self.workspace.saves
        saves.flush_notes()
        self.lock_pending = False
        self.queued_work = None
        if self.thread is not None:
            self.work_screen = self.work_done = None
            self.final_write = saves.detach()
            self.gate.setEnabled(False)
            self.lock_notice = notice
            if self.commit is not None:
                flush = saves.pending and not self.commit.rotating
                self.write_cancelled = not flush and self.commit.cancel_pending()
                status = "was cancelled before commit." if self.write_cancelled else "is finishing."
                notice = f"{notice} {self.commit.operation} {status}"
        if not preserve_clipboard:
            self.clear_clipboard()
        self.reset(preserve_clipboard=preserve_clipboard)
        self.gate.set_path(path, creating=False, clear_banner=not preserve_clipboard)
        if timed_out or self.thread is not None:
            self.gate.banner.notify(notice, animate=False)

    def reset(self, *, preserve_clipboard=False):
        self.auto_type.clear_ephemeral()
        self.auto_type.unregister()
        preserved_timeout = (
            self.clipboard_timeout_ms if preserve_clipboard and self.clipboard_timer.isActive() else None
        )
        self.idle_timer.stop()
        self.idle_deadline_timer.stop()
        self.last_activity = None
        self.wipe_pending_key()
        self.wipe_key()
        self.gate.reset()
        if preserved_timeout is None:
            self.gate.banner.reset()
        stop_motion(self)
        self.stack.setCurrentWidget(self.gate)
        self.setWindowTitle(APP_TITLE)
        if self.workspace is not None:
            workspace, self.workspace = self.workspace, None
            workspace.dispose()
            self.stack.removeWidget(workspace)
            workspace.deleteLater()
        self.apply_settings(self.gate_settings())
        if preserved_timeout is not None:
            self.clipboard_timeout_ms = preserved_timeout
            self.gate.banner.set_timeout(preserved_timeout)
            self.gate.banner.notify("Copied to clipboard.", "success", animate=False)
            self.tick_clipboard()
        self.auto_type.reset_session()

    def lock(self):
        self.auto_type.suspend()
        if self.workspace is None:
            return
        self.workspace.settings.studio.flush()
        self.workspace.saves.flush_notes()
        if self.thread is not None:
            self.lock_pending = True
            self.workspace.setEnabled(False)
        elif self.workspace.can_leave():
            self.lock_workspace()
        elif self.workspace is not None:
            self.auto_type.resume()

    @property
    def active_banner(self):
        return self.stack.currentWidget().banner

    def copy_password(self, password):
        if not password:
            return False
        try:
            if os.name == "nt":
                owner = int(self.winId())
                self.clipboard_sequence = windows_clipboard(owner, password)
                self.clipboard_owner = owner
            else:
                QApplication.clipboard().setText(password)
                self.clipboard_text = password
                self.clipboard_owner = None
        except OSError:
            self.active_banner.notify("Clipboard unavailable.", "error")
            return False
        self.clipboard_retry.stop()
        self.clipboard_elapsed.start()
        self.active_banner.notify("Copied to clipboard.", "success")
        self.active_banner.countdown(self.clipboard_timeout_ms)
        self.clipboard_timer.start()
        return True

    def tick_clipboard(self):
        remaining = max(0, self.clipboard_timeout_ms - self.clipboard_elapsed.elapsed())
        if remaining or self.clear_clipboard():
            self.active_banner.countdown(remaining)

    def clear_clipboard(self):
        self.clipboard_timer.stop()
        report = self.workspace is not None or not self.gate.banner.clip.isHidden()
        self.active_banner.countdown(None)
        self.gate.banner.countdown(None)
        if self.clipboard_sequence is None and self.clipboard_text is None:
            return True
        try:
            if os.name == "nt":
                owner = int(self.winId()) if self.clipboard_owner is None else self.clipboard_owner
                cleared = windows_clipboard(owner, expected_sequence=self.clipboard_sequence)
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
        self.clipboard_sequence = self.clipboard_text = self.clipboard_owner = None
        if self.workspace is None:
            self.clipboard_timeout_ms = CLIPBOARD_TIMEOUT_MS
            self.gate.banner.set_timeout(CLIPBOARD_TIMEOUT_MS)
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
        self.auto_type.suspend()
        if self.workspace is not None:
            self.workspace.settings.studio.flush()
            self.workspace.saves.flush_notes()
        if self.thread is not None:
            if self.workspace is not None:
                self.workspace.setEnabled(False)
            self.clear_clipboard()
            self.close_pending = True
            event.ignore()
            return
        if not self.closing and self.workspace is not None and not self.workspace.can_leave():
            if self.workspace is not None:
                self.auto_type.resume()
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
