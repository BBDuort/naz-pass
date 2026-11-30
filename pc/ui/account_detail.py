"""Read-only account inspection and recipe summary."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import engine
from .widgets import FIELD_HEADERS, AccountNoteEdit, SecretField, add_button


class CompactLabel(QLabel):
    """Keep long vault values on one line and expose the full text on hover."""
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.value = ""

    def display(self, value):
        self.value = value
        self.setAccessibleName(value)
        self.setToolTip(value)
        self.setText(self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, self.width()))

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
        self.title = CompactLabel()
        self.title.setProperty("heading", True)
        layout.addWidget(self.path)
        layout.addWidget(self.title)
        form = QGridLayout()
        self.login = CompactLabel()
        self.password = SecretField(readonly=True, copy=copy)
        form.addWidget(QLabel("Primary login"), 0, 0)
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
        for i in range(6):
            pill = CompactLabel()
            pill.setProperty("badge", True)
            pill.setProperty("mono", i == 5)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pills.append(pill)
            recipe.addWidget(pill, i // 3, i % 3)
            recipe.setColumnStretch(i % 3, 1)
        layout.addLayout(recipe)
        self.note = AccountNoteEdit(copy, readonly=True)
        self.note.hide()
        layout.addWidget(self.note)
        self.fields = ReadOnlyFields(copy)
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

    def show_account(self, account, path, preset):
        self.title.display(account["label"] or "(untitled)")
        self.path.display(" / ".join(path))
        self.login.display(account["identifier"])
        self.copy_login.setEnabled(bool(account["identifier"]))
        self.password.reset()
        self.password.entry.setText(account["password"])
        mode = account["mode"]
        config = engine.DEFAULTS[mode] | account["config"]
        bits, summary = engine.estimate_entropy(mode, config)
        if mode == "pattern":
            length = f"{len(config['pattern'])} characters"
            pools = dict.fromkeys(engine.TOKENS[c] for c in config["pattern"] if c in engine.TOKENS)
        elif mode == "passphrase":
            length = f"{config['word_count']} words"
            pools = ["Words", "digits"] if config["append_number"] else ["Words"]
        else:
            length = f"{config['length']} characters"
            pools = ["digits"] if mode == "pin" else [p for p in engine.POOLS if config[p]]
        pool_labels = {"upper": "A–Z", "lower": "a–z", "digits": "0–9", "symbols": "#"}
        labels = (f"v{account['version']}", "PIN" if mode == "pin" else mode.title(), preset,
                  length, " · ".join(pool_labels.get(pool, pool) for pool in pools), f"≈ {bits:.1f} bits")
        for pill, label in zip(self.pills, labels):
            pill.display(label)
        self.pills[-1].setToolTip(summary)
        self.note.setPlainText(account["note"])
        self.note.setVisible(bool(account["note"]))
        self.fields.setRowCount(0)
        for i, field in enumerate(account["custom_fields"]):
            self.fields.insertRow(i)
            self.fields.setItem(i, 0, QTableWidgetItem(field["key"]))
            self.fields.setItem(i, 1, QTableWidgetItem(field["value"]))
            button = QPushButton("Copy")
            button.setAccessibleName(f"Copy {field['key'] or 'custom field'}")
            button.clicked.connect(lambda _, row=i: self.copy(self.fields.item(row, 1).text()))
            self.fields.setCellWidget(i, 2, button)

    def clear(self):
        self.password.reset()
        self.fields.setRowCount(0)
        self.note.clear()
        self.note.hide()
        for label in (self.title, self.path, self.login, *self.pills):
            label.display("")
