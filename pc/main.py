from pathlib import Path
import sys


def application_icon():
    from PyQt6.QtGui import QIcon

    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    path = root / "assets" / "nazpass.ico"
    return QIcon(str(path)) if path.is_file() else QIcon()


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    from PyQt6.QtWidgets import QApplication

    if __package__:
        from .ui import VaultWindow
    else:
        from ui import VaultWindow

    app = QApplication(sys.argv)
    icon = application_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    window = VaultWindow()
    window.show()
    sys.exit(app.exec())
