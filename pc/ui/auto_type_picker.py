from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QListWidget, QMenu, QVBoxLayout

from .auto_type_input import Mode
from .auto_type_match import rank_accounts, search_accounts
from .motion import stop_motion
from .search import SearchField
from .theme import TOKENS
from .widgets import StyledComboBox, add_button


def plain_label(layout, text):
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setText(text)
    layout.addWidget(label)
    return label


class AutoTypePicker(QDialog):
    chosen = pyqtSignal(object, object)
    open_vault_requested = pyqtSignal()

    def __init__(self, target, root, *, ephemeral=False):
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Global Auto-Type")
        self.finishing = False
        self.setModal(True)
        self.resize(*TOKENS["auto_type_size"])
        self.ranked = rank_accounts(root, target)
        self.results = []
        self.can_type = target.elevated is False
        layout = QVBoxLayout(self)
        layout.setSpacing(TOKENS["workspace_spacing"])
        self.process = plain_label(layout, target.process or "Unknown process")
        self.process.setProperty("section", True)
        self.title = plain_label(layout, target.title or "Untitled window")
        warning = "Verify the window and focused field. Titles can be misleading."
        if target.uipi:
            warning = "Elevated target. Windows UIPI blocks Auto-Type. Use Copy Password instead."
        elif target.elevated:
            warning = "Auto-Type is disabled for elevated windows. Use Copy Password instead."
        elif target.elevated is None:
            warning = "Cannot verify target privileges. Only Copy Password is available."
        self.notice = plain_label(layout, warning)
        self.notice.setProperty("invalid", not self.can_type)
        self.search = SearchField("Search all accounts by name, login or URI")
        layout.addWidget(self.search)
        self.items = QListWidget()
        layout.addWidget(self.items, 1)
        self.mode = StyledComboBox()
        self.mode.setAccessibleName("Typing mode")
        layout.addWidget(self.mode)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        cancel = add_button(actions, "Cancel", self.reject)
        self.open_vault_button = add_button(actions, "Open Vault", self.request_open_vault)
        self.open_vault_button.setVisible(not ephemeral)
        actions.addStretch()
        self.copy = add_button(actions, "Copy Password", lambda: self.choose(None))
        self.type_button = add_button(actions, "Auto-Type", self.activate_selection)
        self.type_button.setProperty("primary", True)
        for button in (cancel, self.open_vault_button, self.copy, self.type_button):
            button.setAutoDefault(False)
        QApplication.instance().applicationStateChanged.connect(self.application_state_changed)
        self.search.installEventFilter(self)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.activate_selection)
        self.items.currentRowChanged.connect(self.select)
        self.items.itemActivated.connect(self.activate_selection)
        self.items.itemDoubleClicked.connect(self.activate_selection)
        self.filter("")
        self.search.setFocus()

    def filter(self, query):
        self.items.clear()
        self.results = search_accounts(self.ranked, query)
        for account in self.results:
            label = account["label"] or "Unnamed account"
            login = account["identifier"]
            self.items.addItem(f"{label}   ·   {login}" if login else label)
        self.items.setCurrentRow(0)
        self.select(self.items.currentRow())

    def select(self, row):
        selected = 0 <= row < len(self.results)
        self.mode.clear()
        if selected:
            modes = tuple(Mode) if self.results[row]["identifier"] else (Mode.PASSWORD,)
            for mode in modes:
                self.mode.addItem(mode.value, mode)
        self.mode.setEnabled(selected and self.can_type)
        self.type_button.setEnabled(self.mode.isEnabled())
        self.copy.setEnabled(selected)

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                step = 1 if event.key() == Qt.Key.Key_Down else -1
                row = self.items.currentRow() + step
                if 0 <= row < self.items.count():
                    self.items.setCurrentRow(row)
                return True
        return super().eventFilter(watched, event)

    def request_open_vault(self):
        if not self.finishing:
            self.open_vault_requested.emit()

    def activate_selection(self):
        self.choose(self.mode.currentData() if self.can_type else None)

    def choose(self, mode):
        item = self.items.currentItem()
        if self.finishing or item is None or not item.isSelected():
            return
        row = self.items.currentRow()
        if 0 <= row < len(self.results) and (mode is None or self.can_type):
            self.chosen.emit(self.results[row], mode)

    def done(self, result):
        if not self.finishing:
            self.finishing = True
            for menu in self.findChildren(QMenu):
                menu.close()
            super().done(result)

    def owns_active_popup(self):
        widget = QApplication.activePopupWidget()
        while widget is not None:
            if widget is self:
                return True
            widget = widget.parentWidget()
        return False

    def application_state_changed(self, state):
        if self.isVisible() and state != Qt.ApplicationState.ApplicationActive:
            self.reject()

    def event(self, event):
        if event.type() == QEvent.Type.WindowDeactivate and self.isVisible() and not self.owns_active_popup():
            self.reject()
        return super().event(event)

    def clear(self):
        stop_motion(self)
        self.ranked.clear()
        self.results.clear()
        self.search.setText("")
        self.items.clear()
        self.title.clear()
        self.process.clear()
        self.mode.clear()
