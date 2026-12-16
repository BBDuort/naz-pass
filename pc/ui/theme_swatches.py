from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QSizePolicy

from .motion import Tween
from .theme import TOKENS, theme_colors


PREVIEW = ("background", "surface", "accent")
PITCH = TOKENS["dot_size"] + TOKENS["dot_spacing"]
PREVIEW_SIZE = QSize(PITCH * len(PREVIEW), PITCH)


def preview_icon(colors, scale):
    pixmap = QPixmap(PREVIEW_SIZE * scale)
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(colors["border"]), TOKENS["border_width"]))
        radius = TOKENS["dot_size"] / 2
        for index, key in enumerate(PREVIEW):
            painter.setBrush(QColor(colors[key]))
            painter.drawEllipse(QPointF(index * PITCH + PITCH / 2, PITCH / 2), radius, radius)
    return QIcon(pixmap)


class Swatch(QAbstractButton):
    def __init__(self, token):
        super().__init__()
        self.token = token
        self.setAccessibleName(token)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        size = TOKENS["swatch_size"]
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(size)
        self.setFixedHeight(size + TOKENS["swatch_label_height"])
        self.color = None
        self.scale = 1.0
        self.active = False
        self.pop = Tween(self, TOKENS["swatch_ms"], self.resize_dot)
        self.tint = Tween(self, TOKENS["theme_ms"], self.recolor)
        self.pressed.connect(self.animate)
        self.released.connect(self.animate)

    def set_color(self, value):
        self.setToolTip(f"{self.token} · {value}")
        target = QColor(value)
        self.tint.play(self.color or target, target)

    def recolor(self, color):
        self.color = color
        self.update()

    def resize_dot(self, scale):
        self.scale = scale
        self.update()

    def animate(self):
        raised = self.underMouse() or self.isDown()
        self.pop.play(self.scale, TOKENS["swatch_pop"] if raised else 1.0)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.animate()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.animate()

    def paintEvent(self, event):
        colors = theme_colors()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            font = painter.font()
            font.setPixelSize(TOKENS["swatch_font_size"])
            painter.setFont(font)
            painter.setPen(QColor(colors["text_muted"]))
            bounds = QRectF(0, TOKENS["swatch_size"], self.width(), TOKENS["swatch_label_height"])
            painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, self.token)
            painter.translate(self.width() / 2, TOKENS["swatch_size"] / 2)
            radius = TOKENS["swatch_radius"] * self.scale
            if self.isDown() or self.hasFocus() or self.active or self.underMouse():
                outer = radius + TOKENS["ring_gap"]
                painter.setPen(QPen(QColor(colors["accent"]), TOKENS["ring_width"]))
                painter.drawEllipse(QPointF(), outer, outer)
            painter.setPen(QPen(QColor(colors["border"]), TOKENS["border_width"]))
            painter.setBrush(self.color)
            painter.drawEllipse(QPointF(), radius, radius)
