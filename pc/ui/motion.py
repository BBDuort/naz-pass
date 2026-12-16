from math import sin, tau

from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QEvent, QPointF, Qt, QTimer, QVariantAnimation
from PyQt6.QtWidgets import QGraphicsOpacityEffect

from .reveal import RevealAnimation


SHAKE_MS = 260
SHAKE_CYCLES = 3
SHAKE_OFFSET = 6
UNLIMITED_LOOPS = -1


class MotionTimer(QTimer):
    def __init__(self, owner):
        super().__init__(owner)
        self.setSingleShot(True)
        owner.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.stop()
        return False


class Tween(QVariantAnimation):
    def __init__(self, owner, duration, frame, finish=None, *, curve=QEasingCurve.Type.OutCubic):
        super().__init__(owner)
        self.setDuration(duration)
        self.setEasingCurve(curve)
        self.frame = frame
        self.finish = finish
        self.valueChanged.connect(frame)
        self.finished.connect(self.complete)
        owner.installEventFilter(self)

    @property
    def running(self):
        return self.state() == QAbstractAnimation.State.Running

    def play(self, start, end, *, animate=True):
        self.stop()
        self.blockSignals(True)
        self.setStartValue(start)
        self.setEndValue(end)
        self.setCurrentTime(0)
        self.blockSignals(False)
        if animate and start != end and self.parent().isVisible():
            self.frame(start)
            self.start()
        else:
            self.frame(end)
            self.complete()

    def complete(self):
        if self.finish:
            self.finish()

    def settle(self):
        if self.running:
            self.stop()
            self.frame(self.endValue())
            self.complete()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.settle()
        return False


class OffsetEffect(QGraphicsOpacityEffect):
    def __init__(self, widget):
        super().__init__(widget)
        self.offset = QPointF()
        self.setOpacity(1.0)
        widget.setGraphicsEffect(self)

    def position(self, x, y):
        self.offset = QPointF(x, y)
        self.update()

    def draw(self, painter):
        if self.opacity() <= 0:
            return
        image, origin = self.sourcePixmap(Qt.CoordinateSystem.LogicalCoordinates)
        painter.save()
        painter.setOpacity(painter.opacity() * self.opacity())
        painter.drawPixmap(QPointF(origin) + self.offset, image)
        painter.restore()


class Shake(Tween):
    def __init__(self, target):
        super().__init__(target, SHAKE_MS, self.move, self.restore, curve=QEasingCurve.Type.Linear)
        self.effect = None

    def trigger(self):
        if self.parent().isVisible():
            if self.effect is None:
                self.effect = OffsetEffect(self.parent())
            self.play(0.0, 1.0)

    def move(self, fraction):
        wave = sin(tau * SHAKE_CYCLES * fraction)
        self.effect.position(SHAKE_OFFSET * wave * (1 - fraction), 0)

    def restore(self):
        self.parent().setGraphicsEffect(None)
        self.effect = None


def stop_motion(root):
    for timer in root.findChildren(MotionTimer):
        timer.stop()
    for reveal in root.findChildren(RevealAnimation):
        reveal.cancel()
    for tween in root.findChildren(Tween):
        tween.settle()
