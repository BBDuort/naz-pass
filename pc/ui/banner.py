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
        self.clip = None
        if clear_clipboard is not None:
            self.build_countdown(layout, clear_clipboard)
        self.clear()

    def build_countdown(self, layout, clear_clipboard):
        self.clip = QWidget()
        controls = QHBoxLayout(self.clip)
        controls.setContentsMargins(*TOKENS["no_margins"])
        controls.addWidget(QLabel("Clipboard clears in"))
        self.seconds = QLabel()
        self.seconds.setProperty("badge", True)
        self.seconds.setProperty("mono", True)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Time until clipboard clears")
        self.animation = QPropertyAnimation(self.progress, b"value", self)
        self.set_timeout(CLIPBOARD_TIMEOUT_MS)
        self.animation.setEndValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(*CLIPBOARD_PROGRESS_SIZE)
        controls.addWidget(self.seconds)
        controls.addWidget(self.progress)
        self.clear_button = add_button(controls, "Clear clipboard", clear_clipboard)
        self.hide_countdown = QTimer(self)
        self.hide_countdown.setSingleShot(True)
        self.hide_countdown.timeout.connect(lambda: self.countdown(None))
        layout.addWidget(self.clip)
        self.clip.hide()

    def notify(self, message, severity="info"):
        self.badge.setText(severity.title())
        self.badge.setProperty("severity", severity)
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.badge.setVisible(bool(message))
        self.message.setText(message)
        self.sync_visibility()

    def sync_visibility(self):
        self.setVisible(bool(self.message.text()) or (self.clip is not None and not self.clip.isHidden()))

    def clear(self):
        self.notify("")

    def set_timeout(self, milliseconds):
        self.animation.stop()
        self.progress.setRange(0, milliseconds)
        self.animation.setDuration(milliseconds)
        self.animation.setStartValue(milliseconds)

    def countdown(self, milliseconds):
        if self.clip is None:
            return
        self.hide_countdown.stop()
        self.clip.setVisible(milliseconds is not None)
        if milliseconds is None:
            self.animation.stop()
        else:
            seconds = (milliseconds + MILLISECONDS_PER_SECOND - 1) // MILLISECONDS_PER_SECOND
            self.seconds.setText(f"{seconds}s")
            self.seconds.setAccessibleName(f"Clipboard clears in {seconds}s")
            if milliseconds and self.animation.state() != QAbstractAnimation.State.Running:
                self.animation.start()
            self.animation.setCurrentTime(self.animation.duration() - milliseconds)
            self.clear_button.setVisible(milliseconds > 0)
            if milliseconds == 0:
                self.animation.stop()
                self.progress.setValue(0)
                self.hide_countdown.start(TOKENS["expiry_hold_ms"])
        self.sync_visibility()
