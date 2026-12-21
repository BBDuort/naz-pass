from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import engine
from .buttons import (
    CopyButton, account_field_source, account_note_source, account_password_source, account_username_source,
)
from .key2_source import KEY_TITLE, source_name
from .reveal_widgets import ItemRevealDelegate, LabelReveal
from .theme import TOKENS
from .transitions import remaining_page_fade
from .widgets import FIELD_HEADERS, AccountNoteEdit, CollapsibleSection, SecretField, add_button


RECIPE_PILL_COLUMNS = 3
RECIPE_PILL_COUNT = 6
RECIPE_TITLE = "Recipe & Details"
NOTE_TITLE = "Account Note"
FIELDS_TITLE = "Custom Fields"
COPY_NOTE_NAME = "Copy account note"
FORM_LABEL_COLUMN = 0
FORM_VALUE_COLUMN = 1
FORM_ACTION_COLUMN = 2
FIELD_KEY_COLUMN = 0
FIELD_VALUE_COLUMN = 1
FIELD_COPY_COLUMN = 2
FIELD_COLUMN_COUNT = len(FIELD_HEADERS) + 1


class CompactLabel(QLabel):
    def __init__(self, *, reveal=False):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.value = ""
        self.tip = None
        self.scramble = LabelReveal(self) if reveal else None

    def display(self, value, tooltip=None):
        if self.scramble is not None and value != self.value:
            self.scramble.cancel()
        self.value = value
        self.tip = tooltip
        self.setAccessibleName(value)
        self.setToolTip(value if tooltip is None else tooltip)
        elided = self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, self.width())
        if elided != self.text():
            self.setText(elided)
            if self.scramble is not None:
                self.scramble.update_elision()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.display(self.value, self.tip)


class ReadOnlyFields(QTableWidget):
    def __init__(self, copy):
        super().__init__(0, FIELD_COLUMN_COUNT)
        self.copy = copy
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

    def sizeHint(self):
        return self.minimumSizeHint()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            item = self.currentItem()
            if item is not None:
                self.copy(item.text())
        else:
            super().keyPressEvent(event)


