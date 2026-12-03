"""Session-only desktop palettes and shared component styles."""

from PyQt6.QtCore import QLineF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QApplication, QProxyStyle, QStyle


TOKENS = {
    "fade_ms": 200, "fade_start_opacity": 0.45,
    "theme_ms": 300, "theme_veil_color": "#797886", "theme_swap_position": 0.5,
    "expiry_hold_ms": 600,
    "no_margins": (0, 0, 0, 0),
    "banner_margins": (10, 5, 10, 5), "form_margins": (6, 4, 6, 4), "form_spacing": 5,
    "workspace_margins": (12, 10, 12, 10), "workspace_spacing": 8,
    "toolbar_margins": (10, 6, 8, 6),
    "text_size": 13, "heading_size": 23, "semibold_weight": 600,
    "card_radius": 11, "control_radius": 7, "badge_radius": 6, "small_radius": 5,
    "progress_radius": 3, "track_radius": 2,
    "border_width": 1, "accent_border_width": 2,
    "pane_padding": 7, "compact_pane_padding": 2,
    "group_margin_top": 9, "group_padding_top": 6, "group_title_left": 11,
    "group_title_padding": "0 3px",
    "control_padding": "4px 8px", "label_pill_padding": "2px 7px",
    "combo_padding_right": 3, "spin_padding_vertical": 3, "spin_padding_right": 21,
    "subcontrol_width": 17, "checkbox_spacing": 6,
    "item_min_height": 22, "header_padding": "3px 6px",
    "tab_margin": "0 4px 3px 0", "tab_padding": "5px 11px", "compact_tab_padding": "3px 10px",
    "splitter_handle_margin": "9px 1px", "splitter_handle_width": 6,
}

CHECKBOX_SIZE = 20
CHECKBOX_INSET = 2.5
CHECKBOX_RADIUS = 3.5
CHECKBOX_BORDER_WIDTH = 1.4
CHECKBOX_FOCUS_OUTSET = 2
CHECKBOX_FOCUS_RADIUS = 5
CHECKBOX_FOCUS_WIDTH = 1
CHECKBOX_MARK_WIDTH = 2.2
CHECKBOX_PARTIAL_HALF_WIDTH = 3.5
CHECKBOX_TICK_POINTS = ((-4, 0), (-1.2, 3), (4.3, -3))

DARK = dict(
    base="#201322", base_end="#171326", card="#302034", card_end="#252037",
    inset="#1c1427", list_bg="#24192e", alternate="#2c2036",
    button="#423047", button_end="#342944", control_hover="#513956",
    border="#5c4563", edge="#96709d", text="#f2e8f4", muted="#ccb9d1",
    disabled_bg="#2d2335", disabled_edge="#7f6987", disabled_text="#ac9ab5",
    action="#a12750", action_end="#692c98", hover="#b63160", hover_end="#793ba5",
    focus="#e0abff", selection="#693c74", mark="#a250a6", mark_hover="#b667b7",
    check_ink="#fff3ff", disabled_mark="#655270", disabled_check_ink="#f2e8f4",
    danger="#992344", danger_hover="#b02d50",
    badge="#493053", badge_end="#3e2b4b", outline="#a877b6", ink="#f4dcff",
    success="#a8dfb8", warning="#f1c889", error="#ffadbd",
)

LIGHT = dict(
    base="#c6d1dc", base_end="#d2ccc0", card="#e1e1da", card_end="#dbe3e8",
    inset="#c8d4dd", list_bg="#d2dde4", alternate="#dbe4e9",
    button="#e0e9ef", button_end="#c5d8e3", control_hover="#a5bfd1",
    border="#93a3ae", edge="#5e798f", text="#1d303f", muted="#43586a",
    disabled_bg="#cdd6dc", disabled_edge="#6c8192", disabled_text="#596c7a",
    action="#275879", action_end="#246484", hover="#2b6387", hover_end="#2a6c8e",
    focus="#055d8c", selection="#356580", mark="#2a678b", mark_hover="#215675",
    check_ink="#fcf6e8", disabled_mark="#8294a4", disabled_check_ink="#1d303f",
    danger="#9b3450", danger_hover="#ab3858",
    badge="#e7d7b8", badge_end="#decaab", outline="#986f3c", ink="#533a22",
    success="#28624b", warning="#74511c", error="#91314a",
)


