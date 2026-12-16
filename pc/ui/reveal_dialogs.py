from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit

from .motion import MotionTimer
from .reveal_widgets import LineReveal


class RenameReveal(QObject):
    def __init__(self, parent, title):
        super().__init__()
        self.parent_widget = parent
        self.title = title

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.Show and isinstance(watched, QInputDialog)
                and watched.parentWidget() is self.parent_widget and watched.windowTitle() == self.title):
            entry = watched.findChild(QLineEdit)
            if entry is not None and entry.text():
                if not hasattr(entry, "scramble"):
                    entry.scramble = LineReveal(entry)
                    entry.after_focus = MotionTimer(entry)
                    entry.after_focus.timeout.connect(lambda: self.start_if_unchanged(entry))
                entry.initial_text = entry.text()
                entry.after_focus.start()
        return super().eventFilter(watched, event)

    def start_if_unchanged(self, entry):
        if entry.isVisible() and entry.text() == entry.initial_text:
            entry.scramble.play()


def rename_text(prompt, parent, title, label, *, text):
    app = QApplication.instance()
    reveal = RenameReveal(parent, title)
    app.installEventFilter(reveal)
    try:
        return prompt(parent, title, label, text=text)
    finally:
        app.removeEventFilter(reveal)
