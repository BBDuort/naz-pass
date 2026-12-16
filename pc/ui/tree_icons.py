from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from .theme import theme_colors


ICON_SIZE = 18
ARTBOARD = 24
STROKE = 1.8
FOLDER = ((2, 19), (2, 5), (9, 5), (12, 8), (21, 8), (21, 19), (2, 19))
OPEN_BACK = ((2, 19), (2, 5), (9, 5), (12, 8), (20, 8), (20, 11))
OPEN_FRONT = ((2, 19), (5, 11), (23, 11), (20, 19), (2, 19))
KEY_BOW = QRectF(2, 3, 10, 10)
KEY_STEM = ((11, 12), (20, 21), (22, 19))
KEY_TOOTH = ((17, 18), (20, 15))
PAPER = ((5, 21), (5, 3), (14, 3), (19, 8), (19, 21), (5, 21))
FOLD = ((14, 3), (14, 8), (19, 8))
LINES = (((9, 12), (15, 12)), ((9, 16), (13, 16)))
PATHS = {
    "folder": (FOLDER,), "open": (OPEN_BACK, OPEN_FRONT),
    "account": (KEY_STEM, KEY_TOOTH), "note": (PAPER, FOLD, *LINES),
}
INK = {"folder": "accent", "open": "accent", "account": "success", "note": "text_muted"}


def render_icon(kind, color, scale):
    pixels = round(ICON_SIZE * scale)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(pixels / ARTBOARD, pixels / ARTBOARD)
        pen = QPen(QColor(color), STROKE)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        if kind == "account":
            painter.drawEllipse(KEY_BOW)
        for path in PATHS[kind]:
            painter.drawPolyline(QPolygonF([QPointF(*point) for point in path]))
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def tree_icons(scale):
    colors = theme_colors()
    icons = {}
    for kind in ("folder", "account", "note"):
        icon = QIcon()
        for state in (QIcon.State.Off, QIcon.State.On):
            shape = "open" if kind == "folder" and state == QIcon.State.On else kind
            for mode, token in ((QIcon.Mode.Normal, INK[shape]), (QIcon.Mode.Selected, "accent_text")):
                icon.addPixmap(render_icon(shape, colors[token], scale), mode, state)
        icons[kind] = icon
    return icons
