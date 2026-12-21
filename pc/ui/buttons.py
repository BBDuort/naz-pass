from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSlot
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
EDITOR_PASSWORD_SOURCE = ("editor", "password")
THEME_JSON_SOURCE = ("theme", "json")


def account_password_source(account_id):
    return ("account", account_id, "password")


def account_username_source(account_id):
    return ("account", account_id, "username")


def account_field_source(account_id, index):
    return ("account", account_id, "field", index)


def account_note_source(account_id):
    return ("account", account_id, "note")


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
    def __init__(self, action, name, *, label=COPY, result=COPIED, source=None, clipboard=None):
        super().__init__(label)
        self.label = label
        self.result = result
        self.setAccessibleName(name)
        self.action = action
        self.source = source
        self.clipboard = clipboard
        self.latched = False
        self.fraction = 0.0
        self.morph = self.hold = None
        self.clicked.connect(self.perform_copy)
        if clipboard is not None:
            clipboard.clipboard_source_changed.connect(self.on_clipboard_source_changed)
            self.sync_clipboard(animate=False)

    def is_persistent(self):
        return self.clipboard is not None and self.source is not None

    def set_source(self, source):
        self.source = source
        if self.clipboard is not None:
            self.sync_clipboard(animate=False)
        else:
            self.reset()

    @pyqtSlot(object)
    def on_clipboard_source_changed(self, _source):
        self.sync_clipboard(animate=True)

    def sync_clipboard(self, *, animate=True):
        if self.clipboard is None:
            return
        active = self.source is not None and self.clipboard.clipboard_source == self.source
        self.latched = active
        if self.hold is not None:
            self.hold.stop()
        if active:
            self.setText(self.result)
            if animate and self.isVisible():
                if self.morph is None:
                    self.build_feedback()
                if self.fraction < 1.0:
                    self.morph.play(self.fraction, 1.0)
            else:
                if self.morph is not None:
                    self.morph.stop()
                self.set_fraction(1.0)
        else:
            self.setText(self.label)
            if animate and self.isVisible() and self.fraction > 0.0:
                if self.morph is None:
                    self.build_feedback()
                self.morph.play(self.fraction, 0.0)
            else:
                if self.morph is not None:
                    self.morph.stop()
                self.set_fraction(0.0)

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
        if self.is_persistent():
            succeeded = bool(self.action())
            if succeeded and self.clipboard.clipboard_source == self.source and self.isVisible():
                if self.morph is None:
                    self.build_feedback()
                self.hold.stop()
                self.latched = True
                self.setText(self.result)
                if self.fraction < 1.0:
                    self.morph.play(self.fraction, 1.0)
            else:
                self.sync_clipboard(animate=succeeded)
            return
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
        self.latched = False
        if self.morph is None:
            self.setText(self.label)
            return
        self.hold.stop()
        self.morph.stop()
        self.setText(self.label)
        self.set_fraction(0.0)

    def showEvent(self, event):
        super().showEvent(event)
        if self.clipboard is not None:
            self.sync_clipboard(animate=False)

    def hideEvent(self, event):
        if self.is_persistent():
            self.sync_clipboard(animate=False)
        else:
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
