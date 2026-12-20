from ctypes import wintypes as w

from PyQt6.QtCore import QAbstractNativeEventFilter
from PyQt6.QtWidgets import QApplication

from . import engine
from .auto_type_picker import AutoTypePicker
from .auto_type_runner import TypingRunner
from .auto_type_windows import windows_backend


WM_HOTKEY = 0x0312
HOTKEY_ID = 0x4E50
GENERIC_MESSAGE = b"windows_generic_MSG"
WORKSPACE_SHORTCUTS = {"Ctrl+L", "Ctrl+S", "Ctrl+N", "Ctrl+F"}


class AutoType(QAbstractNativeEventFilter):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.backend = windows_backend()
        self.runner = TypingRunner(window, self.backend, on_done=self.typing_finished)
        self.hwnd = None
        self.registered_shortcut = None
        self.picker = None
        self.target = None
        self.enabled = True
        self.pending_ephemeral = False
        self.pending_target = None
        self.ephemeral_session = False
        self.handling_choice = False

    def nativeEventFilter(self, event_type, message):
        if self.hwnd and bytes(event_type) == GENERIC_MESSAGE and message:
            event = w.MSG.from_address(int(message))
            if event.hWnd == self.hwnd and event.message == WM_HOTKEY and event.wParam == HOTKEY_ID:
                self.activate()
                return True, 0
        return False, 0

    def clear_ephemeral(self):
        self.pending_ephemeral = False
        self.pending_target = None
        self.ephemeral_session = False

    def suspend(self):
        self.enabled = False
        self.clear_ephemeral()
        self.unregister()

    def reset_session(self):
        self.clear_ephemeral()
        self.unregister()
        if not self.window.closing:
            self.enabled = True
            self.refresh()
        else:
            self.enabled = False

    def unregister_hotkey(self):
        if self.hwnd:
            hwnd, self.hwnd = self.hwnd, None
            self.registered_shortcut = None
            app = QApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self)
            self.backend.unregister(hwnd, HOTKEY_ID)

    def unregister(self):
        self.unregister_hotkey()
        self.runner.cancel()
        if self.picker is not None:
            self.picker.reject()

    def resume(self):
        self.enabled = True
        self.refresh()

    def refresh(self):
        if not self.enabled or self.window.closing:
            self.unregister()
            return
        default = engine.vault_fields.DEFAULT_AUTO_TYPE_HOTKEY
        workspace = self.window.workspace
        if workspace is None:
            if self.backend is None:
                self.unregister()
                return
            raw_hwnd = self.window.effectiveWinId()
            hwnd = int(raw_hwnd) if raw_hwnd else None
            if hwnd and self.hwnd == hwnd and self.registered_shortcut == default:
                return
            self.unregister()
            if hwnd and self.backend.register(hwnd, HOTKEY_ID, default):
                self.hwnd = hwnd
                self.registered_shortcut = default
                QApplication.instance().installNativeEventFilter(self)
            return
        shortcut = workspace.vault["settings"].get("auto_type_hotkey", default)
        status = workspace.settings.hotkey_status
        if not shortcut:
            self.unregister()
            status.setText(f"Disabled while unlocked. Resets to {default} when locked.")
        elif self.backend is None:
            self.unregister()
            status.setText("Available only on Windows with a desktop session.")
        elif shortcut in WORKSPACE_SHORTCUTS:
            self.unregister()
            status.setText(f"{shortcut} is in use by NazPass. Choose another shortcut.")
        elif raw_hwnd := self.window.effectiveWinId():
            hwnd = int(raw_hwnd)
            active = self.hwnd == hwnd and self.registered_shortcut == shortcut
            if not active:
                self.unregister()
                active = bool(self.backend.register(hwnd, HOTKEY_ID, shortcut))
                if active:
                    self.hwnd = hwnd
                    self.registered_shortcut = shortcut
                    QApplication.instance().installNativeEventFilter(self)
            if active:
                if shortcut == default:
                    status.setText(f"Active while unlocked or locked. Press {shortcut} in the target window.")
                else:
                    status.setText(f"Active while unlocked ({shortcut}). Resets to {default} when locked.")
            else:
                status.setText(f"Windows refused {shortcut}. It may be in use. Choose another shortcut.")
        else:
            self.unregister()
            status.setText("Waiting for a Windows window handle.")

    def activate(self):
        if not self.hwnd or QApplication.activeModalWidget():
            return
        if self.window.workspace is not None:
            if not self.window.check_idle_deadline():
                if not self.window.workspace.isEnabled() or self.picker:
                    return
                if self.runner.target is not None:
                    self.runner.cancel()
                    return
                target = self.backend.capture()
                if target is None or self.window.check_idle_deadline():
                    return
                self.open_picker(target, ephemeral=False)
                return
        self.activate_locked()

    def activate_locked(self):
        if (self.window.workspace is not None or self.window.closing or self.window.thread is not None
                or not self.window.gate.isEnabled() or self.picker is not None
                or QApplication.activeModalWidget() is not None or self.backend is None):
            return
        target = self.backend.capture()
        if target is not None:
            self.pending_ephemeral = True
            self.pending_target = target
        else:
            self.clear_ephemeral()
        self.window.bring_to_foreground()
        if self.window.gate.path and not self.window.gate.creating:
            self.window.gate.key.setFocus()

    def target_valid(self, target):
        return target is not None and self.backend is not None and self.backend.pid(target.hwnd) == target.pid

    def complete_ephemeral_unlock(self):
        if not self.pending_ephemeral:
            return
        target = self.pending_target
        self.pending_ephemeral = False
        self.pending_target = None
        if self.target_valid(target):
            self.open_picker(target, ephemeral=True)
        else:
            self.window.lock_workspace()
            self.window.gate.banner.notify("Auto-Type cancelled. The target changed.", "warning", animate=False)

    def open_picker(self, target, *, ephemeral):
        self.target = target
        self.ephemeral_session = ephemeral
        self.picker = picker = AutoTypePicker(target, self.window.workspace.vault["accounts"], ephemeral=ephemeral)
        picker.setStyleSheet(self.window.styleSheet())
        picker.chosen.connect(self.choose)
        picker.open_vault_requested.connect(self.open_vault_window)
        picker.finished.connect(self.dismiss)
        picker.show()
        if self.picker is picker:
            picker.raise_()
            picker.activateWindow()

    def open_vault_window(self):
        if self.picker is None or self.window.check_idle_deadline():
            return
        self.picker.reject()
        if self.window.workspace is not None:
            self.window.bring_to_foreground()

    def dismiss(self):
        picker, self.picker = self.picker, None
        self.target = None
        if picker is not None:
            picker.clear()
            picker.deleteLater()
        if self.ephemeral_session and not self.handling_choice:
            self.finish_ephemeral()

    def choose(self, account, mode):
        if self.picker is None or self.window.check_idle_deadline():
            return
        target = self.target
        ephemeral = self.ephemeral_session
        self.handling_choice = True
        try:
            self.picker.accept()
            if not self.enabled or self.window.workspace is None or self.window.check_idle_deadline():
                return
            if mode is None:
                copied = self.window.copy_password(account["password"])
                if ephemeral:
                    self.finish_ephemeral(preserve_clipboard=copied)
            else:
                self.runner.start(target, account, mode)
                if ephemeral and self.runner.target is None:
                    self.finish_ephemeral()
        finally:
            self.handling_choice = False

    def typing_finished(self, reason):
        if self.ephemeral_session:
            self.finish_ephemeral(reason=reason)

    def finish_ephemeral(self, *, preserve_clipboard=False, reason=None):
        if not self.ephemeral_session:
            return
        self.clear_ephemeral()
        if self.window.workspace is not None:
            self.window.lock_workspace(preserve_clipboard=preserve_clipboard)
        if reason and self.window.workspace is None and not preserve_clipboard:
            self.window.gate.banner.notify(reason, "warning", animate=False)
