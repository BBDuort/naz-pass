import hmac
from copy import deepcopy

from PyQt6.QtCore import QTimer

from . import engine
from .system import check_vault_path
from .vault_commit import VaultCommit


NOTEPAD_DEBOUNCE_MS = 1600


def clear_containers(value):
    if isinstance(value, (dict, list)):
        children = value.values() if isinstance(value, dict) else value
        for child in children:
            clear_containers(child)
        value.clear()


class VaultWrite:
    def __init__(self, workspace, new_key=None):
        self.path = workspace.path
        self.revision = workspace.revision
        self.snapshot = deepcopy(workspace.vault)
        self.key = bytearray(workspace.window.appkey if new_key is None else new_key)
        self.commit = VaultCommit(rotating=new_key is not None)

    def clear(self):
        self.key[:] = bytes(len(self.key))
        clear_containers(self.snapshot)

    def __call__(self):
        try:
            check_vault_path(self.path)
            return engine.save_vault(
                self.path, self.key, self.snapshot, expected_revision=self.revision,
                check_active=self.commit.check_active, before_commit=self.commit.begin,
            )
        finally:
            self.clear()


class VaultSaves:
    def __init__(self, workspace):
        self.workspace = workspace
        self.version = self.saved_version = 0
        self.writing = None
        self.manual_pending = False
        self.error = None
        self.debounce = QTimer(workspace)
        self.debounce.setInterval(NOTEPAD_DEBOUNCE_MS)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.resume)

    @property
    def automatic(self):
        return self.workspace.vault["settings"]["auto_save"]

    @property
    def dirty(self):
        return self.version != self.saved_version

    @property
    def pending(self):
        return self.manual_pending or (self.automatic and self.dirty and not self.error)

    def changed(self, *, typing=False):
        self.version += 1
        if not self.error and self.workspace.banner.message.text():
            self.workspace.banner.clear()
        if typing and self.automatic and not self.error and not self.manual_pending:
            self.debounce.start()
        else:
            self.debounce.stop()
            self.resume()
        self.workspace.update_indicator()

    def flush_notes(self):
        if self.debounce.isActive():
            self.debounce.stop()
            self.resume()

    def resume(self):
        if self.pending and not self.debounce.isActive() and self.workspace.window.thread is None:
            self.start(manual=self.manual_pending)

    def request(self, new_key=None):
        window = self.workspace.window
        if new_key is not None:
            if window.thread is not None or hmac.compare_digest(new_key, window.appkey):
                new_key[:] = bytes(len(new_key))
                message = ("Wait for the current operation." if window.thread is not None
                           else "The new Key 1 must differ from the current Key 1.")
                self.workspace.banner.notify(message, "warning")
                return
        self.debounce.stop()
        if window.thread is not None:
            self.manual_pending = self.version != self.writing
            return
        self.start(manual=True, new_key=new_key)

    def start(self, *, manual, new_key=None):
        workspace = self.workspace
        write = VaultWrite(workspace, new_key)
        self.writing = self.version
        self.manual_pending = False
        self.error = None
        workspace.update_indicator()

        def saved(revision):
            workspace.revision = revision
            self.saved_version = self.writing
            self.writing = None
            workspace.update_indicator()
            if manual and not self.dirty:
                message = "Master key changed and vault saved." if write.commit.rotating else "Vault saved."
                if workspace.editor.draft():
                    message += " Your entry draft is still open."
                workspace.banner.notify(message, "success")

        workspace.window.run(workspace, "Saving encrypted vault…", write, saved,
                             new_key=new_key, commit=write.commit, background=new_key is None)

    def failure(self, message):
        self.debounce.stop()
        self.writing = None
        self.manual_pending = False
        self.error = message
        self.workspace.update_indicator()

    def detach(self):
        self.debounce.stop()
        if self.pending and self.version != self.writing:
            return VaultWrite(self.workspace)
        return None
