from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMenu, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from . import engine
from .theme import TOKENS
from .tree_move import ROLE, folder_height


ADD_FOLDER = "+ Folder"
ITEM_ACTIONS = "Item actions"
OVERFLOW = "⋯"
MOVE_TO = "Move To..."
DESTINATION = "Choose a destination folder"
RENAME = "Rename"
DELETE = "Delete"
COPY_PASSWORD = "Copy Password"
COPY_USERNAME = "Copy Username"
ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class FolderPicker(QDialog):
    def __init__(self, root, moving, current_parent, parent):
        super().__init__(parent)
        self.setWindowTitle(MOVE_TO)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(DESTINATION))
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


class ItemActions(QToolButton):
    def __init__(self, tree, rename, delete, *, account_actions=None):
        super().__init__()
        self.tree = tree
        self.rename = rename
        self.delete = delete
        self.account_actions = account_actions
        self.setObjectName("overflow")
        self.setText(OVERFLOW)
        self.setAccessibleName(ITEM_ACTIONS)
        self.setToolTip(ITEM_ACTIONS)
        self.setFixedSize(TOKENS["overflow_size"], TOKENS["overflow_size"])
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setMenu(QMenu(self))
        self.setEnabled(False)
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tree.customContextMenuRequested.connect(self.show_menu)
        tree.itemSelectionChanged.connect(self.refresh)
        tree.installEventFilter(self)

    def current(self):
        item = self.tree.currentItem()
        if item is not None and item.isSelected() and item.parent() is not None and not item.isHidden():
            return self.tree.node_for(item)

    def refresh(self):
        node = self.current()
        self.setEnabled(node is not None)
        menu = self.menu()
        menu.clear()
        if node is None:
            return
        if node["type"] == "account":
            for label, action in self.account_actions(node):
                menu.addAction(label, action)
        menu.addAction(MOVE_TO, self.move)
        menu.addAction(RENAME, self.rename)
        menu.addAction(DELETE, self.delete)

    def show_menu(self, point):
        item = self.tree.itemAt(point)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        if item is self.tree.currentItem() and self.isEnabled():
            self.menu().exec(self.tree.viewport().mapToGlobal(point))

    def move(self):
        node = self.current()
        if node is None:
            return
        parent = self.tree.node_for(self.tree.currentItem().parent())
        dialog = FolderPicker(self.tree.nodes["root"], node, parent, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.tree.selectedItems():
            destination = self.tree.items[dialog.tree.selectedItems()[0].data(0, ROLE)]
            self.tree.move_item(self.tree.items[node["id"]], destination)
        dialog.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.KeyPress or watched is not self.tree:
            return False
        item = self.tree.currentItem()
        if item is None or not item.isSelected() or item.isHidden():
            return False
        key = event.key()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if key == Qt.Key.Key_F2 and not modifiers and item.parent() is not None:
            self.rename()
            return True
        if self.account_actions is None:
            return False
        node = self.tree.node_for(item)
        enter = key in ENTER_KEYS and not modifiers
        if node["type"] == "folder":
            if enter:
                item.setExpanded(not item.isExpanded())
            return enter
        control = Qt.KeyboardModifier.ControlModifier
        if enter or (key == Qt.Key.Key_C and modifiers == control):
            action = COPY_PASSWORD
        elif key == Qt.Key.Key_C and modifiers == control | Qt.KeyboardModifier.ShiftModifier:
            action = COPY_USERNAME
        else:
            return False
        callback = dict(self.account_actions(node)).get(action)
        if callback:
            callback()
        return True