class AccountDetailCard(QFrame):
    def __init__(self, copy, edit, delete, *, copy_password=None, clipboard=None):
        super().__init__()
        self.copy = copy
        self.copy_password_action = copy_password
        self.clipboard = clipboard
        card = QVBoxLayout(self)
        card.setContentsMargins(*TOKENS["form_margins"])
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        card.addWidget(self.scroll, 1)
        body = QWidget()
        body.setObjectName("entryBody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(*TOKENS["no_margins"])
        self.path = CompactLabel()
        self.path.setProperty("muted", True)
        self.title = CompactLabel(reveal=True)
        self.title.setProperty("heading", True)
        layout.addWidget(self.path)
        layout.addWidget(self.title)
        form = QGridLayout()
        self.login = CompactLabel(reveal=True)
        self.password = SecretField(readonly=True, copy=copy)
        self.login_label = QLabel("Username")
        form.addWidget(self.login_label, 0, FORM_LABEL_COLUMN)
        form.addWidget(self.login, 0, FORM_VALUE_COLUMN)
        self.copy_login = CopyButton(self.copy_account_username, "Copy username", clipboard=clipboard)
        form.addWidget(self.copy_login, 0, FORM_ACTION_COLUMN)
        form.addWidget(QLabel("Stored password"), 1, FORM_LABEL_COLUMN)
        form.addWidget(self.password, 1, FORM_VALUE_COLUMN)
        self.copy_password = CopyButton(self.copy_account_password, "Copy stored password", clipboard=clipboard)
        form.addWidget(self.copy_password, 1, FORM_ACTION_COLUMN)
        form.setColumnStretch(FORM_VALUE_COLUMN, 1)
        layout.addLayout(form)
        self.recipe = CollapsibleSection(RECIPE_TITLE)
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
        self.recipe.content.addLayout(recipe)
        self.key_source = QLabel()
        self.key_source.setTextFormat(Qt.TextFormat.PlainText)
        self.key_source.setWordWrap(True)
        self.recipe.content.addWidget(self.key_source)
        self.entropy_summary = QLabel()
        self.entropy_summary.setProperty("muted", True)
        self.entropy_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.entropy_summary.setWordWrap(True)
        self.recipe.content.addWidget(self.entropy_summary)
        self.note_header = QWidget()
        note_header_layout = QHBoxLayout(self.note_header)
        note_header_layout.setContentsMargins(*TOKENS["no_margins"])
        self.note_label = QLabel(NOTE_TITLE)
        note_header_layout.addWidget(self.note_label)
        note_header_layout.addStretch(1)
        self.copy_note = CopyButton(self.copy_account_note, COPY_NOTE_NAME, clipboard=clipboard)
        self.copy_note.setEnabled(False)
        note_header_layout.addWidget(self.copy_note)
        self.note_header.hide()
        self.note = AccountNoteEdit(copy, readonly=True)
        self.note.hide()
        self.fields = ReadOnlyFields(copy)
        self.field_reveal = ItemRevealDelegate(self.fields, range(len(FIELD_HEADERS)))
        self.fields.setItemDelegate(self.field_reveal)
        self.fields.setAccessibleName(FIELDS_TITLE)
        self.fields.setHorizontalHeaderLabels((*FIELD_HEADERS, ""))
        self.fields.setMinimumHeight(0)
        self.fields.verticalHeader().hide()
        header = self.fields.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(FIELD_COPY_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.fields, 1)
        layout.addWidget(self.note_header)
        layout.addWidget(self.note)
        layout.addWidget(self.recipe)
        self.spacer = QWidget()
        layout.addWidget(self.spacer, 1)
        self.scroll.setWidget(body)
        self.recipe.opened.connect(self.show_recipe)
        self.account = None
        actions = QHBoxLayout()
        add_button(actions, "Edit", edit).setProperty("primary", True)
        actions.addStretch(1)
        add_button(actions, "Delete", delete).setProperty("danger", True)
        card.addLayout(actions)

    def hideEvent(self, event):
        self.password.reset()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self.account is not None:
            self.password.entry.setText(self.account["password"])

    def show_recipe(self):
        self.scroll.widget().layout().activate()
        self.scroll.ensureWidgetVisible(self.recipe)

    def show_source(self, account, profiles):
        generated = account["mode"] != engine.MANUAL
        self.key_source.setText(f"{KEY_TITLE}: {source_name(account, profiles)}" if generated else "")
        self.key_source.setVisible(generated)

    def copy_account_username(self):
        if self.account is None or not self.login.value:
            return False
        return self.copy(self.login.value, source=account_username_source(self.account["id"]))

    def copy_account_password(self):
        if self.account is None:
            return False
        if self.copy_password_action is not None:
            return self.copy_password_action(self.account)
        return self.copy(self.password.entry.text(), source=account_password_source(self.account["id"]))

    def copy_custom_field(self, row):
        item = self.fields.item(row, FIELD_VALUE_COLUMN)
        if self.account is None or item is None:
            return False
        return self.copy(item.text(), source=account_field_source(self.account["id"], row))

    def copy_account_note(self):
        if self.account is None or not self.account["note"]:
            return False
        return self.copy(self.account["note"], source=account_note_source(self.account["id"]))

    def show_account(self, account, path, recipe, profiles):
        self.account = account
        self.copy_password.set_source(account_password_source(account["id"]))
        self.copy_login.set_source(account_username_source(account["id"]) if account["identifier"] else None)
        self.show_source(account, profiles)
        self.title.display(account["label"] or "(untitled)")
        self.path.display(" / ".join(path))
        self.login.display(account["identifier"])
        for widget in (self.login_label, self.login, self.copy_login):
            widget.setVisible(bool(account["identifier"]))
        self.copy_login.setEnabled(bool(account["identifier"]))
        self.password.reset()
        self.password.entry.setText(account["password"])
        self.recipe.set_expanded(False)
        labels = (f"v{account['version']}", recipe.mode, recipe.preset_name,
                  recipe.length, recipe.pools, recipe.detail_entropy)
        for pill, label in zip(self.pills, labels):
            pill.display(label)
            pill.setVisible(bool(label))
        self.pills[-1].display(recipe.detail_entropy, recipe.summary)
        self.entropy_summary.setText(recipe.summary)
        self.entropy_summary.setVisible(bool(recipe.summary))
        has_note = bool(account["note"])
        self.copy_note.set_source(account_note_source(account["id"]) if has_note else None)
        self.copy_note.setEnabled(has_note)
        self.note_header.setVisible(has_note)
        self.note.setPlainText(account["note"])
        self.note.setVisible(has_note)
        self.fields.setRowCount(0)
        self.fields.setVisible(bool(account["custom_fields"]))
        self.spacer.setVisible(not account["custom_fields"])
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().minimum())
        for i, field in enumerate(account["custom_fields"]):
            self.fields.insertRow(i)
            self.fields.setItem(i, FIELD_KEY_COLUMN, QTableWidgetItem(field["key"]))
            self.fields.setItem(i, FIELD_VALUE_COLUMN, QTableWidgetItem(field["value"]))
            button = CopyButton(
                lambda row=i: self.copy_custom_field(row),
                f"Copy {field['key'] or 'custom field'}",
                source=account_field_source(account["id"], i),
                clipboard=self.clipboard,
            )
            self.fields.setCellWidget(i, FIELD_COPY_COLUMN, button)

    def start_reveal(self):
        delay = remaining_page_fade(self)
        self.title.scramble.play(delay=delay)
        self.login.scramble.play(delay=delay)
        self.note.start_reveal()
        if self.fields.rowCount():
            self.field_reveal.play(delay=delay)

    def clear(self):
        self.account = None
        self.copy_password.set_source(None)
        self.copy_login.set_source(None)
        self.recipe.set_expanded(False)
        self.password.reset()
        self.field_reveal.cancel()
        self.fields.setRowCount(0)
        self.key_source.clear()
        self.entropy_summary.clear()
        self.copy_note.set_source(None)
        self.copy_note.setEnabled(False)
        self.note_header.hide()
        self.note.clear()
        self.note.hide()
        for label in (self.title, self.path, self.login, *self.pills):
            label.display("")
