"""Platform clipboard, vault file operations and background worker."""

import os
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from . import engine


# Keep the former single-file layouts protected alongside current package modules.
LEGACY_SOURCE_NAMES = {"engine.py", "ui.py"}
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 2


def _source_filenames(package_root):
    return {path.name.casefold() for path in package_root.rglob("*")
            if path.suffix.casefold() == ".py" and path.is_file()}


PROTECTED_NAMES = _source_filenames(Path(__file__).resolve().parents[1]) | LEGACY_SOURCE_NAMES


def windows_clipboard(owner, text=None, expected_sequence=None):
    """Return the sequence after a copy, or whether a guarded clear succeeded."""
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
        private = user.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
        if not private:
            raise OSError("Could not register clipboard privacy format")
        # Publish the history/sync exclusion and Unicode text in the same transaction.
        for fmt, data in ((private, b"\x01"), (CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))):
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
                block = None  # Windows now owns this allocation.
            finally:
                if block:
                    kernel.GlobalFree(block)
    finally:
        user.CloseClipboard()
    # Windows finalizes synthesized formats and their sequence number on close.
    return sequence()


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


def create_vault(path, key, replace, *, expected_revision=None, with_revision=False):
    vault = engine.empty_vault()
    if replace:
        revision = engine.save_vault(path, key, vault, expected_revision=expected_revision)
        return (vault, revision) if with_revision else vault

    # Publish the encrypted vault without overwriting a file created in the meantime.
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
    return (vault, revision) if with_revision else vault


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
