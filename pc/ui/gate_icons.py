from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton

from . import engine
from .motion import Tween
from .palettes import PRESETS, blend
from .theme import TOKENS, theme_colors
from .tree_icons import ARTBOARD, ICON_SIZE, STROKE


MOON_ANGLE = -35
MOON_RADIUS = 8
SUN_RADIUS = 5
CUT_OFFSET = 5
RAY_START = 8
RAY_END = 11
RAYS = 8
TURN = 360


class GateToggle(QAbstractButton):
    def __init__(self, window):
        super().__init__()
        size = TOKENS["gate_toggle_size"]
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dark = PRESETS[engine.vault_fields.THEME_CARBON]
        self.light = PRESETS[engine.vault_fields.THEME_CLEAN_LIGHT]
        self.fraction = 0.0
        self.morph = Tween(self, TOKENS["theme_ms"], self.frame)
        self.sync(window.gate_theme)
        self.clicked.connect(window.toggle_gate_theme)

    def sync(self, theme, animate=False):
        light = theme == engine.vault_fields.THEME_CLEAN_LIGHT
        label = "Switch to Dark Mode" if light else "Switch to Light Mode"
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.morph.play(self.fraction, float(light), animate=animate)

    def frame(self, fraction):
        self.fraction = fraction
        self.update()

    def paintEvent(self, event):
        colors = theme_colors()
        progress = self.fraction
        with QPainter(self) as painter:
            if self.morph.running:
                colors = {key: blend(self.dark[key], self.light[key], progress)
                          for key in ("text", "accent", "border", "surface", "surface_alt")}
                colors["control_hover"] = colors["surface_alt"]
                colors["edge"] = colors["border"]
                painter.fillRect(self.rect(), QColor(colors["surface"]))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(self.width() / 2, self.height() / 2)
            if self.underMouse() or self.hasFocus() or self.isDown():
                painter.setPen(QColor(colors["accent" if self.hasFocus() else "edge"]))
                painter.setBrush(QColor(colors["control_hover"]))
                edge = self.width() / 2 - TOKENS["border_width"]
                painter.drawEllipse(QPointF(), edge, edge)
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.scale(ICON_SIZE / ARTBOARD, ICON_SIZE / ARTBOARD)
            pen = QPen(QColor(colors["text"]), STROKE)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.rotate(MOON_ANGLE * (1 - progress))
            radius = MOON_RADIUS + (SUN_RADIUS - MOON_RADIUS) * progress
            offset = CUT_OFFSET + (ARTBOARD - CUT_OFFSET) * progress
            disc, cut = QPainterPath(), QPainterPath()
            disc.addEllipse(QPointF(), radius, radius)
            cut.addEllipse(QPointF(offset, 0), MOON_RADIUS, MOON_RADIUS)
            painter.drawPath(disc.subtracted(cut))
            painter.setOpacity(progress)
            for _ in range(RAYS):
                end = RAY_START + (RAY_END - RAY_START) * progress
                painter.drawLine(QPointF(RAY_START, 0), QPointF(end, 0))
                painter.rotate(TURN / RAYS)
