"""Start the desktop vault without writing application bytecode to disk."""

import sys

sys.dont_write_bytecode = True

if __name__ == "__main__":
    from PyQt6.QtWidgets import QApplication

    from ui import VaultWindow

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = VaultWindow()
    window.show()
    sys.exit(app.exec())
