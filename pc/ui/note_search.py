from PyQt6.QtWidgets import QLabel

from .widgets import make_line_edit


SEARCH_NOTES = "Search by title, content, or folder"
EMPTY_NOTES = "Add a note or folder."
NO_RESULTS = "No matching notes."


class NoteSearch:
    def __init__(self, tree):
        self.tree = tree
        self.search = make_line_edit(placeholder=SEARCH_NOTES)
        self.search.setAccessibleName(SEARCH_NOTES)
        self.empty_state = QLabel()
        self.empty_state.setProperty("muted", True)
        self.empty_state.setWordWrap(True)
        self.expanded = None
        self.search.textChanged.connect(self.apply)

    def apply(self):
        query = self.search.text().strip().casefold()
        if query and self.expanded is None:
            self.expanded = self.tree.expanded_ids()

        def visit(node, branch=False):
            item = self.tree.items[node["id"]]
            matches = branch or not query or query in node["name"].casefold()
            if node["type"] == "folder":
                children = [visit(child, matches) for child in node["children"]]
                visible = matches or any(children)
                if query and visible:
                    item.setExpanded(True)
                elif not query and self.expanded is not None:
                    item.setExpanded(node["id"] in self.expanded)
            else:
                visible = matches or query in node["content"].casefold()
            item.setHidden(not visible)
            return visible

        root = self.tree.nodes["root"]
        results = [visit(child) for child in root["children"]]
        if query:
            self.tree.items["root"].setExpanded(True)
            message = "" if any(results) else NO_RESULTS
        else:
            if self.expanded is not None:
                self.tree.items["root"].setExpanded("root" in self.expanded)
                self.expanded = None
            message = "" if results else EMPTY_NOTES
        self.empty_state.setText(message)
        self.empty_state.setVisible(bool(message))
        current = self.tree.currentItem()
        if current is not None and current.isHidden():
            self.tree.setCurrentItem(None)
            self.tree.clearSelection()
