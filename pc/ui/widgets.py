"""Shared controls, dialogs and desktop styling."""

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QFileDialog, QGraphicsOpacityEffect, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QStackedWidget, QWidget,
)

from .theme import TOKENS


APP_NAME = "NazPass"
FILE_FILTER = "All Files (*)"
PRIVATE_DIALOG = QFileDialog.Option.DontUseNativeDialog
MAX_TEXT_LENGTH = 2_147_483_647
CLIPBOARD_TIMEOUT_MS = 20_000
IDLE_LOCK_MS = 5 * 60 * 1000
CLIPBOARD_TICK_MS = 100
CLIPBOARD_RETRY_MS = 200
FIELD_HEADERS = ("Field Name", "Value")


def make_line_edit(text="", *, placeholder="", mono=False):
    entry = QLineEdit()
    entry.setMaxLength(MAX_TEXT_LENGTH)
    entry.setText(text)
    entry.setPlaceholderText(placeholder)
    entry.setProperty("mono", mono)
    return entry


class FadeStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.animation = QPropertyAnimation(self)
        self.animation.setPropertyName(b"opacity")
        self.animation.setDuration(TOKENS["fade_ms"])
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.finished.connect(self.clear_effect)
        self.currentChanged.connect(self.fade_in)

    def clear_effect(self):
        self.animation.stop()
        effect = self.animation.targetObject()
        if effect is not None:
            self.animation.setTargetObject(None)
            effect.parent().setGraphicsEffect(None)

    def fade_in(self):
        self.clear_effect()
        page = self.currentWidget()
        if page is None or not self.isVisible():
            return
        # Qt cannot paint nested opacity effects reliably during overlapping fades.
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, FadeStack):
                parent.clear_effect()
            parent = parent.parentWidget()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        self.animation.setTargetObject(effect)
        self.animation.start()


def add_button(layout, text, action):
    button = QPushButton(text)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


def confirm(parent, title, text):
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle(title)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(text)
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
    def __init__(self, copy):
        super().__init__(copy)
        self.setMaxLength(MAX_TEXT_LENGTH)

    def copyable_text(self):
        return self.selectedText() if self.echoMode() == QLineEdit.EchoMode.Normal else ""

    def delete_selection(self):
        self.insert("")


class AccountNoteEdit(_PrivateClipboard, QPlainTextEdit):
    def __init__(self, copy, *, readonly=False):
        super().__init__(copy)
        self.setAccessibleName("Account note")
        self.setReadOnly(readonly)
        self.setMaximumHeight(76)
        if not readonly:
            self.setPlaceholderText("Optional notes, Key 2 reminders, or recovery info...")

    def copyable_text(self):
        return self.textCursor().selection().toPlainText()

    def delete_selection(self):
        self.textCursor().removeSelectedText()

    def isUndoAvailable(self):
        return self.document().isUndoAvailable()

    def isRedoAvailable(self):
        return self.document().isRedoAvailable()


class SecretField(QWidget):
    def __init__(self, *, readonly=False, copy=None):
        super().__init__()
        self.entry = PrivateLineEdit(copy) if copy else make_line_edit()
        self.entry.setProperty("mono", True)
        self.entry.setReadOnly(readonly)
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFocusProxy(self.entry)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.entry, 1)
        self.reveal = add_button(layout, "Show", self.toggle)

    def toggle(self):
        visible = self.entry.echoMode() == QLineEdit.EchoMode.Password
        self.entry.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.reveal.setText("Hide" if visible else "Show")

    def reset(self):
        self.entry.setText("")
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.reveal.setText("Show")
