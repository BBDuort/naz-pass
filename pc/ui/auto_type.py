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
        self.runner = TypingRunner(window, self.backend)
        self.hwnd = None
        self.picker = None
        self.target = None
        self.enabled = False

    def nativeEventFilter(self, event_type, message):
        if self.hwnd and bytes(event_type) == GENERIC_MESSAGE and message:
            event = w.MSG.from_address(int(message))
            if event.hWnd == self.hwnd and event.message == WM_HOTKEY and event.wParam == HOTKEY_ID:
                self.activate()
                return True, 0
        return False, 0

    def suspend(self):
        self.enabled = False
        self.unregister()

    def unregister(self):
        if self.hwnd:
            hwnd, self.hwnd = self.hwnd, None
            QApplication.instance().removeNativeEventFilter(self)
            self.backend.unregister(hwnd, HOTKEY_ID)
        self.runner.cancel()
        if self.picker is not None:
            self.picker.reject()

    def resume(self):
        self.enabled = True
        self.refresh()

    def refresh(self):
        self.unregister()
        workspace = self.window.workspace
        if not self.enabled or workspace is None:
            return
        shortcut = workspace.vault["settings"].get("auto_type_hotkey", engine.vault_fields.DEFAULT_AUTO_TYPE_HOTKEY)
        status = workspace.settings.hotkey_status
        if not shortcut:
            status.setText("Disabled.")
        elif self.backend is None:
            status.setText("Available only on Windows with a desktop session.")
        elif shortcut in WORKSPACE_SHORTCUTS:
            status.setText(f"{shortcut} is in use by NazPass. Choose another shortcut.")
        elif hwnd := self.window.effectiveWinId():
            if self.backend.register(int(hwnd), HOTKEY_ID, shortcut):
                self.hwnd = int(hwnd)
                QApplication.instance().installNativeEventFilter(self)
                status.setText(f"Active while unlocked. Press {shortcut} in the target window.")
            else:
                status.setText(f"Windows refused {shortcut}. It may be in use. Choose another shortcut.")
        else:
            status.setText("Waiting for a Windows window handle.")

    def activate(self):
        if self.window.check_idle_deadline():
            return
        workspace = self.window.workspace
        if not self.hwnd or workspace is None or not workspace.isEnabled() or self.picker or QApplication.activeModalWidget():
            return
        if self.runner.target is not None:
            self.runner.cancel()
            return
        target = self.backend.capture()
        if target is None or self.window.check_idle_deadline():
            return
        self.target = target
        self.picker = picker = AutoTypePicker(target, workspace.vault["accounts"])
        picker.setStyleSheet(self.window.styleSheet())
        picker.chosen.connect(self.choose)
        picker.finished.connect(self.dismiss)
        picker.show()
        if self.picker is picker:
            picker.raise_()
            picker.activateWindow()

    def dismiss(self):
        picker, self.picker = self.picker, None
        self.target = None
        picker.clear()
        picker.deleteLater()

    def choose(self, account, mode):
        if self.picker is None or self.window.check_idle_deadline():
            return
        target = self.target
        self.picker.accept()
        if not self.hwnd or self.window.check_idle_deadline():
            return
        if mode is None:
            self.window.copy_password(account["password"])
        else:
            self.runner.start(target, account, mode)
