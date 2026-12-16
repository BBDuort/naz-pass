from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QLineEdit

from .motion import Tween
from .theme import TOKENS, theme_colors
from .tree_icons import STROKE
from .widgets import MAX_TEXT_LENGTH


class ClearButton(QAbstractButton):
    def __init__(self, field):
        super().__init__(field)
        self.setAccessibleName("Clear search")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fraction = 0.0
        self.fade = Tween(self, TOKENS["clear_ms"], self.frame)
        self.hide()
        field.textChanged.connect(self.sync)
        self.clicked.connect(field.clear)
        self.clicked.connect(lambda: field.setFocus())

    def sync(self, text):
        visible = bool(text)
        if visible == self.isEnabled() and (self.fraction or self.fade.running):
            return
        self.setEnabled(visible)
        if visible:
            self.show()
        self.fade.play(self.fraction, float(visible))

    def frame(self, fraction):
        self.fraction = fraction
        if not fraction and not self.isEnabled():
            self.hide()
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setOpacity(self.fraction)
            painter.translate(self.width() / 2, self.height() / 2)
            scale = TOKENS["clear_scale"] + (1 - TOKENS["clear_scale"]) * self.fraction
            painter.scale(scale, scale)
            pen = QPen(QColor(theme_colors()["accent" if self.underMouse() else "text_muted"]), STROKE)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            half = TOKENS["clear_half"]
            for y in (-half, half):
                painter.drawLine(QPointF(-half, y), QPointF(half, -y))


class SearchField(QLineEdit):
    def __init__(self, placeholder):
        super().__init__()
        self.setMaxLength(MAX_TEXT_LENGTH)
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(placeholder)
        self.setTextMargins(0, 0, TOKENS["clear_size"], 0)
        self.clear_button = ClearButton(self)

    def clear(self):
        super().clear()
        self.clear_button.sync(self.text())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        size = TOKENS["clear_size"]
        self.clear_button.setGeometry(self.width() - size - TOKENS["ring_gap"], 0, size, self.height())
