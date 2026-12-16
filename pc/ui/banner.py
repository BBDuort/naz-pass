from PyQt6.QtCore import QAbstractAnimation, QPropertyAnimation, QRectF, QTimer, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QWidget

from .motion import OffsetEffect, Tween
from .theme import TOKENS, theme_colors
from .widgets import CLIPBOARD_TIMEOUT_MS, MILLISECONDS_PER_SECOND, add_button


CLIPBOARD_PROGRESS_SIZE = (60, 7)


class CountdownBar(QProgressBar):
    def paintEvent(self, event):
        colors = theme_colors()
        rect = QRectF(self.rect())
        radius = rect.height() / 2
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["border"]))
            painter.drawRoundedRect(rect, radius, radius)
            rect.setWidth(rect.width() * max(0, self.value()) / self.maximum())
            painter.setBrush(QColor(colors["accent"]))
            painter.drawRoundedRect(rect, radius, radius)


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
        self.has_message = False
        self.fraction = 0.0
        self.slide = Tween(self, TOKENS["banner_ms"], self.place, self.finish)
        self.reset()

    def build_countdown(self, layout, clear_clipboard):
        self.clip = QWidget()
        controls = QHBoxLayout(self.clip)
        controls.setContentsMargins(*TOKENS["no_margins"])
        controls.addWidget(QLabel("Clipboard clears in"))
        self.seconds = QLabel()
        self.seconds.setProperty("badge", True)
        self.seconds.setProperty("mono", True)
        self.progress = CountdownBar()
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

    def notify(self, message, severity="info", *, animate=True):
        self.has_message = bool(message)
        if not message and not self.has_countdown():
            self.sync_visibility(False, animate)
            return
        self.badge.setText(severity.title())
        self.badge.setProperty("severity", severity)
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.badge.setVisible(bool(message))
        self.message.setText(message)
        self.sync_visibility(True, animate)

    def has_countdown(self):
        return self.clip is not None and not self.clip.isHidden()

    def sync_visibility(self, visible, animate=True):
        if self.slide.running and self.slide.endValue() == float(visible):
            return
        if visible == (not self.isHidden()) and not self.slide.running:
            return
        if visible:
            self.show()
        if not self.slide.running:
            self.effect = OffsetEffect(self)
        self.slide.play(self.fraction, float(visible), animate=animate)

    def place(self, fraction):
        self.fraction = fraction
        self.effect.setOpacity(fraction)
        self.effect.position(0, TOKENS["banner_offset"] * (1 - fraction))

    def finish(self):
        self.setGraphicsEffect(None)
        self.effect = None
        if not self.fraction:
            self.has_message = False
            self.message.clear()
            self.badge.hide()
            self.hide()

    def reset(self):
        self.has_message = False
        self.slide.stop()
        if self.clip is not None:
            self.animation.stop()
            self.hide_countdown.stop()
            self.clip.hide()
        self.fraction = 0.0
        self.finish()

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
        self.sync_visibility(self.has_message or self.has_countdown())
