from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QPushButton, QStyle, QStyleOptionButton

from .motion import MotionTimer, Tween
from .theme import TOKENS, theme_colors


HOVER_TINT = 0.12
PRESS_TINT = 0.18
PRESS_OFFSET = 1
COPY = "Copy"
COPIED = "Copied"
CHECK_WIDTH = 12
CHECK_GAP = 5
CHECK_STROKE = 1.8
CHECK_POINTS = ((0, 0), (4, 4), (11, -4))
SUCCESS_TINT = 0.15
SUCCESS_PULSE = 0.25
COPY_PADDING = 14


class ActionButton(QPushButton):
    def __init__(self, title):
        super().__init__(title)
        self.hover = self.press = 0.0
        self.highlight = self.depress = None
        self.pressed.connect(lambda: self.animate_press(1.0))
        self.released.connect(lambda: self.animate_press(0.0))

    def animate_press(self, target):
        if self.depress is None:
            self.depress = Tween(self, TOKENS["press_ms"], self.set_press)
        self.depress.play(self.press, target)

    def set_press(self, value):
        self.press = value
        self.update()

    def set_hover(self, value):
        self.hover = value
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.highlight is None:
            self.highlight = Tween(self, TOKENS["hover_ms"], self.set_hover)
        self.highlight.play(self.hover, 1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if self.highlight is not None:
            self.highlight.play(self.hover, 0.0)

    def hideEvent(self, event):
        self.hover = self.press = 0.0
        super().hideEvent(event)

    def tint(self, painter, token, alpha):
        painter.save()
        painter.setOpacity(alpha)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme_colors()[token]))
        radius = TOKENS["control_radius"]
        painter.drawRoundedRect(self.rect(), radius, radius)
        painter.restore()

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        if self.isEnabled() and self.press:
            option.rect.translate(0, round(self.press * PRESS_OFFSET))
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.draw_button(painter, option)
            if self.isEnabled() and (self.hover or self.press):
                token = "accent_text" if self.property("primary") else "accent"
                self.tint(painter, token, self.hover * HOVER_TINT + self.press * PRESS_TINT)

    def draw_button(self, painter, option):
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)


class CopyButton(ActionButton):
    def __init__(self, action, name, *, label=COPY, result=COPIED):
        super().__init__(label)
        self.label = label
        self.result = result
        self.setAccessibleName(name)
        self.action = action
        self.fraction = 0.0
        self.morph = self.hold = None
        self.clicked.connect(self.perform_copy)

    def build_feedback(self):
        self.morph = Tween(self, TOKENS["copy_ms"], self.set_fraction)
        self.hold = MotionTimer(self)
        self.hold.setInterval(TOKENS["copy_hold_ms"])
        self.hold.timeout.connect(self.revert)

    def sizeHint(self):
        size = super().sizeHint()
        width = max(self.fontMetrics().horizontalAdvance(self.label),
                    self.fontMetrics().horizontalAdvance(self.result) + CHECK_WIDTH + CHECK_GAP) + COPY_PADDING
        size.setWidth(width)
        return size

    def perform_copy(self):
        if self.action() and self.isVisible():
            if self.morph is None:
                self.build_feedback()
            self.setText(self.result)
            self.morph.play(self.fraction, 1.0)
            self.hold.start()
        else:
            self.reset()

    def revert(self):
        self.setText(self.label)
        self.morph.play(self.fraction, 0.0)

    def reset(self):
        if self.morph is None:
            return
        self.hold.stop()
        self.morph.stop()
        self.setText(self.label)
        self.set_fraction(0.0)

    def hideEvent(self, event):
        self.reset()
        super().hideEvent(event)

    def set_fraction(self, value):
        self.fraction = value
        self.update()

    def draw_button(self, painter, option):
        option.text = ""
        super().draw_button(painter, option)
        bounds = QRectF(option.rect)
        progress = self.fraction
        painter.setOpacity(1 - progress)
        painter.setPen(option.palette.buttonText().color())
        painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, self.label)
        if not progress:
            return
        pulse = progress * (1 - progress)
        self.tint(painter, "success", SUCCESS_TINT * progress + SUCCESS_PULSE * pulse)
        painter.setOpacity(progress)
        ink = QColor(theme_colors()["accent_text" if self.property("primary") else "success"])
        painter.setPen(ink)
        space = CHECK_WIDTH + CHECK_GAP
        painter.drawText(bounds.adjusted(space, 0, 0, 0), Qt.AlignmentFlag.AlignCenter, self.result)
        left = bounds.center().x() - (space + self.fontMetrics().horizontalAdvance(self.result)) / 2
        origin = QPointF(left, bounds.center().y())
        path = QPainterPath(origin + QPointF(*CHECK_POINTS[0]))
        for point in CHECK_POINTS[1:]:
            path.lineTo(origin + QPointF(*point))
        pen = QPen(ink, CHECK_STROKE)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        length = path.length() / CHECK_STROKE
        pen.setDashPattern([length * progress, length])
        painter.setPen(pen)
        painter.drawPath(path)
