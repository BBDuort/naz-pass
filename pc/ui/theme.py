"""Session-only desktop palettes and shared component styles."""

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication


TOKENS = {
    "radius_panel": "8px", "radius_control": "5px", "radius_badge": "6px",
    "radius_small": "3px", "pad_control": "3px 7px", "pad_badge": "2px 6px",
    "pad_tab": "4px 8px", "group_gap": "8px", "group_inset": "7px",
    "font_ui": '"Segoe UI", sans-serif', "font_mono": '"Consolas", "Cascadia Mono", monospace',
    "font_body": "12px", "font_heading": "19px", "fade_ms": 160, "expiry_hold_ms": 600,
    "banner_margins": (8, 4, 8, 4), "form_margins": (4, 2, 4, 2), "form_spacing": 4,
}


def gradient(start, end):
    return f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {start}, stop:1 {end})"


DARK = dict(
    base="#1F0D1B", base_end="#150E26", card="#291326", card_end="#1D1533",
    border="#4A2040", text="#FAF5FF", muted="#C9AFCB", action="#E11D48", action_end="#9333EA",
    hover="#F43F5E", hover_end="#A855F7", focus="#C084FC", danger="#BE123C",
    badge="#381B3A", outline="#7E3AF2", ink="#F3E8FF", success="#8CE3B5",
    warning="#FACC76", error="#FF90A6",
)
LIGHT = dict(
    base="#E0F2FE", base_end="#FEF9C3", card="#FFFFFF", card_end="#F0F9FF",
    border="#7DD3FC", text="#172F46", muted="#475569", action="#38BDF8", action_end="#0284C7",
    hover="#0EA5E9", hover_end="#0369A1", focus="#0369A1", danger="#BE123C",
    badge="#FDE68A", badge_end="#FBBF24", outline="#F59E0B", ink="#78350F",
    success="#166534", warning="#92400E", error="#BE123C",
)

QSS = """
QWidget {{ color: {text}; font-family: {font_ui}; font-size: {font_body}; }}
QWidget#vaultWindow, QDialog, QMessageBox {{ background: {base_fill}; }}
QFrame[card="true"], QGroupBox, QTabWidget::pane {{
    background: {card_fill}; border: 1px solid {border}; border-radius: {radius_panel};
}}
QGroupBox {{ margin-top: {group_gap}; padding-top: {group_inset}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 9px; color: {muted}; }}
QLabel[muted="true"] {{ color: {muted}; }}
QLabel[heading="true"] {{ font-size: {font_heading}; font-weight: 600; }}
QPushButton, QToolButton, QLineEdit, QComboBox, QSpinBox {{
    background: {card_fill}; border: 1px solid {border}; border-radius: {radius_control}; padding: {pad_control};
}}
QPushButton:hover, QToolButton:hover, QTabBar::tab:hover {{ border-color: {focus}; }}
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QTreeWidget:focus, QPlainTextEdit:focus, QTableWidget:focus {{ border-color: {focus}; }}
QPushButton[primary="true"] {{ background: {action_fill}; border-color: {action}; color: white; }}
QPushButton[primary="true"]:hover {{ background: {hover_fill}; }}
QPushButton[danger="true"] {{ background: {danger}; border-color: {danger}; color: white; }}
QWidget:disabled {{ color: {muted}; }}
QPushButton:disabled {{ background: {base}; border-color: {border}; color: {muted}; }}
QComboBox QLineEdit, QSpinBox QLineEdit {{ border: none; padding: 0; }}
QComboBox[badge="true"], QLabel[badge="true"] {{
    color: {ink}; background: {badge_fill}; border: 1px solid {outline}; border-radius: {radius_badge}; padding: {pad_badge};
}}
QWidget[mono="true"] {{ font-family: {font_mono}; }}
QTreeWidget, QPlainTextEdit, QTableWidget, QMenu, QAbstractItemView {{
    background: {card_fill}; border: 1px solid {border}; border-radius: {radius_control};
    selection-background-color: {action}; selection-color: white;
}}
QHeaderView::section, QTabBar::tab {{ background: {base}; padding: {pad_tab}; border: 1px solid {border}; }}
QTabBar::tab:selected {{ background: {badge_fill}; color: {ink}; border-bottom: 2px solid {outline}; }}
QSplitter::handle {{ background: {border}; }}
QProgressBar {{ background: {base}; border: 1px solid {border}; border-radius: {radius_small}; }}
QProgressBar::chunk {{ background: {action_fill}; }}
QLabel[severity] {{ padding: {pad_badge}; border-radius: {radius_small}; font-weight: 600; }}
QLabel[severity="info"] {{ color: {ink}; background: {badge_fill}; border: 1px solid {outline}; }}
QLabel[severity="warning"] {{ color: {warning}; border: 1px solid {warning}; }}
QLabel[severity="error"] {{ color: {error}; border: 1px solid {error}; }}
QLabel[severity="success"] {{ color: {success}; border: 1px solid {success}; }}
"""


def apply_theme(dark):
    colors = DARK if dark else LIGHT
    app = QApplication.instance()
    palette = QPalette()
    for role, key in (("Window", "base"), ("Base", "card"), ("AlternateBase", "base"),
                      ("Button", "card"), ("WindowText", "text"), ("Text", "text"),
                      ("ButtonText", "text"), ("PlaceholderText", "muted"), ("Highlight", "action"),
                      ("ToolTipBase", "card"), ("ToolTipText", "text"), ("Mid", "border")):
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(colors[key]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
    app.setPalette(palette)
    fills = {f"{key}_fill": gradient(colors[key], colors[key + "_end"])
             for key in ("base", "card", "action", "hover")}
    fills["badge_fill"] = gradient(colors["badge"], colors["badge_end"]) if "badge_end" in colors else colors["badge"]
    app.setStyleSheet(QSS.format(**TOKENS, **colors, **fills))
