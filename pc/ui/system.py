import os
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QSettings, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication

from . import engine


LEGACY_SOURCE_NAMES = {"engine.py", "ui.py"}
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 2
WDA_NONE = 0x00
WDA_MONITOR = 0x01
WDA_EXCLUDEFROMCAPTURE = 0x11
CLIPBOARD_MONITOR_EXCLUDE_FORMAT = "ExcludeClipboardContentFromMonitorProcessing"
CLIPBOARD_HISTORY_OPT_OUT_FORMAT = "CanIncludeInClipboardHistory"
CLIPBOARD_CLOUD_OPT_OUT_FORMAT = "CanUploadClipboardDataToCloud"
CLIPBOARD_MONITOR_EXCLUDE_DATA = b"\x01"
CLIPBOARD_OPT_OUT_DWORD = b"\x00\x00\x00\x00"
CLIPBOARD_PRIVACY_FORMATS = (
    (CLIPBOARD_MONITOR_EXCLUDE_FORMAT, CLIPBOARD_MONITOR_EXCLUDE_DATA),
    (CLIPBOARD_HISTORY_OPT_OUT_FORMAT, CLIPBOARD_OPT_OUT_DWORD),
    (CLIPBOARD_CLOUD_OPT_OUT_FORMAT, CLIPBOARD_OPT_OUT_DWORD),
)
HEADLESS_PLATFORMS = {"offscreen", "minimal"}
GATE_SETTINGS_ORG = "NazPass"
GATE_SETTINGS_APP = "NazPass"
GATE_THEME_KEY = "gate_theme"
RECENT_VAULT_PATH_KEY = "recent_vault_path"
GATE_THEMES = (engine.vault_fields.THEME_CARBON, engine.vault_fields.THEME_CLEAN_LIGHT)


def _source_filenames(package_root):
    return {path.name.casefold() for path in package_root.rglob("*")
            if path.suffix.casefold() == ".py" and path.is_file()}


PROTECTED_NAMES = _source_filenames(Path(__file__).resolve().parents[1]) | LEGACY_SOURCE_NAMES


def windows_clipboard(owner, text=None, expected_sequence=None):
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
            return False
        if not user.EmptyClipboard():
            raise OSError("Could not empty clipboard")
        if text is None:
            return True
        entries = []
        for name, payload in CLIPBOARD_PRIVACY_FORMATS:
            fmt = user.RegisterClipboardFormatW(name)
            if not fmt:
                raise OSError("Could not register clipboard privacy format")
            entries.append((fmt, payload))
        entries.append((CF_UNICODETEXT, (text + "\0").encode("utf-16-le")))
        for fmt, data in entries:
            block = kernel.GlobalAlloc(GMEM_MOVEABLE, len(data))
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
                block = None
            finally:
                if block:
                    kernel.GlobalFree(block)
    finally:
        user.CloseClipboard()
    return sequence()


def windows_clipboard_matches(owner, expected_sequence):
    if owner is None or expected_sequence is None or os.name != "nt" or _is_headless_platform():
        return False
    import ctypes as c
    from ctypes import wintypes as w

    try:
        user = c.windll.user32
        user.GetClipboardOwner.argtypes = ()
        user.GetClipboardOwner.restype = w.HWND
        user.GetClipboardSequenceNumber.argtypes = ()
        user.GetClipboardSequenceNumber.restype = w.DWORD
        return (
            user.GetClipboardOwner() == owner
            and user.GetClipboardSequenceNumber() == expected_sequence
        )
    except (AttributeError, OSError):
        return False


def _is_headless_platform():
    configured = os.environ.get("QT_QPA_PLATFORM", "").casefold()
    if configured:
        return configured in HEADLESS_PLATFORMS
    app = QApplication.instance()
    return app is not None and app.platformName().casefold() in HEADLESS_PLATFORMS


def _native_hwnd(widget):
    if widget is None or os.name != "nt" or _is_headless_platform():
        return None
    if hasattr(widget, "testAttribute") and not widget.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return None
    try:
        hwnd = int(widget.winId())
    except (RuntimeError, TypeError, ValueError):
        return None
    return hwnd or None


def set_screenshot_protection(widget, enabled):
    hwnd = _native_hwnd(widget)
    if hwnd is None:
        return False
    import ctypes as c
    from ctypes import wintypes as w

    try:
        user = c.windll.user32
        set_affinity = user.SetWindowDisplayAffinity
        set_affinity.argtypes = (w.HWND, w.DWORD)
        set_affinity.restype = w.BOOL
        if not enabled:
            return bool(set_affinity(hwnd, WDA_NONE))
        return bool(set_affinity(hwnd, WDA_EXCLUDEFROMCAPTURE) or set_affinity(hwnd, WDA_MONITOR))
    except (AttributeError, OSError):
        return False


def _normalize_gate_theme(theme_id):
    return theme_id if theme_id in GATE_THEMES else engine.vault_fields.THEME_CARBON


def load_gate_theme():
    settings = QSettings(GATE_SETTINGS_ORG, GATE_SETTINGS_APP)
    return _normalize_gate_theme(settings.value(GATE_THEME_KEY, engine.vault_fields.THEME_CARBON))


def save_gate_theme(theme_id):
    normalized = _normalize_gate_theme(theme_id)
    settings = QSettings(GATE_SETTINGS_ORG, GATE_SETTINGS_APP)
    settings.setValue(GATE_THEME_KEY, normalized)
    settings.sync()
    return normalized


def load_recent_vault_path():
    settings = QSettings(GATE_SETTINGS_ORG, GATE_SETTINGS_APP)
    value = settings.value(RECENT_VAULT_PATH_KEY, "")
    return value if isinstance(value, str) else ""


def save_recent_vault_path(path):
    settings = QSettings(GATE_SETTINGS_ORG, GATE_SETTINGS_APP)
    if path:
        normalized = os.path.normpath(path)
        settings.setValue(RECENT_VAULT_PATH_KEY, normalized)
    else:
        normalized = ""
        settings.remove(RECENT_VAULT_PATH_KEY)
    settings.sync()
    return normalized


def clear_recent_vault_path():
    settings = QSettings(GATE_SETTINGS_ORG, GATE_SETTINGS_APP)
    settings.remove(RECENT_VAULT_PATH_KEY)
    settings.sync()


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


def create_vault(path, key, replace, *, expected_revision=None):
    vault = engine.empty_vault()
    if replace:
        revision = engine.save_vault(path, key, vault, expected_revision=expected_revision)
        return vault, revision

    try:
        with tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as directory:
            staged = os.path.join(directory, "vault")
            revision = engine.save_vault(staged, key, vault)
            if os.name == "nt":
                os.rename(staged, path)
            else:
                os.link(staged, path)
    except FileExistsError:
        raise engine.VaultError("A file appeared at this path. Review it and submit again.") from None
    except OSError:
        raise engine.VaultError("Could not create the vault. Check the folder permissions.") from None
    return vault, revision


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
