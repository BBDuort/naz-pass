from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QPainter, QPalette
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
    QSpinBox, QStyle, QStyleOptionComboBox, QStyleOptionSpinBox, QWidget,
)

from . import engine
from .buttons import ActionButton
from .disclosure import CollapsibleSection, draw_chevron
from .note_separators import PARAGRAPH_SEPARATOR, NoteSeparators
from .reveal import RevealAnimation
from .reveal_widgets import LabelReveal, LineReveal, paint_note_reveal
from .theme import TOKENS
from .transitions import remaining_page_fade


APP_NAME = "NazPass"
APP_VERSION = "4.0.1"
APP_TITLE = f"{APP_NAME} v{APP_VERSION}"
FILE_FILTER = "All Files (*)"
PRIVATE_DIALOG = QFileDialog.Option.DontUseNativeDialog
MAX_TEXT_LENGTH = 2_147_483_647
MILLISECONDS_PER_SECOND = 1000
MILLISECONDS_PER_MINUTE = 60 * MILLISECONDS_PER_SECOND
CLIPBOARD_TIMEOUT_MS = engine.vault_fields.DEFAULT_CLIPBOARD_CLEAR_SECONDS * MILLISECONDS_PER_SECOND
IDLE_LOCK_MS = engine.vault_fields.DEFAULT_IDLE_LOCK_MINUTES * MILLISECONDS_PER_MINUTE
CLIPBOARD_TICK_MS = 100
CLIPBOARD_RETRY_MS = 200
FIELD_HEADERS = ("Field Name", "Value")
ACCOUNT_NOTE_MAX_HEIGHT = 76
EXPLORER_SPLITTER_STRETCH = (1, 2)


def size_explorer_splitter(splitter):
    for index, stretch in enumerate(EXPLORER_SPLITTER_STRETCH):
        splitter.setStretchFactor(index, stretch)
    splitter.setSizes(TOKENS["explorer_sizes"])


def encode_utf8_bytes(text):
    try:
        return bytearray(text, "utf-8")
    except UnicodeEncodeError:
        return None


def valid_utf8(text):
    encoded = encode_utf8_bytes(text)
    if encoded is None:
        return False
    encoded[:] = bytes(len(encoded))
    return True


def make_line_edit(text="", *, placeholder="", mono=False):
    entry = QLineEdit()
    entry.setMaxLength(MAX_TEXT_LENGTH)
    entry.setText(text)
    entry.setPlaceholderText(placeholder)
    entry.setProperty("mono", mono)
    return entry


def editor_row(layout, title):
    row = QHBoxLayout()
    row.setSpacing(TOKENS["workspace_spacing"])
    label = QLabel(title)
    label.setFixedWidth(TOKENS["editor_label_width"])
    row.addWidget(label)
    layout.addLayout(row)
    return row, label


def add_button(layout, text, action):
    button = ActionButton(text)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


class StyledComboBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, self,
        )
        painter = QPainter(self)
        draw_chevron(painter, rect, option.palette.color(QPalette.ColorRole.Text))
        painter.end()


class StyledSpinBox(QSpinBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionSpinBox()
        self.initStyleOption(option)
        painter = QPainter(self)
        for up, control, step in (
            (True, QStyle.SubControl.SC_SpinBoxUp, self.StepEnabledFlag.StepUpEnabled),
            (False, QStyle.SubControl.SC_SpinBoxDown, self.StepEnabledFlag.StepDownEnabled),
        ):
            rect = self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, option, control, self)
            group = QPalette.ColorGroup.Disabled
            if self.isEnabled() and option.stepEnabled & step:
                group = QPalette.ColorGroup.Active
            draw_chevron(painter, rect, option.palette.color(group, QPalette.ColorRole.Text), up=up)
        painter.end()


def confirm(parent, title, text, *, reveal_target=None):
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle(title)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(text)
    if reveal_target:
        dialog.setInformativeText(reveal_target)
        for label in dialog.findChildren(QLabel):
            if label.text() == reveal_target:
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.scramble = LabelReveal(label)
                label.scramble.play()
                break
    dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    dialog.setDefaultButton(QMessageBox.StandardButton.No)
    return dialog.exec() == QMessageBox.StandardButton.Yes


