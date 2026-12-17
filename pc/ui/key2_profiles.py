from collections import Counter

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import engine
from .key2_source import FINGERPRINT_TITLE, KEY_TITLE, FingerprintBadge, find_profile, safe_fingerprint
from .motion import Shake
from .theme import TOKENS
from .widgets import SecretField, add_button, confirm, make_line_edit, valid_utf8


PROFILES_TITLE = "Key 2 Profiles"
PROFILE_NAME = "Profile name"
ADD_PROFILE = "Add Profile"
EDIT_PROFILE = "Edit Profile"
DELETE_PROFILE = "Delete Profile"
SAVE_PROFILE = "Save Profile"
CANCEL = "Cancel"
PROFILE_HEADERS = (PROFILE_NAME, FINGERPRINT_TITLE, "References")
NAME_COLUMN, FINGERPRINT_COLUMN, REFERENCES_COLUMN = range(len(PROFILE_HEADERS))
PROFILE_ROLE = Qt.ItemDataRole.UserRole
DELETE_PROMPT = "Delete this Key 2 profile?"
DETACH_WARNING = (
    "{references} will be detached from this profile. Stored passwords and custom keys will stay intact."
)


def reference_counts(root):
    counts = Counter()
    pending = [root]
    while pending:
        node = pending.pop()
        if node["type"] == "folder":
            pending.extend(node["children"])
        elif node.get("key2_profile_id"):
            counts[node["key2_profile_id"].lower()] += 1
    return counts


def account_count(count):
    return f"{count} account" if count == 1 else f"{count} accounts"


class ProfileDialog(QDialog):
    def __init__(self, manager, profile):
        super().__init__(manager)
        self.setWindowTitle(EDIT_PROFILE if profile else ADD_PROFILE)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = make_line_edit(profile["name"] if profile else "")
        self.shake = Shake(self.name)
        form.addRow(PROFILE_NAME, self.name)
        self.key = SecretField(copy=manager.copy)
        self.key.entry.setAccessibleName(KEY_TITLE)
        self.fingerprint = FingerprintBadge()
        self.key.entry.textChanged.connect(self.fingerprint.show_key)
        if profile:
            self.key.entry.setText(profile["key"])
        form.addRow(KEY_TITLE, self.key)
        form.addRow(self.fingerprint)
        layout.addLayout(form)
        actions = QHBoxLayout()
        actions.addStretch()
        add_button(actions, CANCEL, self.reject)
        self.save = add_button(actions, SAVE_PROFILE, self.accept)
        self.save.setDefault(True)
        self.save.setProperty("primary", True)
        layout.addLayout(actions)
        self.name.textChanged.connect(self.validate)
        self.key.entry.textChanged.connect(self.validate)
        self.validate()

    def valid(self):
        return (
            bool(self.name.text().strip())
            and valid_utf8(self.name.text())
            and valid_utf8(self.key.entry.text())
        )

    def validate(self):
        self.save.setEnabled(self.valid())

    def accept(self):
        if self.valid():
            super().accept()
        else:
            self.shake.trigger()

    def done(self, result):
        super().done(result)
        self.key.reset()
        self.name.setText("")


class ProfileManager(QWidget):
    changed = pyqtSignal(str, bool)

    def __init__(self, vault, copy):
        super().__init__()
        self.vault = vault
        self.copy = copy
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["settings_spacing"])
        heading = QHBoxLayout()
        title = QLabel(PROFILES_TITLE)
        title.setProperty("section", True)
        heading.addWidget(title)
        heading.addStretch()
        self.add = add_button(heading, ADD_PROFILE, lambda: self.open_dialog(None))
        self.edit = add_button(heading, EDIT_PROFILE, lambda: self.open_dialog(self.selected()))
        self.delete = add_button(heading, DELETE_PROFILE, self.delete_profile)
        self.delete.setProperty("danger", True)
        layout.addLayout(heading)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(PROFILES_TITLE)
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setHeaderLabels(PROFILE_HEADERS)
        self.tree.setMinimumHeight(TOKENS["profiles_min_height"])
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(NAME_COLUMN, QHeaderView.ResizeMode.Stretch)
        for column in (FINGERPRINT_COLUMN, REFERENCES_COLUMN):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.currentItemChanged.connect(self.update_actions)
        self.tree.itemDoubleClicked.connect(lambda: self.edit.click())
        layout.addWidget(self.tree)
        self.refresh()

    def selected(self):
        item = self.tree.currentItem()
        if item is not None:
            return find_profile(self.vault["key2_profiles"], item.data(NAME_COLUMN, PROFILE_ROLE))

    def update_actions(self):
        enabled = self.tree.currentItem() is not None
        self.edit.setEnabled(enabled)
        self.delete.setEnabled(enabled)

    def refresh(self, select_id=None):
        selected = self.selected()
        if select_id is None and selected:
            select_id = selected["id"]
        counts = reference_counts(self.vault["accounts"])
        self.tree.clear()
        for profile in self.vault["key2_profiles"]:
            profile_id = profile["id"]
            references = account_count(counts[profile_id.lower()])
            item = QTreeWidgetItem(self.tree, [profile["name"], safe_fingerprint(profile["key"]), references])
            item.setData(NAME_COLUMN, PROFILE_ROLE, profile_id)
            if profile_id == select_id:
                self.tree.setCurrentItem(item)
        self.update_actions()

    def open_dialog(self, profile):
        dialog = ProfileDialog(self, profile)

        def save():
            name = dialog.name.text().strip()
            key = dialog.key.entry.text()
            if profile is None:
                profile_id = engine.new_id()
                self.vault["key2_profiles"].append(dict(id=profile_id, name=name, key=key))
                key_changed = True
            else:
                profile_id = profile["id"]
                key_changed = profile["key"] != key
                profile.update(name=name, key=key)
            self.refresh(profile_id)
            self.changed.emit(profile_id, key_changed)

        dialog.accepted.connect(save)
        dialog.exec()
        dialog.deleteLater()

    def delete_profile(self):
        profile = self.selected()
        if not profile:
            return
        profile_id = profile["id"]
        count = reference_counts(self.vault["accounts"])[profile_id.lower()]
        prompt = DELETE_PROMPT
        if count:
            prompt += "\n" + DETACH_WARNING.format(references=account_count(count))
        if confirm(self, DELETE_PROFILE, prompt, reveal_target=profile["name"]):
            engine.delete_key2_profile(self.vault, profile_id)
            self.refresh()
            self.changed.emit(profile_id, True)
