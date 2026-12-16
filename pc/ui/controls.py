from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QCheckBox, QLabel, QWidget

from .motion import Tween, UNLIMITED_LOOPS
from .reveal import blend_color
from .theme import TOKENS, theme_colors


TOGGLE_WIDTH = 38
TOGGLE_HEIGHT = 22
TRACK_INSET = 2
THUMB_INSET = 3
MIXED_POSITION = 0.5
GAUGE_SCALE_BITS = 128
GAUGE_BANDS = ((32, "danger"), (64, "warning"), (96, "accent"))
STATUS_COLORS = {"saved": "success", "saving": "accent", "pending": "warning"}
STATUS_TINT = 0.10
STATUS_PULSE = 0.16


class ToggleSwitch(QCheckBox):
    def __init__(self, text=""):
        super().__init__(text)
        self.position = 0.0
        self.slide = Tween(self, TOKENS["toggle_ms"], self.place)
        self.checkStateChanged.connect(self.change_state)

    def change_state(self, state):
        target = MIXED_POSITION if state == Qt.CheckState.PartiallyChecked else float(self.isChecked())
        self.slide.play(self.position, target)

    def place(self, position):
        self.position = position
        self.update()

    def sizeHint(self):
        size = super().sizeHint()
        size.setWidth(TOGGLE_WIDTH + TOKENS["checkbox_spacing"] + self.fontMetrics().horizontalAdvance(self.text()))
        size.setHeight(max(size.height(), TOGGLE_HEIGHT))
        return size

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, event):
        colors = theme_colors()
        enabled = self.isEnabled()
        edge = colors["accent" if self.hasFocus() or self.underMouse() else "edge"]
        off = QColor(colors["background" if enabled else "surface_alt"])
        on = QColor(colors["accent" if enabled else "disabled_mark"])
        ink = QColor(colors["accent_text" if enabled else "text"])
        idle = QColor(colors["text_muted" if enabled else "disabled_text"])
        outset = TRACK_INSET
        track = QRectF(0, (self.height() - TOGGLE_HEIGHT) / 2, TOGGLE_WIDTH, TOGGLE_HEIGHT)
        track.adjust(outset, outset, -outset, -outset)
        radius = track.height() / 2
        center = QPointF(track.left() + radius + self.position * (track.width() - track.height()), track.center().y())
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.hasFocus():
                painter.setPen(QPen(QColor(edge), TOKENS["border_width"]))
                painter.drawRoundedRect(track.adjusted(-outset, -outset, outset, outset), radius, radius)
            painter.setPen(QPen(QColor(edge if enabled else colors["border"]), TOKENS["border_width"]))
            painter.setBrush(blend_color(off, on, self.position))
            painter.drawRoundedRect(track, radius, radius)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blend_color(idle, ink, min(1.0, self.position / MIXED_POSITION)))
            painter.drawEllipse(center, radius - THUMB_INSET, radius - THUMB_INSET)
            painter.setPen(self.palette().windowText().color())
            text = self.rect().adjusted(TOGGLE_WIDTH + TOKENS["checkbox_spacing"], 0, 0, 0)
            painter.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class EntropyGauge(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(TOKENS["gauge_height"])
        self.ratio = 0.0
        self.token = "danger"
        self.fill = Tween(self, TOKENS["gauge_ms"], self.place)
        self.tint = Tween(self, TOKENS["gauge_ms"], self.paint_color, self.clear_color)
        self.color = None

    def set_bits(self, bits):
        estimate = max(0.0, bits or 0.0)
        token = next((name for limit, name in GAUGE_BANDS if estimate < limit), "success")
        colors = theme_colors()
        if token != self.token:
            start = self.color or QColor(colors[self.token])
            self.token = token
            self.tint.play(start, QColor(colors[token]))
        self.fill.play(self.ratio, min(1.0, estimate / GAUGE_SCALE_BITS))

    def place(self, value):
        self.ratio = value
        self.update()

    def paint_color(self, color):
        self.color = color
        self.update()

    def clear_color(self):
        self.color = None
        self.update()

    def paintEvent(self, event):
        colors = theme_colors()
        bounds = QRectF(self.rect())
        radius = bounds.height() / 2
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["border"]))
            painter.drawRoundedRect(bounds, radius, radius)
            bounds.setWidth(bounds.width() * self.ratio)
            painter.setBrush(self.color or QColor(colors[self.token]))
            painter.drawRoundedRect(bounds, radius, radius)


class SaveStatus(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("saveStatus")
        self.setFixedSize(TOKENS["status_width"], TOKENS["status_radius"] * 2)
        self.color = None
        self.breath = 0.0
        self.tint = Tween(self, TOKENS["status_ms"], self.paint_color, self.clear_color)
        self.pulse = Tween(self, TOKENS["pulse_ms"], self.breathe, curve=QEasingCurve.Type.InOutSine)
        self.pulse.setLoopCount(UNLIMITED_LOOPS)

    def display(self, status, state):
        if self.text() == status:
            return
        colors = theme_colors()
        previous = self.property("state") or state
        self.setText(status)
        self.setProperty("state", state)
        self.tint.play(self.color or QColor(colors[STATUS_COLORS[previous]]), QColor(colors[STATUS_COLORS[state]]))
        self.update_pulse()

    def update_pulse(self):
        self.pulse.stop()
        self.breath = 0.0
        if self.property("state") == "saving" and self.isVisible():
            self.pulse.play(0.0, 1.0)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.update_pulse()

    def breathe(self, value):
        self.breath = 1 - abs(2 * value - 1)
        self.update()

    def paint_color(self, color):
        self.color = color
        self.update()

    def clear_color(self):
        self.color = None
        self.update()

    def paintEvent(self, event):
        colors = theme_colors()
        token = STATUS_COLORS.get(self.property("state"), "accent")
        ink = self.color or QColor(colors[token])
        fill = blend_color(QColor(colors["surface_alt"]), ink, STATUS_TINT + self.breath * STATUS_PULSE)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(self.rect(), TOKENS["status_radius"], TOKENS["status_radius"])
            painter.setPen(ink)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
