"""Read-only account inspection and recipe summary."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .reveal_widgets import ItemRevealDelegate, LabelReveal
from .transitions import remaining_page_fade
from .widgets import FIELD_HEADERS, AccountNoteEdit, SecretField, add_button


RECIPE_PILL_COLUMNS = 3
RECIPE_PILL_COUNT = 6


class CompactLabel(QLabel):
    """Keep long vault values on one line and expose the full text on hover."""
    def __init__(self, *, reveal=False):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.value = ""
        self.scramble = LabelReveal(self) if reveal else None

    def display(self, value):
        if self.scramble is not None and value != self.value:
            self.scramble.cancel()
        self.value = value
        self.setAccessibleName(value)
        self.setToolTip(value)
        elided = self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, self.width())
        if elided != self.text():
            self.setText(elided)
            if self.scramble is not None:
                self.scramble.update_elision()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.display(self.value)


class ReadOnlyFields(QTableWidget):
    def __init__(self, copy):
        super().__init__(0, 3)
        self.copy = copy
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            item = self.currentItem()
            if item is not None:
                self.copy(item.text())
        else:
            super().keyPressEvent(event)


class AccountDetailCard(QFrame):
    def __init__(self, copy, edit, delete):
        super().__init__()
        self.copy = copy
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        self.path = CompactLabel()
        self.path.setProperty("muted", True)
        self.title = CompactLabel(reveal=True)
        self.title.setProperty("heading", True)
        layout.addWidget(self.path)
        layout.addWidget(self.title)
        form = QGridLayout()
        self.login = CompactLabel(reveal=True)
        self.password = SecretField(readonly=True, copy=copy)
        self.login_label = QLabel("Primary login")
        form.addWidget(self.login_label, 0, 0)
        form.addWidget(self.login, 0, 1)
        self.copy_login = QPushButton("Copy")
        self.copy_login.setAccessibleName("Copy primary login")
        self.copy_login.clicked.connect(lambda: copy(self.login.value))
        form.addWidget(self.copy_login, 0, 2)
        form.addWidget(QLabel("Stored password"), 1, 0)
        form.addWidget(self.password, 1, 1)
        button = QPushButton("Copy")
        button.setAccessibleName("Copy stored password")
        button.clicked.connect(lambda: copy(self.password.entry.text()))
        form.addWidget(button, 1, 2)
        form.setColumnStretch(1, 1)
        layout.addLayout(form)
        recipe = QGridLayout()
        self.pills = []
        for i in range(RECIPE_PILL_COUNT):
            pill = CompactLabel()
            pill.setProperty("badge", True)
            pill.setProperty("mono", i == RECIPE_PILL_COUNT - 1)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pills.append(pill)
            row, column = divmod(i, RECIPE_PILL_COLUMNS)
            recipe.addWidget(pill, row, column)
            recipe.setColumnStretch(column, 1)
        layout.addLayout(recipe)
        self.entropy_summary = QLabel()
        self.entropy_summary.setProperty("muted", True)
        self.entropy_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.entropy_summary.setWordWrap(True)
        layout.addWidget(self.entropy_summary)
        self.note = AccountNoteEdit(copy, readonly=True)
        self.note.hide()
        layout.addWidget(self.note)
        self.fields = ReadOnlyFields(copy)
        self.field_reveal = ItemRevealDelegate(self.fields, range(len(FIELD_HEADERS)))
        self.fields.setItemDelegate(self.field_reveal)
        self.fields.setAccessibleName("Custom fields")
        self.fields.setHorizontalHeaderLabels((*FIELD_HEADERS, ""))
        self.fields.setMinimumHeight(0)
        self.fields.verticalHeader().hide()
        header = self.fields.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.fields, 1)
        actions = QHBoxLayout()
        add_button(actions, "Edit / Rotate", edit).setProperty("primary", True)
        actions.addStretch(1)
        add_button(actions, "Delete", delete).setProperty("danger", True)
        layout.addLayout(actions)

    def show_account(self, account, path, recipe):
        self.title.display(account["label"] or "(untitled)")
        self.path.display(" / ".join(path))
        self.login.display(account["identifier"])
        for widget in (self.login_label, self.login, self.copy_login):
            widget.setVisible(bool(account["identifier"]))
        self.copy_login.setEnabled(bool(account["identifier"]))
        self.password.reset()
        self.password.entry.setText(account["password"])
        labels = (f"v{account['version']}", recipe.mode, recipe.preset_name,
                  recipe.length, recipe.pools, recipe.detail_entropy)
        for pill, label in zip(self.pills, labels):
            pill.display(label)
        self.pills[-1].setToolTip(recipe.summary)
        self.entropy_summary.setText(recipe.summary)
        self.entropy_summary.setVisible(bool(recipe.summary))
        self.note.setPlainText(account["note"])
        self.note.setVisible(bool(account["note"]))
        self.fields.setRowCount(0)
        self.fields.setVisible(bool(account["custom_fields"]))
        for i, field in enumerate(account["custom_fields"]):
            self.fields.insertRow(i)
            self.fields.setItem(i, 0, QTableWidgetItem(field["key"]))
            self.fields.setItem(i, 1, QTableWidgetItem(field["value"]))
            button = QPushButton("Copy")
            button.setAccessibleName(f"Copy {field['key'] or 'custom field'}")
            button.clicked.connect(lambda _, row=i: self.copy(self.fields.item(row, 1).text()))
            self.fields.setCellWidget(i, 2, button)

    def start_reveal(self):
        delay = remaining_page_fade(self)
        self.title.scramble.play(delay=delay)
        self.login.scramble.play(delay=delay)
        self.note.start_reveal()
        if self.fields.rowCount():
            self.field_reveal.play(delay=delay)

    def clear(self):
        self.password.reset()
        self.field_reveal.cancel()
        self.fields.setRowCount(0)
        self.entropy_summary.clear()
        self.note.clear()
        self.note.hide()
        for label in (self.title, self.path, self.login, *self.pills):
            label.display("")
