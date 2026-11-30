"""Internal tree moves shared by the account and note explorers."""

from PyQt6.QtCore import QMimeData, Qt, pyqtSignal
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QAbstractItemView, QTreeWidget

from . import engine


ROLE = Qt.ItemDataRole.UserRole
NODE_MIME = "application/x-nazpass-tree-node"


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

    def __init__(self, nodes):
        super().__init__()
        self.nodes = nodes
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)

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
        destination = self.nodes[parent.data(0, ROLE)]
        if destination["type"] != "folder":
            return False
        node = self.nodes[source.data(0, ROLE)]
        ancestor, depth = parent, -1
        while ancestor is not None:
            if ancestor is source:
                return False
            ancestor, depth = ancestor.parent(), depth + 1
        if depth + 1 + folder_height(node) > engine.MAX_TREE_DEPTH:
            self.warning.emit(f"Folder nesting limit reached ({engine.MAX_TREE_DEPTH} levels).")
            return False
        old = self.nodes[source.parent().data(0, ROLE)]["children"]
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
