from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QEvent, QPropertyAnimation, Qt
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QTabWidget

from .theme import TOKENS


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
