from PyQt6.QtCore import QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QTableWidget

from .reveal_widgets import LineReveal
from .theme import TOKENS
from .widgets import FIELD_HEADERS, AccountNoteEdit, CollapsibleSection, PrivateLineEdit, add_button


EXTRA_TITLE = "Extra Details"
NOTE_TITLE = "Account Note"
FIELDS_TITLE = "Custom Fields"
ADD_FIELD = "Add Field"
REMOVE_FIELD = "Remove Field"
FIELD_EXAMPLES = ("e.g. Website, Recovery Email", "e.g. https://...")


class ExtraDetails(CollapsibleSection):
    changed = pyqtSignal()

    def __init__(self, copy):
        super().__init__(EXTRA_TITLE)
        self.copy = copy
        self.note = AccountNoteEdit(copy)
        self.note.textChanged.connect(self.changed)
        self.content.addWidget(QLabel(NOTE_TITLE))
        self.content.addWidget(self.note)
        actions = QHBoxLayout()
        actions.addWidget(QLabel(FIELDS_TITLE))
        actions.addStretch()
        add_button(actions, ADD_FIELD, self.add_field)
        self.remove = add_button(actions, REMOVE_FIELD, self.remove_field)
        self.content.addLayout(actions)
        self.fields = QTableWidget(0, len(FIELD_HEADERS))
        self.fields.setAlternatingRowColors(True)
        self.fields.setHorizontalHeaderLabels(FIELD_HEADERS)
        self.fields.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fields.verticalHeader().hide()
        self.fields.setMinimumHeight(TOKENS["fields_min_height"])
        self.fields.setAccessibleName(FIELDS_TITLE)
        self.fields.currentCellChanged.connect(lambda row, *_: self.remove.setEnabled(row >= 0))
        self.content.addWidget(self.fields)

    def clear_row(self, row):
        for column in range(self.fields.columnCount()):
            entry = self.fields.cellWidget(row, column)
            if entry is not None:
                with QSignalBlocker(entry):
                    entry.setText("")
                if hasattr(entry, "original_field"):
                    entry.original_field = None

    def load(self, account):
        note = account["note"] if account else ""
        fields = account["custom_fields"] if account else []
        self.note.setPlainText(note)
        for row in range(self.fields.rowCount()):
            self.clear_row(row)
        self.fields.setRowCount(0)
        self.remove.setEnabled(False)
        for field in fields:
            self.insert_field(field)
        self.set_expanded(bool(note or fields))

    def insert_field(self, field):
        row = self.fields.rowCount()
        self.fields.insertRow(row)
        for column, name in enumerate(("key", "value")):
            entry = PrivateLineEdit(self.copy)
            if column == 0:
                entry.original_field = field
            entry.setText(field[name])
            entry.scramble = LineReveal(entry)
            entry.setPlaceholderText(FIELD_EXAMPLES[column])
            entry.setAccessibleName(f"Field {row + 1} {FIELD_HEADERS[column]}")
            self.fields.setCellWidget(row, column, entry)
            entry.textChanged.connect(lambda: self.changed.emit())
        return row

    def add_field(self):
        row = self.insert_field({"key": "", "value": ""})
        self.fields.setCurrentCell(row, 0)
        self.fields.cellWidget(row, 0).setFocus()
        self.changed.emit()

    def remove_field(self):
        row = self.fields.currentRow()
        if row >= 0:
            self.clear_row(row)
            self.fields.removeRow(row)
            self.changed.emit()

    def custom_fields(self):
        return [{**self.fields.cellWidget(row, 0).original_field,
                 "key": self.fields.cellWidget(row, 0).text(), "value": self.fields.cellWidget(row, 1).text()}
                for row in range(self.fields.rowCount())]

    def reveal(self, delay):
        if not self.body.isVisible():
            return
        for row in range(self.fields.rowCount()):
            for column in range(self.fields.columnCount()):
                entry = self.fields.cellWidget(row, column)
                if not entry.hasFocus():
                    entry.scramble.play(delay=delay)
        if not self.note.hasFocus():
            self.note.start_reveal()
