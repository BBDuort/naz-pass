import ctypes as c
import os
from time import monotonic

from PyQt6.QtCore import Qt, QTimer

from .auto_type_input import input_step, typing_buffer, wipe


STEP_MS = 10
FOCUS_TIMEOUT_SECONDS = 1
MODIFIER_TIMEOUT_SECONDS = 2


class TypingRunner:
    def __init__(self, window, backend, on_done=None):
        self.window = window
        self.backend = backend
        self.on_done = on_done
        self.timer = QTimer(window)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.buffer = bytearray()
        self.target = None
        self.cancel()

    def cancel(self, reason=None):
        was_running = self.target is not None or bool(self.buffer)
        self.timer.stop()
        self.target = None
        wipe(self.buffer)
        self.offset = 0
        self.focused = False
        self.deadline = None
        if reason and self.window.workspace is not None:
            self.window.active_banner.notify(reason, "warning")
        if was_running and self.on_done is not None:
            self.on_done(reason)

    def start(self, target, account, mode):
        self.cancel()
        if target.elevated is not False or target.pid == os.getpid() or not self.unlocked():
            return
        try:
            self.buffer = typing_buffer(account, mode)
        except ValueError as error:
            self.cancel(str(error))
            return
        self.target = target
        if not self.valid_focus(allow_return=True):
            self.cancel("Auto-Type cancelled. The target changed.")
            return
        self.deadline = monotonic() + FOCUS_TIMEOUT_SECONDS
        self.backend.restore(target.hwnd)
        if self.target is not None:
            self.timer.start(STEP_MS)
            self.step()

    def unlocked(self):
        return self.window.workspace is not None and not self.window.check_idle_deadline()

    def valid_focus(self, *, allow_return=False):
        target = self.target
        if self.backend.pid(target.hwnd) != target.pid:
            return False
        current = self.backend.foreground()
        if current == target.hwnd:
            return True
        return allow_return and (not current or self.backend.pid(current) == os.getpid())

    def step(self):
        if self.target is None or not self.unlocked():
            self.cancel()
            return
        if not self.valid_focus(allow_return=not self.focused):
            self.cancel("Auto-Type cancelled. The target changed.")
            return
        now = monotonic()
        if self.deadline is not None and now >= self.deadline:
            self.cancel("Auto-Type timed out waiting for focus or modifier release.")
            return
        if not self.focused:
            if self.backend.foreground() != self.target.hwnd:
                return
            self.focused = True
            self.deadline = now + MODIFIER_TIMEOUT_SECONDS
        if self.backend.modifiers_down():
            if self.offset:
                self.cancel("Auto-Type cancelled. A modifier was pressed.")
            return
        self.deadline = None
        events, offset = input_step(self.buffer, self.offset)
        try:
            if not self.unlocked() or not self.valid_focus():
                self.cancel()
                return
            if not self.backend.send(events):
                self.cancel("Auto-Type interrupted. Check the target before trying Copy Password.")
                return
        finally:
            c.memset(c.addressof(events), 0, c.sizeof(events))
        if self.target is None:
            return
        if not self.valid_focus():
            self.cancel("Auto-Type cancelled. The target changed.")
            return
        self.offset = offset
        if self.offset == len(self.buffer):
            self.cancel()
