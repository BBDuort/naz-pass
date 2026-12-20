from PyQt6.QtCore import QLineF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QApplication, QProxyStyle, QStyle

from .palettes import control_colors, resolve_colors


TOKENS = {
    "auto_type_size": (480, 420),
    "dialog_ms": 165, "clear_ms": 150, "clear_scale": 0.6, "clear_size": 24, "clear_half": 5,
    "gate_toggle_size": 34, "swatch_ms": 90, "swatch_pop": 1.06, "swatch_size": 36,
    "swatch_radius": 11, "ring_gap": 3, "ring_width": 2, "swatch_columns": 4, "swatch_font_size": 11, "swatch_label_height": 16, "studio_columns": 3,
    "dot_size": 10, "dot_spacing": 4, "color_debounce_ms": 180,
    "fade_ms": 220, "slide_offset": 18, "tab_ms": 220, "theme_ms": 220,
    "tab_indicator": 3, "tab_inset": 10, "section_ms": 200, "toggle_ms": 165,
    "hover_ms": 145, "press_ms": 85, "copy_ms": 185, "copy_hold_ms": 1100,
    "status_ms": 210, "pulse_ms": 1500, "banner_ms": 175, "banner_offset": 10,
    "gauge_ms": 230, "gauge_height": 5, "editor_label_width": 118,
    "explorer_sizes": (270, 550), "explorer_spacing": 8,
    "expiry_hold_ms": 600,
    "no_margins": (0, 0, 0, 0),
    "banner_margins": (10, 5, 10, 5), "form_margins": (6, 4, 6, 4), "form_spacing": 5,
    "workspace_margins": (12, 10, 12, 10), "workspace_spacing": 8,
    "disclosure_arrow_width": 30, "fields_min_height": 102,
    "toolbar_spacing": 10, "status_width": 102, "status_radius": 14, "overflow_size": 32, "overflow_font_size": 18,
    "settings_margins": (12, 10, 12, 10), "settings_spacing": 10, "settings_column_spacing": 16,
    "profiles_min_height": 136, "settings_editor_height": 230, "settings_title_size": 15, "menu_padding": "6px 14px",
    "text_size": 13, "heading_size": 23, "semibold_weight": 600,
    "card_radius": 11, "control_radius": 7, "badge_radius": 6, "small_radius": 5,
    "progress_radius": 3, "track_radius": 2,
    "border_width": 1,
    "pane_padding": 10,
    "group_margin_top": 9, "group_padding_top": 6, "group_title_left": 11,
    "group_title_padding": "0 3px",
    "control_padding": "4px 8px", "label_pill_padding": "2px 7px",
    "combo_padding_right": 3, "spin_padding_vertical": 3, "spin_padding_right": 21,
    "subcontrol_width": 17, "checkbox_spacing": 6,
    "item_min_height": 30, "header_padding": "3px 6px",
    "tab_padding": "8px 14px", "bar_bottom": 7,
    "splitter_handle_margin": "9px 5px", "splitter_handle_width": 12,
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
QTabWidget::pane {{ padding: {pane_padding}px; margin-top: {bar_bottom}px; }}
QGroupBox {{ margin-top: {group_margin_top}px; padding-top: {group_padding_top}px; }}
QGroupBox::title {{
    subcontrol-origin: margin; left: {group_title_left}px; padding: {group_title_padding};
    color: {text}; font-weight: {semibold_weight};
}}
QLabel[muted="true"] {{ color: {text_muted}; }}
QLabel[heading="true"] {{ font-size: {heading_size}px; font-weight: {semibold_weight}; }}
QWidget[mono="true"] {{ font-family: "Consolas", "Cascadia Mono", monospace; }}

QPushButton, QToolButton, QLineEdit, QComboBox, QSpinBox {{
    border: {border_width}px solid {edge};
    border-radius: {control_radius}px; padding: {control_padding};
}}
QPushButton, QToolButton {{ background: {surface_alt}; }}
DisclosureButton {{ text-align: left; padding-right: {disclosure_arrow_width}px; font-weight: {semibold_weight}; }}
DisclosureButton:checked {{ background: {badge}; border-color: {accent}; }}
QPushButton[primary="true"] {{
    background: {accent}; border-color: {accent}; color: {accent_text}; font-weight: {semibold_weight};
}}
QPushButton[danger="true"] {{ background: {surface_alt}; border-color: {danger}; color: {danger}; }}
QToolButton:hover {{ background: {control_hover}; border-color: {accent}; }}
QToolButton:pressed {{ background: {background}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {accent}; }}
QPushButton[primary="true"]:focus {{ border-color: {text}; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {background};
    placeholder-text-color: {text_muted};
}}
QPlainTextEdit {{
    background: {background}; border: {border_width}px solid {edge};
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
QPlainTextEdit[invalid="true"], QPlainTextEdit[invalid="true"]:focus,
QPlainTextEdit[invalid="true"]:hover {{ border-color: {danger}; }}
QLabel[invalid="true"] {{ color: {danger}; }}
QComboBox[badge="true"] {{ color: {text}; background: {badge}; border-color: {accent}; }}
QLabel[badge="true"] {{
    color: {text}; background: {badge}; border: {border_width}px solid {accent};
    border-radius: {badge_radius}px; padding: {label_pill_padding};
}}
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
MoveTree {{ border-color: transparent; }}
MoveTree:focus {{ border-color: {accent}; }}
QTreeWidget::item, QListView::item {{ min-height: {item_min_height}px; }}
QAbstractItemView::item:hover:!selected {{ background: {control_hover}; }}
QTableWidget {{ gridline-color: {border}; }}
QHeaderView::section {{ background: {surface_alt}; padding: {header_padding}; border: none; }}
QMenu::item {{ padding: {menu_padding}; }}
QToolButton#overflow {{ font-size: {overflow_font_size}px; padding: 0; }}
QToolButton#overflow::menu-indicator {{ image: none; }}
QLabel[section="true"] {{ font-size: {settings_title_size}px; font-weight: {semibold_weight}; }}
QScrollArea, QWidget#settingsBody, QWidget#entryBody {{ background: transparent; border: none; }}
QMenu::item:selected {{ background: {accent}; color: {accent_text}; }}

QTabBar::tab {{
    background: transparent; color: {text_muted}; border: none;
    font-weight: {semibold_weight}; padding: {tab_padding};
}}
QTabBar::tab:hover {{ color: {accent}; }}
QTabBar::tab:selected {{ color: {text}; }}
QTabBar::tab:focus {{ color: {accent}; }}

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


def theme_colors():
    style = QApplication.instance().findChild(VaultStyle)
    return style.colors if style else control_colors(resolve_colors())


def apply_theme(window, settings):
    colors = control_colors(
        resolve_colors(settings["theme"], settings["custom_colors"], settings.get("custom_themes"))
    )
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
