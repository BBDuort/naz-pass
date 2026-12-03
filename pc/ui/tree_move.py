"""Shared item indexing, presentation and moves for the vault explorers."""

from PyQt6.QtCore import QMimeData, Qt, pyqtSignal
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QAbstractItemView, QStyle, QTreeWidget, QTreeWidgetItem

from . import engine


ROLE = Qt.ItemDataRole.UserRole
NODE_MIME = "application/x-nazpass-tree-node"
FOLDER_DEPTH_WARNING = f"Folder nesting limit reached ({engine.MAX_TREE_DEPTH} levels)."


def item_ancestors(item):
    while (item := item.parent()) is not None:
        yield item


def item_depth(item):
    return sum(1 for _ in item_ancestors(item))


def folder_height(node):
    if node["type"] != "folder":
        return -1
    return 1 + max((folder_height(child) for child in node["children"]), default=-1)


def configure_item(item, node):
    flags = item.flags()
    if node["id"] == "root":
        flags &= ~Qt.ItemFlag.ItemIsDragEnabled
    if node["type"] != "folder":
        flags &= ~Qt.ItemFlag.ItemIsDropEnabled
    item.setFlags(flags)


class MoveTree(QTreeWidget):
    moved = pyqtSignal(str)
    warning = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.nodes = {}
        self.items = {}
        self.setAlternatingRowColors(True)
        self.setHeaderHidden(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)

    def add_item(self, parent, node, name):
        item = QTreeWidgetItem(parent, [name])
        key = node["id"]
        self.items[key] = item
        self.nodes[key] = node
        item.setData(0, ROLE, key)
        configure_item(item, node)
        if node["type"] == "folder":
            self.refresh_folder(item)
        pixmap = QStyle.StandardPixmap
        icon = pixmap.SP_DirIcon if node["type"] == "folder" else pixmap.SP_FileIcon
        item.setIcon(0, self.style().standardIcon(icon))
        return item

    def refresh_folder(self, item):
        node = self.node_for(item)
        count = len(node["children"])
        units = "item" if count == 1 else "items"
        item.setText(0, f"{node['name']} · {count} {units}")

    def node_for(self, item):
        return self.nodes[item.data(0, ROLE)]

    def expanded_ids(self):
        return {key for key, item in self.items.items() if item.isExpanded()}

    def unindex_branch(self, node):
        del self.nodes[node["id"]]
        del self.items[node["id"]]
        for child in node.get("children", ()):
            self.unindex_branch(child)

    def clear(self):
        self.items.clear()
        self.nodes.clear()
        super().clear()

    def mimeTypes(self):
        return [NODE_MIME]

    def startDrag(self, supported_actions):
        item = self.currentItem()
        if item is None or item.parent() is None:
            return
        # The dictionary owns the move. Qt's default startDrag may also delete the source row.
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(NODE_MIME, item.data(0, ROLE).encode())
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)
        drag.deleteLater()

    def dropEvent(self, event):
        if event.source() is not self:
            event.ignore()
            return
        source = self.currentItem()
        if source is None or bytes(event.mimeData().data(NODE_MIME)) != source.data(0, ROLE).encode():
            event.ignore()
            return
        target = self.itemAt(event.position().toPoint())
        where = self.dropIndicatorPosition()
        position = self.DropIndicatorPosition
        if target is None or where == position.OnViewport:
            parent, index = self.topLevelItem(0), -1
        elif where == position.OnItem:
            parent, index = target, -1
        else:
            parent = target.parent()
            if parent is None:
                event.ignore()
                return
            index = parent.indexOfChild(target) + (where == position.BelowItem)
        if self.move_item(source, parent, index):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def move_item(self, source, parent, index=-1):
        if source is None or source.parent() is None or parent is None:
            return False
        destination = self.node_for(parent)
        if destination["type"] != "folder":
            return False
        node = self.node_for(source)
        ancestors = tuple(item_ancestors(parent))
        if source is parent or source in ancestors:
            return False
        if len(ancestors) + 1 + folder_height(node) > engine.MAX_TREE_DEPTH:
            self.warning.emit(FOLDER_DEPTH_WARNING)
            return False
        old = self.node_for(source.parent())["children"]
        children = destination["children"]
        old_index = old.index(node)
        if index < 0:
            index = len(children)
        if old is children:
            if index > old_index:
                index -= 1
            if index == old_index:
                return False
        old.pop(old_index)
        children.insert(index, node)
        self.moved.emit(node["id"])
        return True
