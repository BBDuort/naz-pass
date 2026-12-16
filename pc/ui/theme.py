from PyQt6.QtCore import QLineF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QApplication, QProxyStyle, QStyle

from .palettes import control_colors, resolve_colors


TOKENS = {
    "fade_ms": 200, "fade_start_opacity": 0.45,
    "expiry_hold_ms": 600,
    "no_margins": (0, 0, 0, 0),
    "banner_margins": (10, 5, 10, 5), "form_margins": (6, 4, 6, 4), "form_spacing": 5,
    "workspace_margins": (12, 10, 12, 10), "workspace_spacing": 8,
    "disclosure_arrow_width": 30, "fields_min_height": 102,
    "toolbar_spacing": 8, "status_width": 94, "status_radius": 10, "overflow_size": 30, "overflow_font_size": 18,
    "settings_margins": (12, 10, 12, 10), "settings_spacing": 10, "settings_column_spacing": 16,
    "profiles_min_height": 136, "settings_editor_height": 120, "settings_title_size": 15, "menu_padding": "6px 14px",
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

QSS = """
QWidget {{ color: {text}; font-family: "Segoe UI"; font-size: {text_size}px; }}
QWidget#vaultWindow, QDialog, QMessageBox {{ background: {background}; }}
QFrame[card="true"], QGroupBox, QTabWidget::pane {{
    background: {surface}; border: {border_width}px solid {border}; border-radius: {card_radius}px;
}}
QTabWidget::pane {{ padding: {pane_padding}px; }}
QTabWidget[compact="true"]::pane {{ padding: {compact_pane_padding}px; }}
QGroupBox {{ margin-top: {group_margin_top}px; padding-top: {group_padding_top}px; }}
QGroupBox::title {{
    subcontrol-origin: margin; left: {group_title_left}px; padding: {group_title_padding};
    color: {text}; font-weight: {semibold_weight};
}}
QLabel[muted="true"] {{ color: {text_muted}; }}
QLabel[heading="true"] {{ font-size: {heading_size}px; font-weight: {semibold_weight}; }}
QWidget[mono="true"] {{ font-family: "Consolas", "Cascadia Mono", monospace; }}

QPushButton, QToolButton, QLineEdit, QComboBox, QSpinBox {{
    border: {border_width}px solid {edge}; border-bottom-width: {accent_border_width}px;
    border-radius: {control_radius}px; padding: {control_padding};
}}
QPushButton, QToolButton {{ background: {surface_alt}; }}
DisclosureButton {{ text-align: left; padding-right: {disclosure_arrow_width}px; font-weight: {semibold_weight}; }}
DisclosureButton:checked {{ background: {badge}; border-color: {accent}; }}
QPushButton[primary="true"] {{
    background: {accent}; border-color: {accent}; color: {accent_text}; font-weight: {semibold_weight};
}}
QPushButton[danger="true"] {{ background: {surface_alt}; border-color: {danger}; color: {danger}; }}
QPushButton:hover, QToolButton:hover {{ background: {control_hover}; border-color: {accent}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {background}; }}
QPushButton[primary="true"]:hover {{ background: {accent_hover}; }}
QPushButton[primary="true"]:pressed {{ background: {accent}; }}
QPushButton[danger="true"]:hover {{ background: {surface}; }}
QPushButton[danger="true"]:pressed {{ background: {background}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {accent}; }}
QPushButton[primary="true"]:focus, QPushButton[danger="true"]:focus {{ border-color: {accent}; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {background}; border-top-width: {accent_border_width}px;
    border-bottom-width: {border_width}px; placeholder-text-color: {text_muted};
}}
QPlainTextEdit {{
    background: {background}; border: {border_width}px solid {edge}; border-top-width: {accent_border_width}px;
    border-radius: {control_radius}px; placeholder-text-color: {text_muted};
    selection-background-color: {accent}; selection-color: {accent_text};
}}
StyledComboBox {{ padding-right: {combo_padding_right}px; }}
StyledSpinBox {{
    padding-top: {spin_padding_vertical}px; padding-right: {spin_padding_right}px;
    padding-bottom: {spin_padding_vertical}px;
}}
StyledComboBox::drop-down, StyledSpinBox::up-button, StyledSpinBox::down-button {{
    subcontrol-origin: padding; width: {subcontrol_width}px; background: {surface_alt}; border: 0;
    border-left: {border_width}px solid {edge}; border-top-right-radius: {small_radius}px;
}}
StyledComboBox::drop-down, StyledSpinBox::down-button {{ border-bottom-right-radius: {small_radius}px; }}
StyledSpinBox::down-button {{ border-top-right-radius: 0; border-top: {border_width}px solid {edge}; }}
StyledComboBox::drop-down:hover, StyledSpinBox::up-button:hover, StyledSpinBox::down-button:hover {{ background: {control_hover}; }}
StyledComboBox::drop-down:disabled, StyledSpinBox::up-button:disabled, StyledSpinBox::down-button:disabled {{
    background: {surface_alt}; border-color: {border};
}}
QComboBox QLineEdit, QSpinBox QLineEdit {{ border: none; padding: 0; background: transparent; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover,
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {accent}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ background: {surface}; }}
QComboBox[badge="true"] {{ color: {text}; background: {badge}; border-color: {accent}; }}
QComboBox[badge="true"]:hover, QComboBox[badge="true"]:focus {{ border-color: {accent}; }}
QLabel[badge="true"] {{
    color: {text}; background: {badge}; border: {border_width}px solid {accent};
    border-radius: {badge_radius}px; padding: {label_pill_padding};
}}
QLabel#saveStatus {{
    background: {surface_alt}; color: {accent}; border: {border_width}px solid {border}; border-radius: {status_radius}px;
    padding: {label_pill_padding}; font-weight: {semibold_weight};
}}
QLabel#saveStatus[state="saved"] {{ color: {success}; }}
QLabel#saveStatus[state="pending"] {{ color: {warning}; }}
QCheckBox {{ spacing: {checkbox_spacing}px; }}
QCheckBox:hover, QCheckBox:focus {{ color: {accent}; }}
QWidget:disabled {{ color: {disabled_text}; }}
QPushButton:disabled, QToolButton:disabled, QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
    background: {surface_alt}; border-color: {border}; color: {disabled_text};
}}

QTreeWidget, QTableWidget, QAbstractItemView, QMenu {{
    background: {surface}; border: {border_width}px solid {edge}; border-radius: {control_radius}px;
    alternate-background-color: {surface_alt}; selection-background-color: {accent}; selection-color: {accent_text};
}}
QAbstractItemView:focus {{ border-color: {accent}; }}
QTreeWidget::item, QListView::item {{ min-height: {item_min_height}px; }}
QAbstractItemView::item:hover:!selected {{ background: {control_hover}; }}
QTableWidget {{ gridline-color: {border}; }}
QHeaderView::section {{ background: {surface_alt}; padding: {header_padding}; border: {border_width}px solid {border}; }}
QMenu::item {{ padding: {menu_padding}; }}
QToolButton#overflow {{ font-size: {overflow_font_size}px; padding: 0; }}
QToolButton#overflow::menu-indicator {{ image: none; }}
QLabel[section="true"] {{ font-size: {settings_title_size}px; font-weight: {semibold_weight}; }}
QScrollArea, QWidget#settingsBody, QWidget#entryBody {{ background: transparent; border: none; }}
QMenu::item:selected {{ background: {accent}; color: {accent_text}; }}

QTabBar::tab {{
    background: {background}; color: {text_muted}; border: {border_width}px solid {border};
    border-bottom-width: {accent_border_width}px; border-radius: {control_radius}px;
    margin: {tab_margin}; padding: {tab_padding};
}}
QTabBar::tab:hover, QTabBar::tab:focus {{ background: {control_hover}; color: {text}; border-color: {accent}; }}
QTabBar::tab:selected {{ background: {badge}; color: {text}; border-color: {accent}; }}
QTabBar::tab:selected:hover, QTabBar::tab:selected:focus {{ border-color: {accent}; }}
QTabWidget[compact="true"] QTabBar::tab {{ padding: {compact_tab_padding}; }}

QSplitter::handle {{ background: {border}; margin: {splitter_handle_margin}; border-radius: {track_radius}px; }}
QSplitter::handle:hover {{ background: {accent}; }}
QSplitter::handle:horizontal {{ width: {splitter_handle_width}px; }}
QProgressBar {{ background: {background}; border: {border_width}px solid {edge}; border-radius: {progress_radius}px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: {track_radius}px; }}
QLabel[severity] {{ padding: {label_pill_padding}; border-radius: {small_radius}px; font-weight: {semibold_weight}; }}
QLabel[severity="info"] {{ color: {text}; background: {badge}; border: {border_width}px solid {accent}; }}
QLabel[severity="warning"] {{ color: {warning}; border: {border_width}px solid {warning}; }}
QLabel[severity="error"] {{ color: {danger}; border: {border_width}px solid {danger}; }}
QLabel[severity="success"] {{ color: {success}; border: {border_width}px solid {success}; }}
"""


class VaultStyle(QProxyStyle):

    def __init__(self):
        super().__init__("Fusion")
        self.colors = control_colors(resolve_colors())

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
            edge = colors["accent"] if active or focused else colors["edge"]
            fill = colors["background"]
            if marked:
                fill = colors["accent_hover" if active else "accent"]
            ink = colors["accent_text"]
        else:
            edge = colors["border"]
            fill = colors["disabled_mark" if marked else "surface_alt"]
            ink = colors["text"]

        inset = CHECKBOX_INSET
        box = QRectF(option.rect).adjusted(inset, inset, -inset, -inset)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if focused:
            painter.setPen(QPen(QColor(colors["accent"]), CHECKBOX_FOCUS_WIDTH))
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


def apply_theme(window, settings):
    colors = control_colors(resolve_colors(settings["theme"], settings["custom_colors"]))
    app = QApplication.instance()
    style = app.findChild(VaultStyle)
    if style is None:
        style = VaultStyle()
        app.setStyle(style)
    style.colors = colors
    palette = QPalette()
    roles = {
        "Window": "background", "Base": "background", "AlternateBase": "surface_alt", "Button": "surface_alt",
        "WindowText": "text", "Text": "text", "ButtonText": "text", "PlaceholderText": "text_muted",
        "Highlight": "accent", "HighlightedText": "accent_text", "ToolTipBase": "surface", "Link": "accent",
        "ToolTipText": "text", "Mid": "border", "Dark": "edge", "Light": "control_hover",
    }
    for role, key in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(colors[key]))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["disabled_text"]))
    app.setPalette(palette)
    window.setStyleSheet(QSS.format(**TOKENS, **colors))