QSS = """
QWidget {{ color: {text}; font-family: "Segoe UI"; font-size: {text_size}px; }}
QWidget#vaultWindow, QDialog, QMessageBox {{ background: {base_fill}; }}
QFrame[card="true"], QGroupBox, QTabWidget::pane {{
    background: {card_fill}; border: {border_width}px solid {border}; border-radius: {card_radius}px;
}}
QTabWidget::pane {{ padding: {pane_padding}px; }}
QTabWidget[compact="true"]::pane {{ padding: {compact_pane_padding}px; }}
QGroupBox {{ margin-top: {group_margin_top}px; padding-top: {group_padding_top}px; }}
QGroupBox::title {{
    subcontrol-origin: margin; left: {group_title_left}px; padding: {group_title_padding};
    color: {text}; font-weight: {semibold_weight};
}}
QLabel[muted="true"] {{ color: {muted}; }}
QLabel[heading="true"] {{ font-size: {heading_size}px; font-weight: {semibold_weight}; }}
QWidget[mono="true"] {{ font-family: "Consolas", "Cascadia Mono", monospace; }}

QPushButton, QToolButton, QLineEdit, QComboBox, QSpinBox {{
    border: {border_width}px solid {edge}; border-bottom-width: {accent_border_width}px;
    border-radius: {control_radius}px; padding: {control_padding};
}}
QPushButton, QToolButton {{ background: {button_fill}; }}
QPushButton[primary="true"] {{
    background: {action_fill}; border-color: {action_end}; color: {check_ink}; font-weight: {semibold_weight};
}}
QPushButton[danger="true"] {{ background: {danger}; border-color: {danger}; color: {check_ink}; }}
QPushButton:hover, QToolButton:hover {{ background: {control_hover}; border-color: {focus}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {inset}; }}
QPushButton[primary="true"]:hover {{ background: {hover_fill}; }}
QPushButton[primary="true"]:pressed {{ background: {selection}; }}
QPushButton[danger="true"]:hover {{ background: {danger_hover}; }}
QPushButton[danger="true"]:pressed {{ background: {danger}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {focus}; }}
QPushButton[primary="true"]:focus, QPushButton[danger="true"]:focus {{ border-color: {focus}; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {inset}; border-top-width: {accent_border_width}px;
    border-bottom-width: {border_width}px; placeholder-text-color: {muted};
}}
QPlainTextEdit {{
    background: {inset}; border: {border_width}px solid {edge}; border-top-width: {accent_border_width}px;
    border-radius: {control_radius}px; placeholder-text-color: {muted};
    selection-background-color: {selection}; selection-color: {check_ink};
}}
StyledComboBox {{ padding-right: {combo_padding_right}px; }}
StyledSpinBox {{
    padding-top: {spin_padding_vertical}px; padding-right: {spin_padding_right}px;
    padding-bottom: {spin_padding_vertical}px;
}}
StyledComboBox::drop-down, StyledSpinBox::up-button, StyledSpinBox::down-button {{
    subcontrol-origin: padding; width: {subcontrol_width}px; background: {button}; border: 0;
    border-left: {border_width}px solid {edge}; border-top-right-radius: {small_radius}px;
}}
StyledComboBox::drop-down, StyledSpinBox::down-button {{ border-bottom-right-radius: {small_radius}px; }}
StyledSpinBox::down-button {{ border-top-right-radius: 0; border-top: {border_width}px solid {edge}; }}
StyledComboBox::drop-down:hover, StyledSpinBox::up-button:hover, StyledSpinBox::down-button:hover {{ background: {control_hover}; }}
StyledComboBox::drop-down:disabled, StyledSpinBox::up-button:disabled, StyledSpinBox::down-button:disabled {{
    background: {disabled_bg}; border-color: {disabled_edge};
}}
QComboBox QLineEdit, QSpinBox QLineEdit {{ border: none; padding: 0; background: transparent; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover,
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {focus}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ background: {list_bg}; }}
QComboBox[badge="true"] {{ color: {ink}; background: {badge_fill}; border-color: {outline}; }}
QComboBox[badge="true"]:hover, QComboBox[badge="true"]:focus {{ border-color: {focus}; }}
QLabel[badge="true"] {{
    color: {ink}; background: {badge_fill}; border: {border_width}px solid {outline};
    border-radius: {badge_radius}px; padding: {label_pill_padding};
}}
QCheckBox {{ spacing: {checkbox_spacing}px; }}
QCheckBox:hover, QCheckBox:focus {{ color: {focus}; }}
QWidget:disabled {{ color: {disabled_text}; }}
QPushButton:disabled, QToolButton:disabled, QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    background: {disabled_bg}; border-color: {disabled_edge}; color: {disabled_text};
}}

QTreeWidget, QTableWidget, QAbstractItemView, QMenu {{
    background: {list_bg}; border: {border_width}px solid {edge}; border-radius: {control_radius}px;
    alternate-background-color: {alternate}; selection-background-color: {selection}; selection-color: {check_ink};
}}
QAbstractItemView:focus {{ border-color: {focus}; }}
QTreeWidget::item, QListView::item {{ min-height: {item_min_height}px; }}
QAbstractItemView::item:hover:!selected {{ background: {control_hover}; }}
QTableWidget {{ gridline-color: {border}; }}
QHeaderView::section {{ background: {button_fill}; padding: {header_padding}; border: {border_width}px solid {border}; }}
QMenu::item:selected {{ background: {selection}; color: {check_ink}; }}

QTabBar::tab {{
    background: {inset}; color: {muted}; border: {border_width}px solid {border};
    border-bottom-width: {accent_border_width}px; border-radius: {control_radius}px;
    margin: {tab_margin}; padding: {tab_padding};
}}
QTabBar::tab:hover, QTabBar::tab:focus {{ background: {control_hover}; color: {text}; border-color: {focus}; }}
QTabBar::tab:selected {{ background: {badge_fill}; color: {ink}; border-color: {outline}; }}
QTabBar::tab:selected:hover, QTabBar::tab:selected:focus {{ border-color: {focus}; }}
QTabWidget[compact="true"] QTabBar::tab {{ padding: {compact_tab_padding}; }}

QSplitter::handle {{ background: {border}; margin: {splitter_handle_margin}; border-radius: {track_radius}px; }}
QSplitter::handle:hover {{ background: {focus}; }}
QSplitter::handle:horizontal {{ width: {splitter_handle_width}px; }}
QProgressBar {{ background: {inset}; border: {border_width}px solid {edge}; border-radius: {progress_radius}px; }}
QProgressBar::chunk {{ background: {action_fill}; border-radius: {track_radius}px; }}
QLabel[severity] {{ padding: {label_pill_padding}; border-radius: {small_radius}px; font-weight: {semibold_weight}; }}
QLabel[severity="info"] {{ color: {ink}; background: {badge_fill}; border: {border_width}px solid {outline}; }}
QLabel[severity="warning"] {{ color: {warning}; border: {border_width}px solid {warning}; }}
QLabel[severity="error"] {{ color: {error}; border: {border_width}px solid {error}; }}
QLabel[severity="success"] {{ color: {success}; border: {border_width}px solid {success}; }}
"""


