"""Encrypted note tree and editor."""

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout, QInputDialog, QMenu, QPlainTextEdit, QSplitter,
    QStyle, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import engine
from .tree_move import MoveTree, configure_item
from .widgets import add_button, confirm


class Notepad(QSplitter):
    changed = pyqtSignal()
    warning = pyqtSignal(str)

    def __init__(self, root):
        super().__init__(Qt.Orientation.Horizontal)
        self.setChildrenCollapsible(False)
        self.nodes = {}
        self.items = {}

        explorer = QWidget()
        layout = QVBoxLayout(explorer)
        layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        add_button(toolbar, "+ Folder", lambda: self.create_item("folder"))
        add_button(toolbar, "+ Note", lambda: self.create_item("note"))
        self.rename_button = add_button(toolbar, "Rename", self.rename_item)
        self.delete_button = add_button(toolbar, "Delete", self.delete_item)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        self.tree = MoveTree(self.nodes)
        self.tree.warning.connect(self.warning)
        self.tree.moved.connect(self.after_move)
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName("Encrypted Notepad Explorer")
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        layout.addWidget(self.tree, 1)
        self.addWidget(explorer)

        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName("Note content")
        self.editor.setPlaceholderText("Select or create a note")
        self.editor.setUndoRedoEnabled(False)
        self.addWidget(self.editor)
        self.setStretchFactor(0, 1)
        self.setStretchFactor(1, 2)
        self.setSizes([300, 520])

        self.tree.currentItemChanged.connect(self.select_item)
        self.editor.textChanged.connect(self.sync_content)
        self.root_item = self.add_item(self.tree, root)
        self.root_item.setExpanded(True)
        self.tree.setCurrentItem(self.root_item)

    def add_item(self, parent, node):
        node_id = node["id"]
        item = QTreeWidgetItem(parent, [node["name"]])
        configure_item(item, node)
        self.items[node_id] = item
        item.setData(0, Qt.ItemDataRole.UserRole, node_id)
        self.nodes[node_id] = node
        if node["type"] == "folder":
            icon = QStyle.StandardPixmap.SP_DirIcon
            for child in node["children"]:
                self.add_item(item, child)
        else:
            icon = QStyle.StandardPixmap.SP_FileIcon
        item.setIcon(0, self.style().standardIcon(icon))
        return item

    def after_move(self, node_id):
        root = self.nodes["root"]
        expanded = [key for key, item in self.items.items() if item.isExpanded()]
        with QSignalBlocker(self.tree):
            self.tree.clear()
            self.root_item = self.add_item(self.tree, root)
            for key in expanded:
                self.items[key].setExpanded(True)
            item = self.items[node_id]
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        self.select_item(item, None)
        self.changed.emit()

    def node_for(self, item):
        return self.nodes[item.data(0, Qt.ItemDataRole.UserRole)]

    def select_item(self, item, _previous):
        can_modify = item is not None and item.parent() is not None
        self.rename_button.setEnabled(can_modify)
        self.delete_button.setEnabled(can_modify)
        node = self.node_for(item) if item is not None else None
        is_note = node is not None and node["type"] == "note"
        with QSignalBlocker(self.editor):
            self.editor.setReadOnly(not is_note)
            self.editor.setPlainText(node["content"] if is_note else "")

    def sync_content(self):
        item = self.tree.currentItem()
        if item is not None and not self.editor.isReadOnly():
            node = self.node_for(item)
            content = self.editor.document().toRawText().replace("\u2029", "\n")
            if content != node["content"]:
                node["content"] = content
                self.changed.emit()

    def prompt_name(self, title, name=""):
        name, accepted = QInputDialog.getText(self, title, "Name", text=name)
        if accepted:
            name = name.strip()
            if name:
                return name
            self.warning.emit("Enter a name.")
        return None

    def create_item(self, kind):
        parent = self.tree.currentItem() or self.root_item
        if self.node_for(parent)["type"] == "note":
            parent = parent.parent()
        if kind == "folder":
            depth = 0
            ancestor = parent
            while ancestor.parent() is not None:
                depth += 1
                ancestor = ancestor.parent()
            if depth >= engine.MAX_TREE_DEPTH:
                self.warning.emit(f"Folder nesting limit reached ({engine.MAX_TREE_DEPTH} levels).")
                return
        name = self.prompt_name(f"New {kind}")
        if name is None:
            return
        node = {"id": engine.new_id(), "name": name, "type": kind}
        if kind == "folder":
            node["children"] = []
        else:
            node["content"] = ""
        self.node_for(parent)["children"].append(node)
        item = self.add_item(parent, node)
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
        node = self.node_for(item)
        name = self.prompt_name(f"Rename {node['type']}", node["name"])
        if name is not None and name != node["name"]:
            node["name"] = name
            item.setText(0, name)
            self.changed.emit()

    def delete_item(self):
        item = self.tree.currentItem()
        if item is None or item.parent() is None:
            return
        node = self.node_for(item)
        kind = node["type"]
        message = f"Delete {node['name']}?"
        if kind == "folder":
            message = f"Delete {node['name']} and everything in it?"
        if not confirm(self, f"Delete {kind}?", message):
            return

        parent = item.parent()
        self.tree.setCurrentItem(parent)
        parent.removeChild(item)
        self.node_for(parent)["children"].remove(node)
        pending = [node]
        while pending:
            removed = pending.pop()
            del self.nodes[removed["id"]]
            del self.items[removed["id"]]
            pending.extend(removed.get("children", ()))
        self.changed.emit()

    def show_menu(self, point):
        item = self.tree.itemAt(point) or self.root_item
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
        self.nodes.clear()
        self.items.clear()
        self.root_item = None
