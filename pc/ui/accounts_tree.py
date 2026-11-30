"""Account explorer and destination folder picker."""

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QMenu, QPushButton, QStyle, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from . import engine
from .tree_move import MoveTree, ROLE, configure_item, folder_height
from .widgets import add_button, confirm, make_line_edit


class FolderPicker(QDialog):
    def __init__(self, root, moving, current_parent, parent):
        super().__init__(parent)
        self.setWindowTitle("Move To...")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose a destination folder"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        layout.addWidget(self.tree)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        height = folder_height(moving) if moving["type"] == "folder" else -1

        def add(parent_item, folder, depth):
            if folder is moving or depth + 1 + height > engine.MAX_TREE_DEPTH:
                return
            item = QTreeWidgetItem(parent_item, [folder["name"]])
            item.setData(0, ROLE, folder["id"])
            if folder is current_parent:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            for child in folder["children"]:
                if child["type"] == "folder":
                    add(item, child, depth + 1)
        add(self.tree, root, 0)
        self.tree.expandAll()
        self.tree.itemSelectionChanged.connect(lambda: ok.setEnabled(bool(self.tree.selectedItems())))


class AccountsTree(QGroupBox):
    def __init__(self, workspace, root):
        super().__init__("Saved Accounts")
        self.workspace = workspace
        self.root = root
        self.items = {}
        self.nodes = {}
        layout = QVBoxLayout(self)
        self.search = make_line_edit(placeholder="Search by label, identifier, or field")
        self.search.setAccessibleName(self.search.placeholderText())
        layout.addWidget(self.search)
        create = QHBoxLayout()
        add_button(create, "+ Folder", self.create_folder)
        add_button(create, "+ Account", self.new_entry)
        layout.addLayout(create)
        actions = QHBoxLayout()
        self.move_button = add_button(actions, "Move To...", self.move)
        self.rename_button = add_button(actions, "Rename", self.rename)
        self.delete_button = add_button(actions, "Delete", self.delete)
        layout.addLayout(actions)
        self.tree = MoveTree(self.nodes)
        self.tree.moved.connect(self.after_move)
        self.tree.warning.connect(lambda message: self.workspace.banner.notify(message, "warning"))
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setAccessibleName("Account folders and entries")
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.tree, 1)
        self.rebuild("root")
        self.tree.currentItemChanged.connect(self.choose)
        self.search.textChanged.connect(self.filter)

    def rebuild(self, select_id):
        expanded = {key for key, item in self.items.items() if item.isExpanded()}
        self.items.clear()
        self.nodes.clear()
        with QSignalBlocker(self.tree):
            self.tree.clear()

            def add(parent, node):
                folder = node["type"] == "folder"
                name = node["name"] if folder else node["label"] or "(untitled)"
                item = QTreeWidgetItem(parent, [name])
                key = node["id"]
                self.items[key] = item
                self.nodes[key] = node
                item.setData(0, ROLE, key)
                configure_item(item, node)
                icon = QStyle.StandardPixmap.SP_DirIcon if folder else QStyle.StandardPixmap.SP_FileIcon
                item.setIcon(0, self.style().standardIcon(icon))
                if folder:
                    for child in node["children"]:
                        add(item, child)
                    item.setExpanded(key == "root" or key in expanded)
                else:
                    if node["identifier"]:
                        item.setText(0, f"{name} · {node['identifier']}")
                    item.setToolTip(0, f"{item.text(0)} · v{node['version']}")
                    copy = QPushButton("Copy")
                    copy.setAccessibleName(f"Copy password for {item.text(0)}")
                    copy.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    copy.clicked.connect(lambda _, entry=node: self.workspace.window.copy_password(entry["password"]))
                    self.tree.setItemWidget(item, 1, copy)

            add(self.tree, self.root)
            current = self.items[select_id]
            self.tree.setCurrentItem(current)
            self.tree.scrollToItem(current)
            self.filter()
        self.buttons()

    def filter(self):
        query = self.search.text().casefold()

        def visit(node):
            item = self.items[node["id"]]
            if node["type"] == "folder":
                children = [visit(child) for child in node["children"]]
                visible = not query or any(children) or node is self.root
                if query and any(children):
                    item.setExpanded(True)
            else:
                fields = [node["label"], node["identifier"]]
                for field in node["custom_fields"]:
                    fields.extend((field["key"], field["value"]))
                visible = any(query in field.casefold() for field in fields)
            item.setHidden(not visible)
            return visible
        visit(self.root)
        self.buttons()

    def current(self):
        return self.nodes[self.tree.currentItem().data(0, ROLE)]

    def parent_folder(self):
        item = self.tree.currentItem()
        if self.current()["type"] == "folder":
            return self.current()
        return self.nodes[item.parent().data(0, ROLE)]

    def buttons(self):
        item = self.tree.currentItem()
        movable = item is not None and item.parent() is not None and not item.isHidden()
        for button in (self.move_button, self.rename_button, self.delete_button):
            button.setEnabled(movable)

    def choose(self, item, previous):
        if item is None:
            return
        node = self.current()
        if not self.workspace.select(node if node["type"] == "account" else None):
            if self.root is None:  # Inactivity closed the discard dialog and disposed this tree.
                return
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(previous)
        self.buttons()

    def new_entry(self):
        if self.workspace.select(None):
            folder = self.parent_folder()
            self.search.clear()
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(self.items[folder["id"]])
            self.buttons()
            self.workspace.edit_entry()
            self.workspace.label.setFocus()

    def create_folder(self):
        parent = self.parent_folder()
        item = self.items[parent["id"]]
        depth = 0
        while item.parent() is not None:
            depth += 1
            item = item.parent()
        if depth >= engine.MAX_TREE_DEPTH:
            self.workspace.banner.notify(f"Folder nesting limit reached ({engine.MAX_TREE_DEPTH} levels).", "warning")
            return
        name, ok = QInputDialog.getText(self, "New folder", "Folder name")
        if not ok or not name.strip() or not self.workspace.select(None):
            return
        node = {"id": engine.new_id(), "type": "folder", "name": name.strip(), "children": []}
        parent["children"].append(node)
        with QSignalBlocker(self.search):
            self.search.clear()
        self.rebuild(node["id"])
        self.workspace.mark_dirty()

    def copy(self):
        node = self.current()
        if node["type"] == "account":
            self.workspace.window.copy_password(node["password"])

    def rename(self):
        node = self.current()
        if node is self.root:
            return
        if node["type"] == "account":
            self.workspace.edit_entry()
            self.workspace.label.setFocus()
            self.workspace.label.selectAll()
            self.workspace.banner.notify("Edit the service label, then generate and save the entry.")
            return
        name, ok = QInputDialog.getText(self, "Rename folder", "Folder name", text=node["name"])
        if ok and name.strip() and name.strip() != node["name"]:
            node["name"] = name.strip()
            self.items[node["id"]].setText(0, node["name"])
            self.workspace.mark_dirty()

    def move(self):
        node = self.current()
        if node is self.root:
            return
        parent = self.nodes[self.tree.currentItem().parent().data(0, ROLE)]
        dialog = FolderPicker(self.root, node, parent, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            destination = self.items[dialog.tree.selectedItems()[0].data(0, ROLE)]
            self.tree.move_item(self.items[node["id"]], destination)

    def after_move(self, node_id):
        self.rebuild(node_id)
        self.workspace.refresh_detail()
        self.workspace.mark_dirty()

    def delete(self):
        node = self.current()
        if node is self.root:
            return
        name = node.get("name", node.get("label"))
        message = f"Delete {name} and everything in it?" if node["type"] == "folder" else f"Delete {name} and its password?"
        if self.workspace.draft():
            message += "\nThis also discards the current entry draft."
        if confirm(self, "Delete selected item?", message):
            parent = self.nodes[self.tree.currentItem().parent().data(0, ROLE)]
            parent["children"].remove(node)
            self.workspace.load_form(None)
            self.rebuild(parent["id"])
            self.workspace.mark_dirty()

    def menu(self, point):
        item = self.tree.itemAt(point)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        if item is not self.tree.currentItem():
            return
        menu = QMenu(self)
        menu.addAction("+ Folder", self.create_folder)
        menu.addAction("+ Account", self.new_entry)
        if self.current()["type"] == "account":
            menu.addAction("Copy", self.copy)
        for button in (self.move_button, self.rename_button, self.delete_button):
            menu.addAction(button.text(), button.click).setEnabled(button.isEnabled())
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def dispose(self):
        with QSignalBlocker(self.search), QSignalBlocker(self.tree):
            self.search.clear()
            self.tree.clear()
        self.nodes.clear()
        self.items.clear()
        self.root = None
