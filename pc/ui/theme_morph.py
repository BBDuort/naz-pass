from PyQt6.QtCore import QEvent, QPoint, QRect, Qt
from PyQt6.QtGui import QPainter, QPixmap, QRegion
from PyQt6.QtWidgets import QWidget

from .motion import Tween
from .theme import TOKENS


class ThemeMorph(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.fade = Tween(self, TOKENS["theme_ms"], self.paint_fraction, self.clear)
        window.installEventFilter(self)
        self.clear()

    def capture(self):
        window = self.parentWidget()
        self.fade.stop()
        self.image = window.grab()
        self.setGeometry(window.rect())
        self.raise_()
        self.show()
        self.fade.play(1.0, 0.0)

    def clear(self):
        self.fade.stop()
        self.hide()
        self.image = QPixmap()

    def paint_fraction(self, opacity):
        self.opacity = opacity
        self.update()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Hide):
            self.clear()
        return False

    def paintEvent(self, event):
        with QPainter(self) as painter:
            window = self.parentWidget()
            if window.workspace is None:
                toggle = window.gate.theme_toggle
                icon = QRect(toggle.mapTo(window, QPoint()), toggle.size())
                painter.setClipRegion(QRegion(self.rect()).subtracted(QRegion(icon)))
            painter.setOpacity(self.opacity)
            painter.drawPixmap(self.rect(), self.image)
