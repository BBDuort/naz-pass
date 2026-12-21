import hmac

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QMenu, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from . import engine
from .account_detail import AccountDetailCard
from .account_editor import AccountEditor
from .accounts_tree import AccountsTree
from .banner import NotificationBanner
from .buttons import (
    EDITOR_PASSWORD_SOURCE, account_field_source, account_note_source,
    account_password_source, account_username_source,
)
from .controls import SaveStatus
from .motion import Shake, stop_motion
from .notepad import Notepad
from .recipe_presentation import describe_recipe
from .settings import SettingsView
from .theme import TOKENS
from .transitions import FadeStack, FadeTabs
from .tree_move import item_ancestors
from .vault_saves import VaultSaves, clear_containers
from .widgets import SecretField, add_button, confirm, encode_utf8_bytes, size_explorer_splitter


COPY_PASSWORD_TITLE = "Copy password?"
COPY_PASSWORD_PROMPT = "Copy the stored password for this account to the clipboard?"


def matches_key(text, master):
    candidate = encode_utf8_bytes(text)
    if candidate is None:
        return False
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
        self.saves = VaultSaves(self)
        self.banner = NotificationBanner(window.clear_clipboard)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["workspace_margins"])
        layout.setSpacing(TOKENS["workspace_spacing"])
        self.tabs = FadeTabs()
        self.accounts = self.build_accounts()
        self.tabs.addTab(self.accounts, "Accounts")
        self.notes = Notepad(vault["notes"], window.copy_password)
        self.accounts.splitterMoved.connect(lambda: self.sync_splitter(self.accounts))
        self.notes.splitterMoved.connect(lambda: self.sync_splitter(self.notes))
        self.tabs.currentChanged.connect(self.align_explorers)
        self.notes.changed.connect(self.mark_dirty)
        self.notes.edited.connect(self.note_edited)
        self.notes.switching.connect(self.saves.flush_notes)
        self.tabs.addTab(self.notes, "Notepad")
        self.settings = SettingsView(vault, window.copy_password, self.change_master_key, clipboard=window)
        self.settings.profiles.changed.connect(self.profiles_changed)
        self.settings.changed.connect(self.setting_changed)
        self.tabs.addTab(self.settings, "Settings")
        self.tabs.currentChanged.connect(self.saves.flush_notes)
        self.tabs.setCornerWidget(self.build_toolbar())
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.banner)
        self.notes.warning.connect(lambda message: self.banner.notify(message, "warning"))
        for key, action in (("Ctrl+S", self.save), ("Ctrl+L", self.window.lock),
                            ("Ctrl+F", self.focus_search), ("Ctrl+N", self.new_entry)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
        self.load_form(None)

    def sync_splitter(self, source):
        target = self.accounts if source is self.notes else self.notes
        target.setSizes(source.sizes())

    def align_explorers(self):
        page = self.tabs.currentWidget()
        if page in (self.accounts, self.notes):
            self.sync_splitter(self.notes if page is self.accounts else self.accounts)

    def build_toolbar(self):
        toolbar = QWidget()
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(*TOKENS["no_margins"])
        bar.setSpacing(TOKENS["toolbar_spacing"])
        self.indicator = SaveStatus()
        bar.addWidget(self.indicator, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.save_button = add_button(bar, "Save Vault", self.save)
        self.save_button.setProperty("primary", True)
        self.overflow = QToolButton()
        self.overflow.setObjectName("overflow")
        self.overflow.setText("⋯")
        self.overflow.setAccessibleName("Vault actions")
        self.overflow.setToolTip("Vault actions")
        self.overflow.setFixedSize(TOKENS["overflow_size"], TOKENS["overflow_size"])
        self.overflow.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.overflow)
        menu.addAction("Save Vault", self.save)
        self.rotate_action = menu.addAction("Change Master Key", self.change_master_key)
        self.overflow.setMenu(menu)
        bar.addWidget(self.overflow)
        add_button(bar, "Lock", self.window.lock)
        return toolbar

    def setting_changed(self, key):
        self.window.apply_settings(self.vault["settings"], key)
        if self.window.workspace is not self:
            return
        if key == "auto_save" and self.saves.automatic:
            self.saves.error = None
        self.mark_dirty()

    def build_accounts(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.explorer = AccountsTree(self, self.vault["accounts"])
        splitter.addWidget(self.explorer)

        self.panes = FadeStack()
        empty = QFrame()
        placeholder = QVBoxLayout(empty)
        placeholder.addStretch()
        prompt = QLabel("Select an account to view its details.")
        prompt.setProperty("muted", True)
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.addWidget(prompt)
        placeholder.addStretch()
        self.panes.addWidget(empty)
        self.detail = AccountDetailCard(
            self.window.copy_password, self.edit_entry, self.delete_entry,
            copy_password=self.copy_account_password, clipboard=self.window,
        )
        self.panes.addWidget(self.detail)
        self.editor = AccountEditor(
            self.window.copy_password,
            lambda message, task, done: self.window.run(self, message, task, done),
            self.vault,
            clipboard=self.window,
        )
        self.editor.changed.connect(self.update_indicator)
        self.editor.vault_changed.connect(self.mark_dirty)
        self.editor.message.connect(self.banner.notify)
        self.editor.back_requested.connect(self.back_to_details)
        self.editor.entry_ready.connect(self.save_entry)
        self.panes.addWidget(self.editor)
        splitter.addWidget(self.panes)
        size_explorer_splitter(splitter)
        return splitter

    @property
    def dirty(self):
        return self.saves.dirty

    def update_indicator(self):
        saving = self.saves.writing is not None
        self.save_button.setVisible(not self.saves.automatic)
        self.rotate_action.setEnabled(not saving)
        self.settings.change_key.setEnabled(not saving)
        if saving or self.saves.pending:
            status, state = "Saving…", "saving"
        elif self.dirty or self.saves.error:
            status, state = "Unsaved", "pending"
        elif self.editor.draft():
            status, state = "Entry draft", "pending"
        else:
            status, state = "Saved", "saved"
        self.indicator.display(status, state)

    def profiles_changed(self, profile_id, key_changed):
        self.editor.refresh_profiles(profile_id, key_changed)
        if self.selected is not None:
            self.detail.show_source(self.selected, self.vault["key2_profiles"])
        self.mark_dirty()

    def accounts_changed(self):
        self.settings.profiles.refresh()
        self.mark_dirty()

    def note_edited(self):
        self.saves.changed(typing=True)

    def mark_dirty(self):
        self.saves.changed()

    def new_entry(self):
        self.tabs.setCurrentWidget(self.accounts)
        self.explorer.new_entry()

    def focus_search(self):
        if self.tabs.currentWidget() is self.notes:
            search = self.notes.search
        else:
            self.tabs.setCurrentWidget(self.accounts)
            search = self.explorer.search
        search.setFocus()
        search.selectAll()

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
            self.panes.show_page(self.detail)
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
        self.detail.show_account(self.selected, reversed(path), recipe, self.vault["key2_profiles"])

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

    def confirm_password_copy_enabled(self):
        return self.vault["settings"].get(
            "confirm_password_copy", engine.vault_fields.DEFAULT_CONFIRM_PASSWORD_COPY,
        )

    def copy_account_password(self, account):
        if account is None or account["type"] != "account" or not account["password"]:
            return False
        if self.confirm_password_copy_enabled():
            target = account["label"] or "(untitled)"
            if not confirm(self, COPY_PASSWORD_TITLE, COPY_PASSWORD_PROMPT, reveal_target=target):
                return False
            if self.window.workspace is not self:
                return False
        return self.window.copy_password(account["password"], source=account_password_source(account["id"]))

    def copy_account_username(self, account):
        if account is None or account["type"] != "account" or not account["identifier"]:
            return False
        return self.window.copy_password(account["identifier"], source=account_username_source(account["id"]))

    def save_entry(self, values):
        account = self.editing_account
        previous_password = account["password"] if account is not None else None
        previous_identifier = account["identifier"] if account is not None else None
        previous_note = account["note"] if account is not None else None
        previous_fields = account["custom_fields"] if account is not None else None
        if account is None:
            parent = self.explorer.tree.nodes.get(self.draft_parent_id)
            if parent is None:
                self.banner.notify("The draft folder is no longer available.", "warning")
                return
            account = {"id": engine.new_id(), "type": "account"}
            parent["children"].append(account)
        if values["mode"] == engine.MANUAL:
            account.pop(engine.DERIVATION_FIELD, None)
        else:
            account.pop("key2_profile_id", None)
            account.pop("custom_key2", None)
        account.update(values)
        self.window.clear_clipboard_source(EDITOR_PASSWORD_SOURCE)
        if previous_password is not None and previous_password != account["password"]:
            self.window.clear_clipboard_source(account_password_source(account["id"]))
        if previous_identifier is not None and previous_identifier != account["identifier"]:
            self.window.clear_clipboard_source(account_username_source(account["id"]))
        if previous_note is not None and previous_note != account["note"]:
            self.window.clear_clipboard_source(account_note_source(account["id"]))
        if previous_fields is not None:
            current_fields = account["custom_fields"]
            for index, field in enumerate(previous_fields):
                if index >= len(current_fields) or current_fields[index]["value"] != field["value"]:
                    self.window.clear_clipboard_source(account_field_source(account["id"], index))
        self.accounts_changed()
        with QSignalBlocker(self.explorer.search):
            self.explorer.search.clear()
        self.explorer.rebuild(account["id"])
        self.load_form(account)
        if not self.saves.automatic:
            self.banner.notify("Entry updated. Use Save Vault to write it to disk.", "success")

    def delete_entry(self):
        if self.selected is not None:
            self.explorer.delete()

    def change_master_key(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Change Master Key")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        current = SecretField(copy=self.window.copy_password)
        new = SecretField(copy=self.window.copy_password)
        repeat = SecretField(copy=self.window.copy_password)
        form.addRow("Current master key", current)
        form.addRow("New master key", new)
        form.addRow("Confirm new master key", repeat)
        layout.addLayout(form)
        shake = Shake(current)
        feedback = NotificationBanner()
        layout.addWidget(feedback)

        key = None

        def submit():
            nonlocal key
            if not matches_key(current.entry.text(), self.window.appkey):
                feedback.notify("Current master key is incorrect.", "warning")
            elif not new.entry.text():
                feedback.notify("Enter a new master key.", "warning")
            elif new.entry.text() != repeat.entry.text():
                feedback.notify("The master keys do not match.", "warning")
            elif matches_key(new.entry.text(), self.window.appkey):
                feedback.notify("The new Key 1 must differ from the current Key 1.", "warning")
            else:
                candidate = encode_utf8_bytes(new.entry.text())
                if candidate is None:
                    feedback.notify("New master key contains invalid UTF-8 characters.", "warning")
                else:
                    key = candidate
                    dialog.accept()
                    return
            shake.trigger()

        actions = QHBoxLayout()
        add_button(actions, "Cancel", dialog.reject)
        add_button(actions, "Change Key 1", submit).setDefault(True)
        layout.addLayout(actions)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if accepted and key is None:
            key = encode_utf8_bytes(new.entry.text())
        if not accepted and key is not None:
            key[:] = bytes(len(key))
            key = None
        current.reset()
        new.reset()
        repeat.reset()
        dialog.deleteLater()
        if accepted and key is not None:
            self.write_vault(key)

    def save(self):
        self.write_vault()

    def write_vault(self, new_key=None):
        self.settings.studio.flush()
        self.saves.request(new_key)

    def can_leave(self):
        pending = self.dirty or self.editor.draft()
        return not pending or confirm(
            self, "Discard unsaved changes?", "Discard unsaved vault changes and entry edits?",
        )

    def dispose(self):
        self.saves.debounce.stop()
        stop_motion(self)
        self.settings.studio.dispose()
        self.settings.profiles.tree.clear()
        self.detail.clear()
        self.editor.dispose()
        self.explorer.dispose()
        self.notes.dispose()
        self.banner.reset()
        self.indicator.clear()
        clear_containers(self.vault)
        self.selected = None
        self.editing_account = None
        self.draft_parent_id = None
        self.path = ""
