"""Live widget transitions for navigation and theme changes."""

from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QEvent, QPropertyAnimation, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QTabWidget, QWidget

from .theme import TOKENS, apply_theme


class PageFade(QPropertyAnimation):
    def __init__(self, parent):
        super().__init__(parent)
        self.setPropertyName(b"opacity")
        self.setDuration(TOKENS["fade_ms"])
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setStartValue(TOKENS["fade_start_opacity"])
        self.setEndValue(1.0)
        self.finished.connect(self.clear)

    def play(self, page):
        self.clear()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        page.installEventFilter(self)
        self.setTargetObject(effect)
        self.start()

    def clear(self):
        self.stop()
        effect = self.targetObject()
        if effect is not None:
            page = effect.parent()
            self.setTargetObject(None)
            page.removeEventFilter(self)
            page.setGraphicsEffect(None)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.clear()
        return super().eventFilter(watched, event)


def fade_current_page(container):
    page = container.currentWidget()
    if page is None or not page.isVisible():
        return
    # Qt cannot composite nested widget opacity effects reliably.
    window = container.window()
    fade = window.findChild(PageFade, options=Qt.FindChildOption.FindDirectChildrenOnly)
    if fade is None:
        fade = PageFade(window)
    fade.play(page)


def remaining_page_fade(widget):
    fade = widget.window().findChild(PageFade, options=Qt.FindChildOption.FindDirectChildrenOnly)
    if fade is not None and fade.state() == QAbstractAnimation.State.Running:
        page = fade.targetObject().parent()
        if page is widget or page.isAncestorOf(widget):
            return fade.duration() - fade.currentTime()
    return 0


class FadeStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.currentChanged.connect(lambda: fade_current_page(self))


class FadeTabs(QTabWidget):
    def __init__(self):
        super().__init__()
        self.currentChanged.connect(lambda: fade_current_page(self))


class ThemeTransition(QWidget):
    """Fade through a slate surface and apply the complete palette near the midpoint."""

    def __init__(self, window):
        super().__init__(window)
        self.applied_dark = True
        self.veil = QColor(TOKENS["theme_veil_color"])
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        window.installEventFilter(self)

        self.animation = QVariantAnimation(self)
        self.animation.setDuration(TOKENS["theme_ms"])
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self.update_theme)
        self.animation.finished.connect(self.hide)

    def set_dark(self, dark):
        direction = QAbstractAnimation.Direction.Backward if dark else QAbstractAnimation.Direction.Forward
        self.animation.setDirection(direction)
        if self.parentWidget().isVisible():
            self.setGeometry(self.parentWidget().rect())
            self.raise_()
            self.show()
            self.animation.start()
        else:
            self.animation.stop()
            self.animation.setCurrentTime(0 if dark else self.animation.duration())
            self.hide()

    def update_theme(self, position):
        # Peak at the midpoint, then smooth both ends of the coverage curve.
        coverage = 4 * position * (1 - position)
        self.veil.setAlphaF(coverage * coverage * (3 - 2 * coverage))
        dark = position < TOKENS["theme_swap_position"]
        if dark != self.applied_dark:
            self.applied_dark = dark
            apply_theme(self.parentWidget(), dark)
        self.update()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(watched.rect())
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.veil)
        painter.end()
