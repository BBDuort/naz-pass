from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPainter, QPalette
from PyQt6.QtWidgets import QStackedWidget, QTabBar, QTabWidget

from .motion import OffsetEffect, Tween
from .theme import TOKENS


class PageFade(Tween):
    def __init__(self, window):
        super().__init__(window, TOKENS["fade_ms"], self.move, self.clear)
        self.page = None

    def enter(self, page, direction):
        self.clear()
        self.page = page
        self.direction = direction
        self.effect = OffsetEffect(page)
        page.installEventFilter(self)
        self.play(0.0, 1.0)

    def move(self, fraction):
        self.effect.position(self.direction * TOKENS["slide_offset"] * (1 - fraction), 0)
        self.effect.setOpacity(fraction)

    def clear(self):
        self.stop()
        if self.page is not None:
            self.page.removeEventFilter(self)
            self.page.setGraphicsEffect(None)
            self.page = self.effect = None


def page_fade(widget):
    return widget.window().findChild(PageFade, options=Qt.FindChildOption.FindDirectChildrenOnly)


def remaining_page_fade(widget):
    fade = page_fade(widget)
    if fade is not None and fade.running and (fade.page is widget or fade.page.isAncestorOf(widget)):
        return fade.duration() - fade.currentTime()
    return 0


class PageNavigation:
    def setup_navigation(self):
        self.previous = self.currentIndex()
        self.currentChanged.connect(self.enter_page)

    def show_page(self, page):
        if page is self.currentWidget():
            self.enter_page(self.currentIndex())
        else:
            self.setCurrentWidget(page)

    def enter_page(self, index):
        direction = 1 if index >= self.previous else -1
        self.previous = index
        page = self.currentWidget()
        if page is None or not page.isVisible():
            return
        fade = page_fade(self) or PageFade(self.window())
        fade.enter(page, direction)


class FadeStack(PageNavigation, QStackedWidget):
    def __init__(self):
        super().__init__()
        self.setup_navigation()


class SlidingTabBar(QTabBar):
    def __init__(self):
        super().__init__()
        self.pill = QRectF()
        self.slide = Tween(self, TOKENS["tab_ms"], self.place)
        self.currentChanged.connect(self.follow)
        self.setDrawBase(False)

    def target(self):
        if self.currentIndex() < 0:
            return QRectF()
        bounds = QRectF(self.tabRect(self.currentIndex()))
        inset = TOKENS["tab_inset"]
        height = TOKENS["tab_indicator"]
        return QRectF(bounds.left() + inset, bounds.bottom() - height,
                      bounds.width() - inset * 2, height)

    def place(self, rect):
        self.pill = rect
        self.update()

    def follow(self):
        self.slide.play(self.pill, self.target(), animate=self.pill.isValid())

    def tabLayoutChange(self):
        super().tabLayoutChange()
        if hasattr(self, "slide"):
            self.slide.stop()
            self.place(self.target())

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.palette().color(QPalette.ColorRole.Link))
            radius = self.pill.height() / 2
            painter.drawRoundedRect(self.pill, radius, radius)


class FadeTabs(PageNavigation, QTabWidget):
    def __init__(self):
        super().__init__()
        self.setTabBar(SlidingTabBar())
        self.setup_navigation()
