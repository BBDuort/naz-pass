import ctypes as c
from ctypes import wintypes as w
import ntpath
import os

from .auto_type_input import INPUT
from .auto_type_match import Target
from .system import _is_headless_platform


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
MAX_PATH_CHARS = 32768
TITLE_CHARS = 1024
VK_LSHIFT, VK_RSHIFT = 0xA0, 0xA1
VK_LCONTROL, VK_RCONTROL = 0xA2, 0xA3
VK_LMENU, VK_RMENU = 0xA4, 0xA5
VK_LWIN, VK_RWIN = 0x5B, 0x5C
MODIFIER_KEYS = (VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU, VK_LWIN, VK_RWIN)
KEY_DOWN = 0x8000
MOD_NOREPEAT = 0x4000
MODIFIERS = {"Alt": 0x0001, "Ctrl": 0x0002, "Shift": 0x0004, "Win": 0x0008}
VK_F1 = 0x70
SW_RESTORE = 9


def windows_backend():
    if os.name == "nt" and not _is_headless_platform():
        try:
            return Windows()
        except (OSError, AttributeError):
            pass
    return None


def bind(function, result, *arguments):
    function.restype = result
    function.argtypes = arguments
    return function


class Windows:
    def __init__(self):
        user = c.WinDLL("user32")
        kernel = c.WinDLL("kernel32")
        security = c.WinDLL("advapi32")
        self.register_key = bind(user.RegisterHotKey, w.BOOL, w.HWND, c.c_int, w.UINT, w.UINT)
        self.unregister = bind(user.UnregisterHotKey, w.BOOL, w.HWND, c.c_int)
        self.foreground = bind(user.GetForegroundWindow, w.HWND)
        self.restore = bind(user.SetForegroundWindow, w.BOOL, w.HWND)
        self.is_iconic = bind(user.IsIconic, w.BOOL, w.HWND)
        self.show_window = bind(user.ShowWindow, w.BOOL, w.HWND, c.c_int)
        self.window_pid = bind(user.GetWindowThreadProcessId, w.DWORD, w.HWND, w.LPDWORD)
        self.window_text = bind(user.GetWindowTextW, c.c_int, w.HWND, w.LPWSTR, c.c_int)
        self.open_process = bind(kernel.OpenProcess, w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.process_path = bind(kernel.QueryFullProcessImageNameW, w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, w.LPDWORD)
        self.current_process = bind(kernel.GetCurrentProcess, w.HANDLE)
        self.close = bind(kernel.CloseHandle, w.BOOL, w.HANDLE)
        self.open_token = bind(security.OpenProcessToken, w.BOOL, w.HANDLE, w.DWORD, c.POINTER(w.HANDLE))
        self.token_info = bind(security.GetTokenInformation, w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD, w.LPDWORD)
        self.key_state = bind(user.GetAsyncKeyState, c.c_short, c.c_int)
        self.send_input = bind(user.SendInput, w.UINT, w.UINT, c.POINTER(INPUT), c.c_int)

    def register(self, hwnd, identifier, shortcut):
        *modifiers, key = shortcut.split("+")
        flags = MOD_NOREPEAT
        for modifier in modifiers:
            flags |= MODIFIERS[modifier]
        virtual_key = ord(key) if len(key) == 1 else VK_F1 + int(key[1:]) - 1
        return self.register_key(hwnd, identifier, flags, virtual_key)

    def pid(self, hwnd):
        value = w.DWORD()
        return value.value if self.window_pid(hwnd, c.byref(value)) else None

    def elevated(self, process):
        token = w.HANDLE()
        if not self.open_token(process, TOKEN_QUERY, c.byref(token)):
            return None
        try:
            flag, size = w.DWORD(), w.DWORD()
            if self.token_info(token, TOKEN_ELEVATION, c.byref(flag), c.sizeof(flag), c.byref(size)):
                return bool(flag.value)
            return None
        finally:
            self.close(token)

    def process_info(self, pid):
        handle = self.open_process(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return "", None
        try:
            path = c.create_unicode_buffer(MAX_PATH_CHARS)
            size = w.DWORD(len(path))
            name = ntpath.basename(path.value) if self.process_path(handle, 0, path, c.byref(size)) else ""
            return name, self.elevated(handle)
        finally:
            self.close(handle)

    def capture(self):
        hwnd = self.foreground()
        pid = self.pid(hwnd) if hwnd else None
        if not pid or pid == os.getpid():
            return None
        title = c.create_unicode_buffer(TITLE_CHARS)
        self.window_text(hwnd, title, len(title))
        name, elevated = self.process_info(pid)
        uipi = elevated is True and self.elevated(self.current_process()) is False
        if self.foreground() != hwnd or self.pid(hwnd) != pid:
            return None
        return Target(hwnd, pid, title.value, name, elevated, uipi)

    def modifiers_down(self):
        return any(self.key_state(key) & KEY_DOWN for key in MODIFIER_KEYS)

    def focus_window(self, hwnd):
        if self.is_iconic(hwnd):
            self.show_window(hwnd, SW_RESTORE)
        return bool(self.restore(hwnd))

    def send(self, events):
        return self.send_input(len(events), events, c.sizeof(INPUT)) == len(events)
