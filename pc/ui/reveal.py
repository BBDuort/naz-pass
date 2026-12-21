from bisect import bisect_left
from unicodedata import category
from weakref import WeakSet

from PyQt6.QtCore import QAbstractAnimation, QEvent, QPointF, QRectF, QTextBoundaryFinder, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QFontMetricsF, QPainterPath, QTextLayout, QTextOption


SCRAMBLE_HOLD_MS = 120
REVEAL_SWEEP_MS = 720
REVEAL_MS = SCRAMBLE_HOLD_MS + REVEAL_SWEEP_MS
GLYPH_TICK_MS = 40
GLYPH_STRIDE = 17
WAVE_WIDTH = 4
GLYPHS = "abcdefghjkmnpqrstuvwxyz23456789"
UTF16_UNIT_BYTES = 2
REVEAL_EASING_EXPONENT = 3

_reveal_enabled = True
_active_reveals = WeakSet()


def reveal_animations_enabled():
    return _reveal_enabled


def set_reveal_animations_enabled(enabled):
    global _reveal_enabled
    _reveal_enabled = bool(enabled)
    if not _reveal_enabled:
        for animation in list(_active_reveals):
            try:
                animation.cancel()
            except RuntimeError:
                pass


def revealable_graphemes(text):
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, text)
    encoded = text.encode("utf-16-le", errors="surrogatepass")
    start = finder.position()
    while (end := finder.toNextBoundary()) >= 0:
        first = encoded[start * UTF16_UNIT_BYTES:end * UTF16_UNIT_BYTES].decode("utf-16-le", "surrogatepass")[0]
        if not first.isspace() and category(first) != "Cc":
            yield start, end
        start = end


def settled_count(count, elapsed):
    progress = max(0.0, min(1.0, (elapsed - SCRAMBLE_HOLD_MS) / REVEAL_SWEEP_MS))
    return int(count * progress ** REVEAL_EASING_EXPONENT)


def substitute_glyph(index, elapsed):
    return GLYPHS[(index * GLYPH_STRIDE + elapsed // GLYPH_TICK_MS) % len(GLYPHS)]


def make_layout(text, font, width, *, wrap=False, alignment=Qt.AlignmentFlag.AlignLeft):
    layout = QTextLayout(text, font)
    option = QTextOption(alignment)
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere if wrap else QTextOption.WrapMode.NoWrap)
    layout.setTextOption(option)
    layout.beginLayout()
    height = 0.0
    while (line := layout.createLine()).isValid():
        line.setLineWidth(max(0.0, width))
        line.setPosition(QPointF(0.0, height))
        height += line.height()
    layout.endLayout()
    return layout


def text_lines(layout, origin, offset=0):
    return ((layout.lineAt(index), origin, offset) for index in range(layout.lineCount()))


def blend_color(muted, accent, fraction):
    return QColor.fromRgbF(*(start + (end - start) * fraction
                             for start, end in zip(muted.getRgbF(), accent.getRgbF())))


class RevealText:
    def __init__(self, text):
        self.spans = tuple(revealable_graphemes(text))
        self.starts = tuple(start for start, _ in self.spans)

    def unsettled_cells(self, lines, elapsed, clip):
        settled = settled_count(len(self.spans), elapsed)
        for line, origin, offset in lines:
            top = origin.y() + line.y()
            if top > clip.bottom() or top + line.height() < clip.top():
                continue
            first = bisect_left(self.starts, offset + line.textStart(), lo=settled)
            last = bisect_left(self.starts, offset + line.textStart() + line.textLength(), lo=first)
            for index in range(first, last):
                position = self.starts[index] - offset
                leading, _ = line.cursorToX(position)
                trailing, _ = line.cursorToX(position, line.Edge.Trailing)
                cell = QRectF(origin.x() + min(leading, trailing), top, abs(trailing - leading), line.height())
                if cell.intersects(clip):
                    yield index, cell, top + line.ascent()

    def paint(self, painter, lines, elapsed, muted, accent, draw_original, draw_background=None):
        clip = painter.clipBoundingRect()
        cells = list(self.unsettled_cells(lines, elapsed, clip))
        if not cells:
            draw_original()
            return
        covered = QPainterPath()
        covered.setFillRule(Qt.FillRule.WindingFill)
        for _, cell, _ in cells:
            covered.addRect(cell)
        visible = QPainterPath()
        visible.addRect(clip)
        if draw_background is not None:
            painter.save()
            painter.setClipPath(covered, Qt.ClipOperation.IntersectClip)
            draw_background()
            painter.restore()
        painter.save()
        painter.setClipPath(visible.subtracted(covered), Qt.ClipOperation.IntersectClip)
        draw_original()
        painter.restore()
        settled = settled_count(len(self.spans), elapsed)
        metrics = QFontMetricsF(painter.font())
        for index, cell, baseline in cells:
            glyph = substitute_glyph(index, elapsed)
            width = metrics.horizontalAdvance(glyph)
            if width <= 0:
                continue
            scale = min(1.0, cell.width() / width)
            emphasis = max(0.0, 1.0 - (index - settled) / WAVE_WIDTH)
            painter.save()
            painter.setPen(blend_color(muted, accent, emphasis))
            painter.translate(cell.center().x(), baseline)
            painter.scale(scale, scale)
            painter.drawText(QPointF(-width / 2, 0), glyph)
            painter.restore()


class RevealAnimation(QVariantAnimation):
    def __init__(self, widget, *, surface=None, editable=False):
        super().__init__(widget)
        self.widget = widget
        self.surface = widget if surface is None else surface
        self.editable = editable
        self.reveal_text = None
        self.pending = False
        self.delay = 0
        self.valueChanged.connect(self.repaint_surface)
        self.finished.connect(self.cancel)
        widget.installEventFilter(self)

    @property
    def active(self):
        return self.state() == QAbstractAnimation.State.Running

    @property
    def elapsed(self):
        return max(0, self.currentTime() - self.delay)

    def repaint_surface(self):
        self.surface.update()

    def play(self, text=None, *, delay=0):
        self.cancel()
        if not _reveal_enabled:
            return
        self.reveal_text = RevealText(text) if text is not None else None
        if self.reveal_text is not None and not self.reveal_text.spans:
            self.reveal_text = None
            return
        self.delay = delay
        self.setDuration(delay + REVEAL_MS)
        self.setStartValue(-delay)
        self.setEndValue(REVEAL_MS)
        _active_reveals.add(self)
        if self.widget.isVisible():
            self.start()
        else:
            self.pending = True

    def cancel(self):
        _active_reveals.discard(self)
        repaint = self.active or self.reveal_text is not None
        self.stop()
        self.pending = False
        self.reveal_text = None
        if repaint:
            self.repaint_surface()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.Type.Hide, QEvent.Type.Close):
            self.cancel()
        elif kind == QEvent.Type.Show and self.pending:
            self.pending = False
            if _reveal_enabled:
                self.start()
            else:
                self.cancel()
        elif self.editable and kind in (
            QEvent.Type.FocusIn, QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.InputMethod,
        ) and not self.widget.isReadOnly():
            self.cancel()
        return super().eventFilter(watched, event)
