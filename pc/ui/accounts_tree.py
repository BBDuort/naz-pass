from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QVBoxLayout,
)

from . import engine
from .buttons import CopyButton, account_password_source
from .reveal_dialogs import rename_text
from .theme import TOKENS
from .tree_actions import ADD_FOLDER, COPY_PASSWORD, COPY_USERNAME, ItemActions
from .tree_move import FOLDER_DEPTH_WARNING, MoveTree, item_ancestors, item_depth
from .search import SearchField
from .widgets import add_button, confirm


ADD_ACCOUNT = "+ Account"
EDIT = "Edit"
RENAME_MANUAL = "Edit the service label, then save the entry."
RENAME_GENERATED = "Edit the service label, then generate and save the entry."
TREE_COLUMN_COUNT = 2
LABEL_COLUMN = 0
ACTION_COLUMN = 1


class AccountsTree(QWidget):
    def __init__(self, workspace, root):
        super().__init__()
        self.workspace = workspace
        self.root = root
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["explorer_spacing"])
        self.search = SearchField("Search by label, username, or field")
        layout.addWidget(self.search)
        create = QHBoxLayout()
        add_button(create, ADD_FOLDER, self.create_folder)
        add_button(create, ADD_ACCOUNT, self.new_entry)
        self.tree = MoveTree()
        self.actions = ItemActions(self.tree, self.rename, self.delete, account_actions=self.account_actions)
        create.addWidget(self.actions)
        layout.addLayout(create)
        self.tree.moved.connect(self.after_move)
        self.tree.warning.connect(lambda message: self.workspace.banner.notify(message, "warning"))
        self.tree.setColumnCount(TREE_COLUMN_COUNT)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(LABEL_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(ACTION_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setAccessibleName("Account folders and entries")
        layout.addWidget(self.tree, 1)
        self.empty_state = QLabel()
        self.empty_state.setProperty("muted", True)
        self.empty_state.setWordWrap(True)
        layout.addWidget(self.empty_state)
        self.expanded = None
        self.rebuild("root")
        self.tree.currentItemChanged.connect(self.choose)
        self.search.textChanged.connect(self.filter)

    def rebuild(self, select_id):
        expanded = self.expanded if self.expanded is not None else self.tree.expanded_ids()
        self.expanded = None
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
                        item.setText(LABEL_COLUMN, f"{name} · {node['identifier']}")
                    item.setToolTip(LABEL_COLUMN, f"{item.text(LABEL_COLUMN)} · v{node['version']}")
                    copy = CopyButton(
                        lambda entry=node: self.workspace.copy_account_password(entry),
                        f"Copy password for {item.text(LABEL_COLUMN)}",
                        source=account_password_source(key),
                        clipboard=self.workspace.window,
                    )
                    copy.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    self.tree.setItemWidget(item, ACTION_COLUMN, copy)

            add(self.tree, self.root)
            current = self.tree.items[select_id]
            for ancestor in item_ancestors(current):
                ancestor.setExpanded(True)
            self.tree.setCurrentItem(current)
            self.tree.scrollToItem(current)
            self.filter()

    def filter(self):
        query = self.search.text().strip().casefold()
        if query and self.expanded is None:
            self.expanded = self.tree.expanded_ids()

        def visit(node):
            item = self.tree.items[node["id"]]
            if node["type"] == "folder":
                children = [visit(child) for child in node["children"]]
                visible = not query or any(children)
                if query and any(children):
                    item.setExpanded(True)
                elif not query and self.expanded is not None:
                    item.setExpanded(node["id"] in self.expanded)
            else:
                fields = [node["label"], node["identifier"]]
                for field in node["custom_fields"]:
                    fields.extend((field["key"], field["value"]))
                visible = any(query in field.casefold() for field in fields)
            item.setHidden(not visible and node is not self.root)
            return visible
        has_results = visit(self.root)
        if not query and self.expanded is not None:
            self.expanded = None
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
        self.actions.refresh()

    def current(self):
        item = self.tree.currentItem()
        return self.tree.node_for(item) if item is not None else None

    def parent_folder(self):
        item = self.tree.currentItem()
        if item is None:
            return self.root
        node = self.tree.node_for(item)
        return node if node["type"] == "folder" else self.tree.node_for(item.parent())

    def account_actions(self, node):
        actions = [(COPY_PASSWORD, self.copy)]
        if node["identifier"]:
            actions.append((COPY_USERNAME, self.copy_login))
        actions.append((EDIT, self.workspace.edit_entry))
        return actions

    def copy_login(self):
        node = self.current()
        if node and node["type"] == "account" and node["identifier"]:
            self.workspace.copy_account_username(node)

    def choose(self, item, previous):
        if item is None:
            self.actions.refresh()
            return
        node = self.current()
        if not self.workspace.select(node if node["type"] == "account" else None):
            if self.root is None:
                return
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(previous)
        self.actions.refresh()

    def new_entry(self):
        parent_id = self.parent_folder()["id"]
        if self.workspace.select(None):
            self.search.clear()
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(self.tree.items[parent_id])
            self.actions.refresh()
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
            self.workspace.copy_account_password(node)

    def rename(self):
        node = self.current()
        if node is None or node is self.root:
            return
        if node["type"] == "account":
            self.workspace.rename_entry()
            self.workspace.banner.notify(RENAME_MANUAL if node["mode"] == engine.MANUAL else RENAME_GENERATED)
            return
        name, ok = rename_text(QInputDialog.getText, self, "Rename folder", "Folder name", text=node["name"])
        if ok and name.strip() and name.strip() != node["name"]:
            node["name"] = name.strip()
            self.tree.refresh_folder(self.tree.items[node["id"]])
            self.workspace.mark_dirty()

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
            self.workspace.accounts_changed()

    def dispose(self):
        self.expanded = None
        with QSignalBlocker(self.search), QSignalBlocker(self.tree):
            self.search.clear()
            self.tree.clear()
        self.root = None
