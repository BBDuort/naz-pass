"""Shared controls, dialogs and desktop styling."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QWidget


APP_NAME = "NazPass"
FILE_FILTER = "All Files (*)"
PRIVATE_DIALOG = QFileDialog.Option.DontUseNativeDialog


STYLESHEET = """
QPushButton, QLineEdit, QComboBox, QSpinBox { padding: 6px 10px; }
QPushButton, QLineEdit, QComboBox { border-radius: 4px; }
QLineEdit, QComboBox { border: 1px solid palette(mid); }
QLineEdit:focus, QComboBox:focus { border-color: palette(highlight); }
QComboBox QLineEdit, QSpinBox QLineEdit { padding: 0; border: none; }
QPushButton { border: 1px solid palette(mid); background: palette(button); }
QPushButton:hover { background: palette(light); }
QPushButton:pressed { background: palette(midlight); }
QPushButton:focus { border-color: palette(highlight); }
QPushButton[primary="true"]:enabled {
    background: #dceafb;
    border-color: #91afd2;
    color: #183b62;
}
QPushButton[primary="true"]:enabled:hover { background: #cbdff6; }
QPushButton[danger="true"]:enabled {
    background: #f3e2e2;
    border-color: #c99898;
    color: #782e2e;
}
QPushButton[danger="true"]:enabled:hover { background: #ecd1d1; }
QGroupBox { margin-top: 6px; }
QSplitter::handle { background: palette(midlight); }
"""


def add_button(layout, text, action):
    button = QPushButton(text)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


def confirm(parent, title, text):
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle(title)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(text)
    dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    dialog.setDefaultButton(QMessageBox.StandardButton.No)
    return dialog.exec() == QMessageBox.StandardButton.Yes


class SecretField(QWidget):
    def __init__(self, *, readonly=False):
        super().__init__()
        self.entry = QLineEdit()
        self.entry.setMaxLength(2_147_483_647)
        self.entry.setReadOnly(readonly)
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFocusProxy(self.entry)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.entry, 1)
        self.reveal = add_button(layout, "Show", self.toggle)

    def toggle(self):
        visible = self.entry.echoMode() == QLineEdit.EchoMode.Password
        self.entry.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.reveal.setText("Hide" if visible else "Show")

    def reset(self):
        self.entry.setText("")
        self.entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.reveal.setText("Show")
