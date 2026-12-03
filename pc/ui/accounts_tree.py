"""Account explorer and destination folder picker."""

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QMenu, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from . import engine
from .reveal_dialogs import rename_text
from .tree_move import FOLDER_DEPTH_WARNING, MoveTree, ROLE, folder_height, item_ancestors, item_depth
from .widgets import add_button, confirm, make_line_edit


class FolderPicker(QDialog):
    def __init__(self, root, moving, current_parent, parent):
        super().__init__(parent)
        self.setWindowTitle("Move To...")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose a destination folder"))
        self.tree = QTreeWidget()
        self.tree.setAlternatingRowColors(True)
        self.tree.setHeaderHidden(True)
        layout.addWidget(self.tree)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        height = folder_height(moving)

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
        self.tree = MoveTree()
        self.tree.moved.connect(self.after_move)
        self.tree.warning.connect(lambda message: self.workspace.banner.notify(message, "warning"))
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setAccessibleName("Account folders and entries")
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.tree, 1)
        self.empty_state = QLabel()
        self.empty_state.setProperty("muted", True)
        self.empty_state.setWordWrap(True)
        layout.addWidget(self.empty_state)
        self.rebuild("root")
        self.tree.currentItemChanged.connect(self.choose)
        self.search.textChanged.connect(self.filter)

    def rebuild(self, select_id):
        expanded = self.tree.expanded_ids()
        with QSignalBlocker(self.tree):
            self.tree.clear()

            def add(parent, node):
                folder = node["type"] == "folder"
                name = node["name"] if folder else node["label"] or "(untitled)"
                item = self.tree.add_item(parent, node, name)
                key = node["id"]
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
            current = self.tree.items[select_id]
            self.tree.setCurrentItem(current)
            self.tree.scrollToItem(current)
            self.filter()
        self.buttons()

    def filter(self):
        query = self.search.text().strip().casefold()

        def visit(node):
            item = self.tree.items[node["id"]]
            if node["type"] == "folder":
                children = [visit(child) for child in node["children"]]
                visible = not query or any(children)
                if query and any(children):
                    item.setExpanded(True)
            else:
                fields = [node["label"], node["identifier"]]
                for field in node["custom_fields"]:
                    fields.extend((field["key"], field["value"]))
                visible = any(query in field.casefold() for field in fields)
            item.setHidden(not visible and node is not self.root)
            return visible
        has_results = visit(self.root)
        if query and not has_results:
            message = "No matching accounts."
        elif not self.root["children"]:
            message = "Add an account or folder."
        else:
            message = ""
        self.empty_state.setText(message)
        self.empty_state.setVisible(bool(message))
        current = self.tree.currentItem()
        if current is not None and current.isHidden():
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(None)
                self.tree.clearSelection()
            self.workspace.clear_filtered_selection()
        self.buttons()

    def current(self):
        item = self.tree.currentItem()
        return self.tree.node_for(item) if item is not None else None

    def parent_folder(self):
        item = self.tree.currentItem()
        if item is None:
            return self.root
        node = self.tree.node_for(item)
        return node if node["type"] == "folder" else self.tree.node_for(item.parent())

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
        parent_id = self.parent_folder()["id"]
        if self.workspace.select(None):
            self.search.clear()
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(self.tree.items[parent_id])
            self.buttons()
            self.workspace.edit_entry(parent_id=parent_id)
            self.workspace.editor.label.setFocus()

    def create_folder(self):
        parent = self.parent_folder()
        if item_depth(self.tree.items[parent["id"]]) >= engine.MAX_TREE_DEPTH:
            self.workspace.banner.notify(FOLDER_DEPTH_WARNING, "warning")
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
        if node is not None and node["type"] == "account":
            self.workspace.window.copy_password(node["password"])

    def rename(self):
        node = self.current()
        if node is None or node is self.root:
            return
        if node["type"] == "account":
            self.workspace.rename_entry()
            self.workspace.banner.notify("Edit the service label, then generate and save the entry.")
            return
        name, ok = rename_text(QInputDialog.getText, self, "Rename folder", "Folder name", text=node["name"])
        if ok and name.strip() and name.strip() != node["name"]:
            node["name"] = name.strip()
            self.tree.refresh_folder(self.tree.items[node["id"]])
            self.workspace.mark_dirty()

    def move(self):
        node = self.current()
        if node is None or node is self.root:
            return
        parent = self.tree.node_for(self.tree.currentItem().parent())
        dialog = FolderPicker(self.root, node, parent, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            destination = self.tree.items[dialog.tree.selectedItems()[0].data(0, ROLE)]
            self.tree.move_item(self.tree.items[node["id"]], destination)

    def after_move(self, node_id):
        self.rebuild(node_id)
        node = self.tree.nodes.get(node_id)
        target = node if node is not None and node["type"] == "account" else None
        if self.workspace.panes.currentWidget() is not self.workspace.editor:
            self.workspace.load_form(target)
        else:
            self.workspace.selected = target
        self.workspace.mark_dirty()

    def delete(self):
        node = self.current()
        if node is None or node is self.root:
            return
        is_folder = node["type"] == "folder"
        name = node["name"] if is_folder else node["label"] or "(untitled)"
        names = [self.tree.node_for(ancestor)["name"] for ancestor in item_ancestors(self.tree.currentItem())]
        path = " / ".join([*reversed(names), name])
        message = "Delete this folder and everything in it?" if is_folder else "Delete this account and its password?"
        if self.workspace.editor.draft():
            message += "\nThis also discards the current entry draft."
        if confirm(self, "Delete selected item?", message, reveal_target=path):
            parent = self.tree.node_for(self.tree.currentItem().parent())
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
        self.root = None
