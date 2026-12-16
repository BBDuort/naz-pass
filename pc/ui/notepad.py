from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout, QInputDialog, QMenu, QSplitter, QVBoxLayout, QWidget,
)

from . import engine
from .reveal_dialogs import rename_text
from .theme import TOKENS
from .tree_move import FOLDER_DEPTH_WARNING, MoveTree, item_depth, item_ancestors
from .widgets import PrivateNoteEdit, add_button, confirm, size_explorer_splitter


NOTEPAD_SPLITTER_SIZES = (300, 520)


class Notepad(QSplitter):
    changed = pyqtSignal()
    edited = pyqtSignal()
    switching = pyqtSignal()
    warning = pyqtSignal(str)

    def __init__(self, root, copy):
        super().__init__(Qt.Orientation.Horizontal)
        self.setChildrenCollapsible(False)

        explorer = QWidget()
        layout = QVBoxLayout(explorer)
        layout.setContentsMargins(*TOKENS["no_margins"])
        toolbar = QHBoxLayout()
        add_button(toolbar, "+ Folder", lambda: self.create_item("folder"))
        add_button(toolbar, "+ Note", lambda: self.create_item("note"))
        self.rename_button = add_button(toolbar, "Rename", self.rename_item)
        self.delete_button = add_button(toolbar, "Delete", self.delete_item)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        self.tree = MoveTree()
        self.tree.warning.connect(self.warning)
        self.tree.moved.connect(self.after_move)
        self.tree.setAccessibleName("Encrypted Notepad Explorer")
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        layout.addWidget(self.tree, 1)
        self.addWidget(explorer)

        self.editor = PrivateNoteEdit(copy)
        self.editor.setAccessibleName("Note content")
        self.editor.setPlaceholderText("Select or create a note")
        self.editor.setUndoRedoEnabled(False)
        self.addWidget(self.editor)
        size_explorer_splitter(self, NOTEPAD_SPLITTER_SIZES)

        self.tree.currentItemChanged.connect(self.select_item)
        self.editor.textChanged.connect(self.sync_content)
        root_item = self.add_item(self.tree, root)
        root_item.setExpanded(True)
        self.tree.setCurrentItem(root_item)

    def add_item(self, parent, node):
        item = self.tree.add_item(parent, node, node["name"])
        for child in node.get("children", ()):
            self.add_item(item, child)
        return item

    def after_move(self, node_id):
        root = self.tree.nodes["root"]
        expanded = self.tree.expanded_ids()
        with QSignalBlocker(self.tree):
            self.tree.clear()
            self.add_item(self.tree, root)
            for key in expanded:
                self.tree.items[key].setExpanded(True)
            item = self.tree.items[node_id]
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        self.select_item(item, None)
        self.changed.emit()

    def select_item(self, item, _previous):
        self.switching.emit()
        can_modify = item is not None and item.parent() is not None
        self.rename_button.setEnabled(can_modify)
        self.delete_button.setEnabled(can_modify)
        node = self.tree.node_for(item) if item is not None else None
        is_note = node is not None and node["type"] == "note"
        with QSignalBlocker(self.editor):
            self.editor.setReadOnly(not is_note)
            self.editor.setPlainText(node["content"] if is_note else "")
        if is_note:
            self.editor.start_reveal()

    def sync_content(self):
        item = self.tree.currentItem()
        if item is not None and not self.editor.isReadOnly():
            node = self.tree.node_for(item)
            content = self.editor.vault_text()
            if content != node["content"]:
                node["content"] = content
                self.edited.emit()

    def prompt_name(self, title, name=""):
        if name:
            name, accepted = rename_text(QInputDialog.getText, self, title, "Name", text=name)
        else:
            name, accepted = QInputDialog.getText(self, title, "Name", text=name)
        if accepted:
            name = name.strip()
            if name:
                return name
            self.warning.emit("Enter a name.")
        return None

    def create_item(self, kind):
        parent = self.tree.currentItem() or self.tree.topLevelItem(0)
        if self.tree.node_for(parent)["type"] == "note":
            parent = parent.parent()
        if kind == "folder" and item_depth(parent) >= engine.MAX_TREE_DEPTH:
            self.warning.emit(FOLDER_DEPTH_WARNING)
            return
        name = self.prompt_name(f"New {kind}")
        if name is None:
            return
        node = {"id": engine.new_id(), "name": name, "type": kind}
        if kind == "folder":
            node["children"] = []
        else:
            node["content"] = ""
        self.tree.node_for(parent)["children"].append(node)
        item = self.add_item(parent, node)
        self.tree.refresh_folder(parent)
        parent.setExpanded(True)
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)
        if kind == "note":
            self.editor.setFocus()
        self.changed.emit()

    def rename_item(self):
        item = self.tree.currentItem()
        if item is None or item.parent() is None:
            return
        node = self.tree.node_for(item)
        name = self.prompt_name(f"Rename {node['type']}", node["name"])
        if name is not None and name != node["name"]:
            node["name"] = name
            if node["type"] == "folder":
                self.tree.refresh_folder(item)
            else:
                item.setText(0, name)
            self.changed.emit()

    def delete_item(self):
        item = self.tree.currentItem()
        if item is None or item.parent() is None:
            return
        node = self.tree.node_for(item)
        kind = node["type"]
        names = [self.tree.node_for(ancestor)["name"] for ancestor in item_ancestors(item)]
        path = " / ".join([*reversed(names), node["name"]])
        message = "Delete this folder and everything in it?" if kind == "folder" else "Delete this note?"
        if not confirm(self, f"Delete {kind}?", message, reveal_target=path):
            return

        parent = item.parent()
        self.tree.setCurrentItem(parent)
        parent.removeChild(item)
        self.tree.node_for(parent)["children"].remove(node)
        self.tree.unindex_branch(node)
        self.tree.refresh_folder(parent)
        self.changed.emit()

    def show_menu(self, point):
        item = self.tree.itemAt(point) or self.tree.topLevelItem(0)
        self.tree.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction("+ Folder", lambda: self.create_item("folder"))
        menu.addAction("+ Note", lambda: self.create_item("note"))
        menu.addSeparator()
        can_modify = item.parent() is not None
        menu.addAction("Rename", self.rename_item).setEnabled(can_modify)
        menu.addAction("Delete", self.delete_item).setEnabled(can_modify)
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def dispose(self):
        with QSignalBlocker(self.editor), QSignalBlocker(self.tree):
            self.editor.clear()
            self.tree.clear()
