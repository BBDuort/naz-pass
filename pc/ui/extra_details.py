from PyQt6.QtCore import QSignalBlocker, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QTableWidget, QVBoxLayout, QWidget

from .reveal_widgets import LineReveal
from .theme import TOKENS
from .widgets import FIELD_HEADERS, AccountNoteEdit, CollapsibleSection, PrivateLineEdit, add_button


EXTRA_TITLE = "Extra Details"
URI_TITLE = "Website or app URI"
ADD_URI = "Add URI"
REMOVE_URI = "Remove URI"
URI_EXAMPLE = "example.com or androidapp://com.example.app"
NOTE_TITLE = "Account note"
FIELDS_TITLE = "Custom fields"
ADD_FIELD = "Add Field"
REMOVE_FIELD = "Remove Field"
FIELD_EXAMPLES = ("e.g. Website, Recovery Email", "e.g. https://...")


class ExtraDetails(CollapsibleSection):
    changed = pyqtSignal()

    def __init__(self, copy):
        super().__init__(EXTRA_TITLE)
        self.copy = copy
        uri_actions = QHBoxLayout()
        uri_actions.addWidget(QLabel("Websites and apps"))
        uri_actions.addStretch()
        add_button(uri_actions, ADD_URI, self.add_uri)
        self.content.addLayout(uri_actions)
        self.uri_rows = QVBoxLayout()
        self.content.addLayout(self.uri_rows)
        self.uri_entries = []
        self.uri_warning = QLabel("Enter a URI or remove the empty row.")
        self.content.addWidget(self.uri_warning)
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

    def insert_uri(self, value):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(*TOKENS["no_margins"])
        entry = PrivateLineEdit(self.copy)
        entry.setAccessibleName(URI_TITLE)
        entry.setPlaceholderText(URI_EXAMPLE)
        entry.setText(value)
        entry.scramble = LineReveal(entry)
        entry.textChanged.connect(self.changed)
        layout.addWidget(entry, 1)
        add_button(layout, REMOVE_URI, lambda: self.remove_uri(entry))
        self.uri_rows.addWidget(row)
        self.uri_entries.append(entry)
        return entry

    def add_uri(self):
        self.insert_uri("").setFocus()
        self.changed.emit()

    def remove_uri(self, entry):
        self.uri_entries.remove(entry)
        row = entry.parentWidget()
        entry.scramble.cancel()
        with QSignalBlocker(entry):
            entry.setText("")
        self.uri_rows.removeWidget(row)
        row.hide()
        row.deleteLater()
        self.changed.emit()

    def uris(self):
        return [entry.text() for entry in self.uri_entries]

    def valid_uris(self):
        try:
            return all(uri.strip() and uri.encode("utf-8") for uri in self.uris())
        except UnicodeEncodeError:
            return False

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
        uris = account.get("uris", []) if account else []
        for entry in self.uri_entries.copy():
            self.remove_uri(entry)
        for uri in uris:
            self.insert_uri(uri)
        self.note.setPlainText(note)
        for row in range(self.fields.rowCount()):
            self.clear_row(row)
        self.fields.setRowCount(0)
        self.remove.setEnabled(False)
        for field in fields:
            self.insert_field(field)
        self.set_expanded(bool(note or fields or self.uri_entries))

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
        for entry in self.uri_entries:
            if not entry.hasFocus():
                entry.scramble.play(delay=delay)
        if not self.note.hasFocus():
            self.note.start_reveal()
