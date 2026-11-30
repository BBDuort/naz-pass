"""Inline notifications with an independent clipboard expiry indicator."""

from PyQt6.QtCore import QAbstractAnimation, QPropertyAnimation, QTimer, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QWidget

from .theme import TOKENS
from .widgets import CLIPBOARD_TIMEOUT_MS, MILLISECONDS_PER_SECOND, add_button


CLIPBOARD_PROGRESS_SIZE = (60, 7)


class NotificationBanner(QFrame):
    def __init__(self, clear_clipboard=None):
        super().__init__()
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*TOKENS["banner_margins"])
        self.badge = QLabel()
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.badge)
        layout.addWidget(self.message, 1)
        self.clip = QWidget()
        controls = QHBoxLayout(self.clip)
        controls.setContentsMargins(*TOKENS["no_margins"])
        self.seconds = QLabel()
        self.seconds.setProperty("badge", True)
        self.seconds.setProperty("mono", True)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Time until clipboard clears")
        self.progress.setRange(0, CLIPBOARD_TIMEOUT_MS)
        self.animation = QPropertyAnimation(self.progress, b"value", self)
        self.animation.setDuration(CLIPBOARD_TIMEOUT_MS)
        self.animation.setStartValue(CLIPBOARD_TIMEOUT_MS)
        self.animation.setEndValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(*CLIPBOARD_PROGRESS_SIZE)
        controls.addWidget(self.seconds)
        controls.addWidget(self.progress)
        self.clear_button = add_button(controls, "Clear Now", clear_clipboard) if clear_clipboard else None
        self.hide_countdown = QTimer(self)
        self.hide_countdown.setSingleShot(True)
        self.hide_countdown.timeout.connect(lambda: self.countdown(None))
        layout.addWidget(self.clip)
        self.clip.hide()
        self.clear()

    def notify(self, message, severity="info"):
        self.badge.setText(severity.title())
        self.badge.setProperty("severity", severity)
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.badge.setVisible(bool(message))
        self.message.setText(message)
        self.sync_visibility()

    def sync_visibility(self):
        self.setVisible(bool(self.message.text()) or self.clip.isVisible())
        # A countdown can begin before its containing screen is shown.
        if self.isHidden() and not self.clip.isHidden():
            self.show()

    def clear(self):
        self.notify("")

    def countdown(self, milliseconds):
        self.hide_countdown.stop()
        self.clip.setVisible(milliseconds is not None)
        if milliseconds is None:
            self.animation.stop()
        else:
            seconds = (milliseconds + MILLISECONDS_PER_SECOND - 1) // MILLISECONDS_PER_SECOND
            self.seconds.setText(f"{seconds}s")
            if milliseconds and self.animation.state() != QAbstractAnimation.State.Running:
                self.animation.start()
            self.animation.setCurrentTime(CLIPBOARD_TIMEOUT_MS - milliseconds)
            if self.clear_button:
                self.clear_button.setVisible(milliseconds > 0)
            if milliseconds == 0:
                self.progress.setValue(0)
                self.hide_countdown.start(TOKENS["expiry_hold_ms"])
        self.sync_visibility()