class _PrivateClipboard:
    def __init__(self, copy):
        super().__init__()
        self.copy_value = copy

    def copy_selection(self, cut=False):
        selection = self.copyable_text()
        if selection and self.copy_value(selection) and cut and not self.isReadOnly():
            self.delete_selection()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection()
        elif event.matches(QKeySequence.StandardKey.Cut):
            self.copy_selection(cut=True)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        selected = bool(self.copyable_text())
        if not self.isReadOnly():
            menu.addAction("Undo", self.undo).setEnabled(self.isUndoAvailable())
            menu.addAction("Redo", self.redo).setEnabled(self.isRedoAvailable())
            menu.addAction("Cut", lambda: self.copy_selection(cut=True)).setEnabled(selected)
            menu.addAction("Paste", self.paste)
        menu.addAction("Copy selection", self.copy_selection).setEnabled(selected)
        menu.addAction("Select all", self.selectAll)
        menu.exec(event.globalPos())
        menu.deleteLater()


class PrivateLineEdit(_PrivateClipboard, QLineEdit):
    def __init__(self, copy, *, can_copy=None):
        super().__init__(copy)
        self.can_copy = can_copy
        self.setMaxLength(MAX_TEXT_LENGTH)

    def copyable_text(self):
        if self.echoMode() != QLineEdit.EchoMode.Normal or (self.can_copy is not None and not self.can_copy()):
            return ""
        return self.selectedText()

    def delete_selection(self):
        self.insert("")


class PrivateNoteEdit(_PrivateClipboard, QPlainTextEdit):
    def __init__(self, copy):
        super().__init__(copy)
        self._vault_text = ""
        self.separators = NoteSeparators(self.document())
        self._loading_text = False
        self.scramble = RevealAnimation(self, surface=self.viewport(), editable=True)
        self.textChanged.connect(self.scramble.cancel)
        self.document().contentsChange.connect(self._keep_original_text)

    def setPlainText(self, value):
        self.scramble.cancel()
        self._vault_text = value
        self._loading_text = True
        try:
            super().setPlainText(value)
            self.document().clearUndoRedoStacks()
            self.separators.reset(self._vault_text)
        finally:
            self._loading_text = False

    def clear(self):
        self.setPlainText("")

    def vault_text(self):
        return self._vault_text

    def start_reveal(self):
        self.scramble.play(self.document().toRawText(), delay=remaining_page_fade(self))

    def paintEvent(self, event):
        if self.scramble.active:
            paint_note_reveal(self, event)
        else:
            super().paintEvent(event)

    def _keep_original_text(self, position, _removed, added):
        if not self._loading_text:
            self._vault_text = self.separators.apply(position, added)

    def copyable_text(self):
        return self.textCursor().selectedText().replace(PARAGRAPH_SEPARATOR, "\n")

    def delete_selection(self):
        self.textCursor().removeSelectedText()

    def isUndoAvailable(self):
        return self.document().isUndoAvailable()

    def isRedoAvailable(self):
        return self.document().isRedoAvailable()


class AccountNoteEdit(PrivateNoteEdit):
    def __init__(self, copy, *, readonly=False):
        super().__init__(copy)
        self.setAccessibleName("Account note")
        self.setReadOnly(readonly)
        self.setMaximumHeight(ACCOUNT_NOTE_MAX_HEIGHT)
        if not readonly:
            self.setPlaceholderText("Optional notes, Key 2 reminders, or recovery info...")

class SecretField(QWidget):
    def __init__(self, *, copy, readonly=False, can_copy=None, animate=True):
        super().__init__()
        self.animate = animate
        self.entry = PrivateLineEdit(copy, can_copy=can_copy)
        self.entry.scramble = LineReveal(self.entry)
        self.entry.setProperty("mono", True)
        self.entry.setReadOnly(readonly)
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFocusProxy(self.entry)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.addWidget(self.entry, 1)
        self.reveal = add_button(layout, "Show", self.toggle)

    def toggle(self):
        visible = self.entry.echoMode() == QLineEdit.EchoMode.Password
        self.entry.scramble.cancel()
        self.entry.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.reveal.setText("Hide" if visible else "Show")
        if visible and self.animate:
            self.entry.scramble.play(delay=remaining_page_fade(self.entry))

    def conceal(self):
        self.entry.scramble.cancel()
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.reveal.setText("Show")

    def reset(self):
        self.conceal()
        self.entry.setText("")
