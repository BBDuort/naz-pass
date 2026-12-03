"""Unlocked vault workspace with account and notepad tabs."""

import hmac
from copy import deepcopy

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget,
)

from . import engine
from .account_detail import AccountDetailCard
from .account_editor import AccountEditor
from .accounts_tree import AccountsTree
from .banner import NotificationBanner
from .notepad import Notepad
from .recipe_presentation import describe_recipe
from .system import check_vault_path
from .theme import TOKENS
from .transitions import FadeStack, FadeTabs
from .vault_commit import VaultCommit
from .tree_move import item_ancestors
from .widgets import SecretField, add_button, confirm, size_explorer_splitter


ACCOUNT_SPLITTER_SIZES = (255, 565)


def clear_containers(value):
    """Release nested vault values even when another component holds a container reference."""
    if isinstance(value, (dict, list)):
        children = value.values() if isinstance(value, dict) else value
        for child in children:
            clear_containers(child)
        value.clear()


def matches_key(text, master):
    candidate = bytearray(text, "utf-8")
    try:
        return hmac.compare_digest(candidate, master)
    finally:
        candidate[:] = bytes(len(candidate))


class Workspace(QWidget):
    def __init__(self, window, path, vault, revision=None):
        super().__init__()
        self.window = window
        self.path = path
        self.revision = engine.vault_revision(path) if revision is None else revision
        self.vault = vault
        self.selected = None
        self.editing_account = None
        self.draft_parent_id = None
        self.dirty = False
        self.banner = NotificationBanner(window.clear_clipboard)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["workspace_margins"])
        layout.setSpacing(TOKENS["workspace_spacing"])
        toolbar = QFrame()
        toolbar.setProperty("card", True)
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(*TOKENS["toolbar_margins"])
        self.indicator = QLabel()
        self.indicator.setProperty("badge", True)
        bar.addWidget(self.indicator)
        bar.addStretch(1)
        add_button(bar, "Save Vault", self.save).setProperty("primary", True)
        add_button(bar, "Change Key 1", self.change_master_key)
        self.theme_button = self.window.add_theme_toggle(bar)
        add_button(bar, "Lock", self.window.lock)
        layout.addWidget(toolbar)

        self.tabs = FadeTabs()
        self.accounts = self.build_accounts()
        self.tabs.addTab(self.accounts, "Accounts")
        self.notes = Notepad(vault["notes"], window.copy_password)
        self.notes.changed.connect(self.mark_dirty)
        self.tabs.addTab(self.notes, "Encrypted Notepad")
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.banner)
        self.notes.warning.connect(lambda message: self.banner.notify(message, "warning"))
        for key, action in (("Ctrl+S", self.save), ("Ctrl+L", self.window.lock),
                            ("Ctrl+F", self.focus_search), ("Ctrl+N", self.new_entry)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
        self.load_form(None)

    def build_accounts(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.explorer = AccountsTree(self, self.vault["accounts"])
        splitter.addWidget(self.explorer)

        self.panes = FadeStack()
        empty = QFrame()
        empty.setProperty("card", True)
        placeholder = QVBoxLayout(empty)
        placeholder.addStretch()
        prompt = QLabel("Select an account to view its details.")
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.addWidget(prompt)
        placeholder.addStretch()
        self.panes.addWidget(empty)
        self.detail = AccountDetailCard(self.window.copy_password, self.edit_entry, self.delete_entry)
        self.panes.addWidget(self.detail)
        self.editor = AccountEditor(
            self.window.copy_password,
            lambda message, task, done: self.window.run(self, message, task, done),
            self.vault,
        )
        self.editor.changed.connect(self.update_indicator)
        self.editor.vault_changed.connect(self.mark_dirty)
        self.editor.message.connect(self.banner.notify)
        self.editor.back_requested.connect(self.back_to_details)
        self.editor.entry_ready.connect(self.save_entry)
        self.panes.addWidget(self.editor)
        splitter.addWidget(self.panes)
        size_explorer_splitter(splitter, ACCOUNT_SPLITTER_SIZES)
        return splitter

    def update_indicator(self):
        if self.dirty or self.editor.remembered_key() != self.vault.get("saved_key2", ""):
            self.indicator.setText("Unsaved")
        elif self.editor.draft():
            self.indicator.setText("Entry draft")
        else:
            self.indicator.setText("Saved")

    def mark_dirty(self):
        self.dirty = True
        self.banner.clear()
        self.update_indicator()

    def new_entry(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.explorer.new_entry()

    def focus_search(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.explorer.search.setFocus()

    def load_form(self, account):
        self.selected = account
        self.editing_account = None
        self.draft_parent_id = None
        self.editor.load(account)
        if account is None:
            self.detail.clear()
            self.panes.setCurrentIndex(0)
        else:
            self.refresh_detail()
            self.panes.setCurrentWidget(self.detail)
            self.detail.start_reveal()
        self.update_indicator()

    def select(self, account):
        if account is not None and (account is self.selected or account is self.editing_account):
            self.selected = account
            return True
        if self.editor.draft() and not confirm(self, "Discard entry draft?", "Discard edits to the current entry?"):
            return False
        self.load_form(account)
        self.banner.clear()
        return True

    def clear_filtered_selection(self):
        if self.panes.currentWidget() is self.editor:
            self.selected = None
            self.detail.clear()
        else:
            self.load_form(None)

    def refresh_detail(self):
        if self.selected is None:
            return
        item = self.explorer.tree.items.get(self.selected["id"])
        if item is None:
            return
        path = [self.explorer.tree.node_for(parent)["name"] for parent in item_ancestors(item)]
        recipe = describe_recipe(self.selected["mode"], self.selected["config"], self.editor.generator.options)
        self.detail.show_account(self.selected, reversed(path), recipe)

    def edit_entry(self, *, parent_id=None):
        self.detail.password.reset()
        self.editing_account = self.selected
        if self.editing_account is None:
            self.draft_parent_id = parent_id if parent_id is not None else self.explorer.parent_folder()["id"]
        self.editor.show_entry(self.editing_account is not None)
        self.panes.setCurrentWidget(self.editor)
        self.editor.reveal_details()

    def rename_entry(self):
        if self.panes.currentWidget() is not self.editor:
            self.edit_entry()
        if self.editor.label.isVisibleTo(self.editor):
            self.editor.label.setFocus()
            self.editor.label.selectAll()

    def back_to_details(self):
        if not self.editor.draft() or confirm(self, "Discard entry edits?", "Discard edits to this account?"):
            account = self.selected if self.explorer.current() is self.selected else None
            self.load_form(account)

    def save_entry(self, values):
        account = self.editing_account
        if account is None:
            parent = self.explorer.tree.nodes.get(self.draft_parent_id)
            if parent is None:
                self.banner.notify("The draft folder is no longer available.", "warning")
                return
            account = {"id": engine.new_id(), "type": "account"}
            parent["children"].append(account)
        account.update(values)
        self.mark_dirty()
        with QSignalBlocker(self.explorer.search):
            self.explorer.search.clear()
        self.explorer.rebuild(account["id"])
        self.load_form(account)
        self.banner.notify("Entry updated. Use Save Vault to write it to disk.", "success")

    def delete_entry(self):
        if self.selected is not None:
            self.explorer.delete()

    def change_master_key(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Change Key 1")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        current = SecretField(copy=self.window.copy_password)
        new = SecretField(copy=self.window.copy_password)
        repeat = SecretField(copy=self.window.copy_password)
        form.addRow("Current master key", current)
        form.addRow("New master key", new)
        form.addRow("Confirm new master key", repeat)
        layout.addLayout(form)
        feedback = NotificationBanner()
        layout.addWidget(feedback)

        def submit():
            if not matches_key(current.entry.text(), self.window.appkey):
                feedback.notify("Current master key is incorrect.", "warning")
            elif not new.entry.text():
                feedback.notify("Enter a new master key.", "warning")
            elif new.entry.text() != repeat.entry.text():
                feedback.notify("The master keys do not match.", "warning")
            elif matches_key(new.entry.text(), self.window.appkey):
                feedback.notify("The new Key 1 must differ from the current Key 1.", "warning")
            else:
                dialog.accept()

        actions = QHBoxLayout()
        add_button(actions, "Cancel", dialog.reject)
        add_button(actions, "Change Key 1", submit).setDefault(True)
        layout.addLayout(actions)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            key = bytearray(new.entry.text(), "utf-8")
        else:
            key = None
        current.reset()
        new.reset()
        repeat.reset()
        dialog.deleteLater()
        if key is not None:
            self.write_vault(key)

    def save(self):
        self.write_vault()

    def write_vault(self, new_key=None):
        if self.window.thread is not None:
            if new_key is not None:
                new_key[:] = bytes(len(new_key))
            return
        if new_key is not None and hmac.compare_digest(new_key, self.window.appkey):
            new_key[:] = bytes(len(new_key))
            self.banner.notify("The new Key 1 must differ from the current Key 1.", "warning")
            return
        path = self.path
        try:
            check_vault_path(path)
        except engine.VaultError as exc:
            if new_key is not None:
                new_key[:] = bytes(len(new_key))
            self.banner.notify(str(exc), "error")
            return

        snapshot = deepcopy(self.vault)
        snapshot["saved_key2"] = self.editor.remembered_key()
        revision = self.revision
        worker_key = bytearray(self.window.appkey if new_key is None else new_key)
        commit = VaultCommit(rotating=new_key is not None)

        def write():
            try:
                return engine.save_vault(path, worker_key, snapshot, expected_revision=revision,
                                         check_active=commit.check_active, before_commit=commit.begin)
            finally:
                worker_key[:] = bytes(len(worker_key))
                clear_containers(snapshot)

        rotating = new_key is not None

        def saved(committed_revision):
            self.revision = committed_revision
            self.vault["saved_key2"] = self.editor.remembered_key()
            self.dirty = False
            self.update_indicator()
            message = "Master key changed and vault saved." if rotating else "Vault saved."
            if self.editor.draft():
                message += " Your entry draft is still open."
            self.banner.notify(message, "success")

        self.window.run(self, "Saving encrypted vault…", write, saved, new_key=new_key, commit=commit)

    def can_leave(self):
        pending = self.dirty or self.editor.draft() or self.editor.remembered_key() != self.vault.get("saved_key2", "")
        return not pending or confirm(
            self, "Discard unsaved changes?", "Discard unsaved vault changes and entry edits?",
        )

    def dispose(self):
        self.detail.clear()
        self.editor.dispose()
        self.explorer.dispose()
        self.notes.dispose()
        self.banner.clear()
        self.indicator.clear()
        clear_containers(self.vault)
        self.selected = None
        self.editing_account = None
        self.draft_parent_id = None
        self.path = ""
