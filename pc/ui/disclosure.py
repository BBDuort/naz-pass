from PyQt6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPalette, QPen, QPolygonF
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QLayout, QVBoxLayout, QWidget, QWIDGETSIZE_MAX

from .buttons import ActionButton
from .motion import Tween
from .reveal import RevealAnimation
from .theme import TOKENS


CHEVRON_TURN = 180
CHEVRON_HALF_WIDTH = 3
CHEVRON_HALF_HEIGHT = 2
CHEVRON_STROKE_WIDTH = 1.5


def draw_chevron(painter, rect, color, *, up=False):
    center = QRectF(rect).center()
    rise = -CHEVRON_HALF_HEIGHT if up else CHEVRON_HALF_HEIGHT
    pen = QPen(color, CHEVRON_STROKE_WIDTH)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(pen)
    painter.drawPolyline(QPolygonF([
        center + QPointF(-CHEVRON_HALF_WIDTH, -rise), center + QPointF(0, rise),
        center + QPointF(CHEVRON_HALF_WIDTH, -rise),
    ]))


class DisclosureButton(ActionButton):
    def __init__(self, title):
        super().__init__(title.replace("&", "&&"))
        self.setAccessibleName(title)
        self.setCheckable(True)
        self.angle = 0.0

    def paintEvent(self, event):
        super().paintEvent(event)
        rect = self.rect()
        rect.setLeft(rect.right() - TOKENS["disclosure_arrow_width"])
        with QPainter(self) as painter:
            center = QRectF(rect).center()
            painter.translate(center)
            painter.rotate(self.angle)
            painter.translate(-center)
            draw_chevron(painter, rect, self.palette().color(QPalette.ColorRole.ButtonText))


class CollapsibleSection(QWidget):
    opened = pyqtSignal()

    def __init__(self, title):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*TOKENS["no_margins"])
        layout.setSpacing(TOKENS["form_spacing"])
        self.toggle = DisclosureButton(title)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(*TOKENS["form_margins"])
        self.content.setSpacing(TOKENS["form_spacing"])
        layout.addWidget(self.toggle)
        layout.addWidget(self.body)
        self.content.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.body.hide()
        self.fraction = 0.0
        self.slide = Tween(self, TOKENS["section_ms"], self.place, self.finish)
        self.toggle.toggled.connect(self.animate)

    def animate(self, expanded):
        if not expanded:
            for reveal in self.body.findChildren(RevealAnimation):
                reveal.cancel()
        if not self.slide.running:
            self.effect = QGraphicsOpacityEffect(self.body)
            self.body.setGraphicsEffect(self.effect)
        self.body.show()
        self.slide.play(self.fraction, float(expanded))

    def place(self, fraction):
        self.fraction = fraction
        self.toggle.angle = CHEVRON_TURN * fraction
        self.toggle.update()
        if self.body.graphicsEffect() is not None:
            self.effect.setOpacity(fraction)
            height = self.body.heightForWidth(self.body.width())
            if height < 0:
                height = self.body.sizeHint().height()
            self.body.setMaximumHeight(round(height * fraction))

    def finish(self):
        self.restore()
        if self.toggle.isChecked() and self.isVisible():
            self.opened.emit()

    def set_expanded(self, expanded):
        self.slide.stop()
        with QSignalBlocker(self.toggle):
            self.toggle.setChecked(expanded)
        self.place(float(expanded))
        self.restore()

    def restore(self):
        self.body.setVisible(self.toggle.isChecked())
        self.body.setMaximumHeight(QWIDGETSIZE_MAX)
        self.body.setGraphicsEffect(None)
        self.effect = None
