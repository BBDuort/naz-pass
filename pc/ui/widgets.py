import re

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QKeySequence, QPainter, QPalette, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QStyle, QStyleOptionComboBox, QStyleOptionSpinBox, QVBoxLayout, QWidget,
)

from . import engine
from .reveal import RevealAnimation
from .reveal_widgets import LabelReveal, LineReveal, paint_note_reveal
from .theme import TOKENS
from .transitions import remaining_page_fade


APP_NAME = "NazPass"
APP_VERSION = "3.1.0"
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
CHEVRON_HALF_WIDTH = 3
CHEVRON_HALF_HEIGHT = 2
CHEVRON_STROKE_WIDTH = 1.5
EXPLORER_SPLITTER_STRETCH = (1, 2)


def size_explorer_splitter(splitter, sizes):
    for index, stretch in enumerate(EXPLORER_SPLITTER_STRETCH):
        splitter.setStretchFactor(index, stretch)
    splitter.setSizes(sizes)


def make_line_edit(text="", *, placeholder="", mono=False):
    entry = QLineEdit()
    entry.setMaxLength(MAX_TEXT_LENGTH)
    entry.setText(text)
    entry.setPlaceholderText(placeholder)
    entry.setProperty("mono", mono)
    return entry


def add_button(layout, text, action):
    button = QPushButton(text)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


def _draw_chevron(painter, rect, color, *, up=False):
    center = QRectF(rect).center()
    rise = -CHEVRON_HALF_HEIGHT if up else CHEVRON_HALF_HEIGHT
    pen = QPen(color, CHEVRON_STROKE_WIDTH)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(pen)
    painter.drawPolyline(QPolygonF([
        center + QPointF(-CHEVRON_HALF_WIDTH, -rise), center + QPointF(0, rise),
        center + QPointF(CHEVRON_HALF_WIDTH, -rise),
    ]))


class DisclosureButton(QPushButton):
    def __init__(self, title):
        super().__init__(title.replace("&", "&&"))
        self.setAccessibleName(title)
        self.setCheckable(True)

    def paintEvent(self, event):
        super().paintEvent(event)
        rect = self.rect()
        rect.setLeft(rect.right() - TOKENS["disclosure_arrow_width"])
        with QPainter(self) as painter:
            _draw_chevron(painter, rect, self.palette().color(QPalette.ColorRole.ButtonText), up=self.isChecked())


class CollapsibleSection(QWidget):
    def __init__(self, title):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["form_spacing"])
        self.toggle = DisclosureButton(title)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(*TOKENS["form_margins"])
        self.content.setSpacing(TOKENS["form_spacing"])
        layout.addWidget(self.toggle)
        layout.addWidget(self.body)
        self.body.hide()
        self.toggle.toggled.connect(self.body.setVisible)

    def set_expanded(self, expanded):
        self.toggle.setChecked(expanded)


class StyledComboBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, self,
        )
        painter = QPainter(self)
        _draw_chevron(painter, rect, option.palette.color(QPalette.ColorRole.Text))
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
            _draw_chevron(painter, rect, option.palette.color(group, QPalette.ColorRole.Text), up=up)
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


PARAGRAPH_SEPARATOR = "\u2029"
QT_PARAGRAPH = re.compile(r"\r\n|[\r\n\u2029]")
BMP_MAX = 0xFFFF
UTF16_UNIT_BYTES = 2
UTF16_SUPPLEMENTARY_UNITS = 2


class PrivateNoteEdit(_PrivateClipboard, QPlainTextEdit):
    def __init__(self, copy):
        super().__init__(copy)
        self._vault_text = ""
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

    def _keep_original_text(self, position, removed, added):
        if self._loading_text:
            return
        original = self._vault_text
        units = 0
        start = end = 0
        edit_end = position + removed
        while end < len(original) and units < edit_end:
            paragraph = QT_PARAGRAPH.match(original, end)
            units += 1 if ord(original[end]) <= BMP_MAX else UTF16_SUPPLEMENTARY_UNITS
            end = paragraph.end() if paragraph else end + 1
            if units <= position:
                start = end
        raw = self.document().toRawText().encode("utf-16-le")
        inserted = raw[position * UTF16_UNIT_BYTES:(position + added) * UTF16_UNIT_BYTES].decode("utf-16-le")
        self._vault_text = original[:start] + inserted.replace(PARAGRAPH_SEPARATOR, "\n") + original[end:]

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
    def __init__(self, *, copy, readonly=False, can_copy=None):
        super().__init__()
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
        if visible:
            self.entry.scramble.play(delay=remaining_page_fade(self.entry))

    def conceal(self):
        self.entry.scramble.cancel()
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.reveal.setText("Show")

    def reset(self):
        self.conceal()
        self.entry.setText("")