class VaultStyle(QProxyStyle):
    """Draw a scale-independent checkbox indicator using Qt's native state flags."""

    def __init__(self):
        super().__init__("Fusion")
        self.colors = DARK

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in (QStyle.PixelMetric.PM_IndicatorWidth, QStyle.PixelMetric.PM_IndicatorHeight):
            return CHECKBOX_SIZE
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element != QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            super().drawPrimitive(element, option, painter, widget)
            return

        state = QStyle.StateFlag
        enabled = bool(option.state & state.State_Enabled)
        active = enabled and bool(option.state & (state.State_MouseOver | state.State_Sunken))
        marked = bool(option.state & (state.State_On | state.State_NoChange))
        focused = enabled and bool(option.state & state.State_HasFocus)
        colors = self.colors

        if enabled:
            edge = colors["focus"] if active or focused else colors["edge"]
            fill = colors["inset"]
            if marked:
                fill = colors["mark_hover" if active else "mark"]
            ink = colors["check_ink"]
        else:
            edge = colors["disabled_edge"]
            fill = colors["disabled_mark" if marked else "disabled_bg"]
            ink = colors["disabled_check_ink"]

        inset = CHECKBOX_INSET
        box = QRectF(option.rect).adjusted(inset, inset, -inset, -inset)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if focused:
            painter.setPen(QPen(QColor(colors["focus"]), CHECKBOX_FOCUS_WIDTH))
            outset = CHECKBOX_FOCUS_OUTSET
            painter.drawRoundedRect(box.adjusted(-outset, -outset, outset, outset),
                                    CHECKBOX_FOCUS_RADIUS, CHECKBOX_FOCUS_RADIUS)
        painter.setBrush(QColor(fill))
        painter.setPen(QPen(QColor(edge), CHECKBOX_BORDER_WIDTH))
        painter.drawRoundedRect(box, CHECKBOX_RADIUS, CHECKBOX_RADIUS)
        if marked:
            center = box.center()
            x, y = center.x(), center.y()
            painter.setPen(QPen(QColor(ink), CHECKBOX_MARK_WIDTH))
            if option.state & state.State_NoChange:
                half_width = CHECKBOX_PARTIAL_HALF_WIDTH
                painter.drawLine(QLineF(x - half_width, y, x + half_width, y))
            else:
                (x1, y1), (x2, y2), (x3, y3) = CHECKBOX_TICK_POINTS
                painter.drawLine(QLineF(x + x1, y + y1, x + x2, y + y2))
                painter.drawLine(QLineF(x + x2, y + y2, x + x3, y + y3))
        painter.restore()


def apply_theme(window, dark):
    colors = DARK if dark else LIGHT
    app = QApplication.instance()
    style = app.findChild(VaultStyle)
    if style is None:
        style = VaultStyle()
        app.setStyle(style)
    style.colors = colors
    palette = QPalette()
    roles = {
        "Window": "base", "Base": "inset", "AlternateBase": "alternate", "Button": "button",
        "WindowText": "text", "Text": "text", "ButtonText": "text", "PlaceholderText": "muted",
        "Highlight": "selection", "HighlightedText": "check_ink", "ToolTipBase": "card", "Link": "focus",
        "ToolTipText": "text", "Mid": "border", "Dark": "edge", "Light": "control_hover",
    }
    for role, key in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(colors[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["disabled_text"]))
    app.setPalette(palette)
    fills = {
        f"{key}_fill": f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {colors[key]}, stop:1 {colors[key + '_end']})"
        for key in ("base", "card", "button", "action", "hover", "badge")
    }
    window.setStyleSheet(QSS.format(**TOKENS, **colors, **fills))
