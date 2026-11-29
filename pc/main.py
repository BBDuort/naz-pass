"""Start the desktop vault without writing application bytecode to disk."""

import sys

sys.dont_write_bytecode = True

if __name__ == "__main__":
    from PyQt6.QtWidgets import QApplication

    if __package__:
        from .ui import VaultWindow
    else:
        from ui import VaultWindow

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = VaultWindow()
    window.show()
    sys.exit(app.exec())
