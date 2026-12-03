"""Coordinate the disk commit boundary between the worker and window."""

from enum import Enum, auto
from threading import Lock

from . import engine


class CommitPhase(Enum):
    PENDING = auto()
    COMMITTING = auto()
    CANCELLED = auto()


class VaultCommit:
    def __init__(self, *, rotating=False):
        self.rotating = rotating
        self.phase = CommitPhase.PENDING
        self.guard = Lock()

    def cancel_pending(self):
        with self.guard:
            if self.phase is CommitPhase.COMMITTING:
                return False
            self.phase = CommitPhase.CANCELLED
            return True

    def check_active(self):
        with self.guard:
            if self.phase is CommitPhase.CANCELLED:
                raise engine.VaultError("Vault write cancelled before commit.")

    def begin(self):
        with self.guard:
            if self.phase is CommitPhase.CANCELLED:
                raise engine.VaultError("Vault write cancelled before commit.")
            self.phase = CommitPhase.COMMITTING

    @property
    def operation(self):
        return "Key 1 change" if self.rotating else "Vault save"

    def outcome(self, success, unverified):
        if success:
            return "Master key changed. Unlock with the new Key 1." if self.rotating else "Vault saved."
        if unverified:
            return f"{self.operation} failed. The active Key 1 could not be verified."
        return f"{self.operation} failed. Unlock with the previous Key 1."
