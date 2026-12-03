"""Connect the reveal renderer to Qt line edits, labels, notes, and item views."""

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QPainter, QPalette, QTextCharFormat, QTextLayout
from PyQt6.QtWidgets import QLineEdit, QStyle, QStyledItemDelegate, QStyleOptionFrame, QStyleOptionViewItem

from .reveal import RevealAnimation, RevealText, make_layout, text_lines


def palette_colors(palette):
    return palette.color(QPalette.ColorRole.PlaceholderText), palette.color(QPalette.ColorRole.Link)


def text_origin(rect, layout, alignment):
    height = layout.boundingRect().height()
    if alignment & Qt.AlignmentFlag.AlignVCenter:
        return QPointF(rect.x(), rect.center().y() - height / 2)
    if alignment & Qt.AlignmentFlag.AlignBottom:
        return QPointF(rect.x(), rect.bottom() - height)
    return rect.topLeft()


def selection_format(start, end, foreground, background):
    selection = QTextLayout.FormatRange()
    selection.start = start
    selection.length = end - start
    selection.format = QTextCharFormat()
    selection.format.setForeground(foreground)
    selection.format.setBackground(background)
    return selection


def draw_layout(painter, layout, origin, selections, background_only=False):
    if background_only:
        painter.setPen(Qt.GlobalColor.transparent)
        selections = [selection_format(item.start, item.start + item.length,
                                       Qt.GlobalColor.transparent, item.format.background()) for item in selections]
    layout.draw(painter, origin, selections)


class LineReveal(RevealAnimation):
    def __init__(self, entry):
        super().__init__(entry, editable=True)
        entry.textChanged.connect(self.cancel)

    def play(self, *, delay=0):
        if self.widget.echoMode() == QLineEdit.EchoMode.Normal:
            super().play(self.widget.displayText(), delay=delay)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Paint and self.active and self.widget.echoMode() == QLineEdit.EchoMode.Normal:
            self.paint(event)
            return True
        return super().eventFilter(watched, event)

    def paint(self, event):
        entry = self.widget
        option = QStyleOptionFrame()
        option.initFrom(entry)
        option.state |= QStyle.StateFlag.State_Sunken
        style = entry.style()
        if entry.hasFrame():
            option.lineWidth = style.pixelMetric(QStyle.PixelMetric.PM_DefaultFrameWidth, option, entry)
        content = style.subElementRect(QStyle.SubElement.SE_LineEditContents, option, entry)
        content = QRectF(content.marginsRemoved(entry.textMargins()))
        layout = make_layout(entry.displayText(), entry.font(), content.width())
        def draw_frame(painter):
            style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelLineEdit, option, painter, entry)
        with QPainter(entry) as painter:
            painter.setClipRect(event.rect())
            draw_frame(painter)
            if not layout.lineCount():
                return
            painter.setClipRect(content, Qt.ClipOperation.IntersectClip)
            painter.setFont(entry.font())
            painter.setPen(option.palette.color(QPalette.ColorRole.Text))
            cursor = QRectF(entry.inputMethodQuery(Qt.InputMethodQuery.ImCursorRectangle))
            cursor_x, _ = layout.lineAt(0).cursorToX(entry.cursorPosition())
            origin = text_origin(content, layout, Qt.AlignmentFlag.AlignVCenter)
            origin.setX(cursor.center().x() - cursor_x)
            selections = []
            if entry.hasSelectedText():
                selections.append(selection_format(entry.selectionStart(), entry.selectionEnd(),
                                                   option.palette.brush(QPalette.ColorRole.HighlightedText),
                                                   option.palette.brush(QPalette.ColorRole.Highlight)))
            self.reveal_text.paint(
                painter, text_lines(layout, origin), self.elapsed, *palette_colors(option.palette),
                lambda: draw_layout(painter, layout, origin, selections),
                lambda: draw_layout(painter, layout, origin, selections, background_only=True),
            )


class LabelReveal(RevealAnimation):
    def play(self, *, delay=0):
        super().play(self.widget.text(), delay=delay)

    def update_elision(self):
        if self.active or self.pending:
            self.reveal_text = RevealText(self.widget.text())

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Paint and self.active:
            self.paint(event)
            return True
        return super().eventFilter(watched, event)

    def paint(self, event):
        label = self.widget
        margin = label.margin()
        rect = QRectF(label.contentsRect()).adjusted(margin, margin, -margin, -margin)
        alignment = label.alignment()
        layout = make_layout(label.text(), label.font(), rect.width(), wrap=label.wordWrap(), alignment=alignment)
        origin = text_origin(rect, layout, alignment)
        with QPainter(label) as painter:
            painter.setClipRect(QRectF(event.rect()).intersected(rect))
            painter.setFont(label.font())
            painter.setPen(label.palette().color(label.foregroundRole()))
            self.reveal_text.paint(
                painter, text_lines(layout, origin), self.elapsed, *palette_colors(label.palette()),
                lambda: layout.draw(painter, origin),
            )


def note_selections(selections, block):
    formats = []
    for selection in selections:
        start = max(0, selection.cursor.selectionStart() - block.position())
        end = min(block.length() - 1, selection.cursor.selectionEnd() - block.position())
        if start < end:
            item = QTextLayout.FormatRange()
            item.start = start
            item.length = end - start
            item.format = selection.format
            formats.append(item)
    return formats


def paint_note_reveal(editor, event):
    context = editor.getPaintContext()
    clip = QRectF(event.rect())
    blocks = []
    lines = []
    block = editor.firstVisibleBlock()
    while block.isValid():
        geometry = editor.blockBoundingGeometry(block).translated(editor.contentOffset())
        if geometry.top() > clip.bottom():
            break
        if block.isVisible() and geometry.bottom() >= clip.top():
            layout = block.layout()
            origin = geometry.topLeft()
            blocks.append((layout, origin, note_selections(context.selections, block)))
            lines.extend(text_lines(layout, origin, block.position()))
        block = block.next()

    with QPainter(editor.viewport()) as painter:
        painter.setClipRect(clip)
        painter.setFont(editor.font())
        painter.fillRect(clip, context.palette.brush(QPalette.ColorRole.Base))
        painter.setPen(context.palette.color(QPalette.ColorRole.Text))
        def draw_blocks(background_only=False):
            for layout, origin, selections in blocks:
                draw_layout(painter, layout, origin, selections, background_only)
        editor.scramble.reveal_text.paint(
            painter, lines, editor.scramble.elapsed, *palette_colors(context.palette),
            draw_blocks, lambda: draw_blocks(background_only=True),
        )


class ItemRevealDelegate(QStyledItemDelegate):
    def __init__(self, view, columns):
        super().__init__(view)
        self.view = view
        self.columns = columns
        self.scramble = RevealAnimation(view, surface=view.viewport())
        self.texts = {}
        self.scramble.stateChanged.connect(self.texts.clear)

    def play(self, *, delay=0):
        self.texts.clear()
        self.scramble.play(delay=delay)

    def cancel(self):
        self.scramble.cancel()
        self.texts.clear()

    def paint(self, painter, options, index):
        if not self.scramble.active or index.column() not in self.columns:
            super().paint(painter, options, index)
            return
        item = QStyleOptionViewItem(options)
        self.initStyleOption(item, index)
        if not item.text:
            super().paint(painter, options, index)
            return
        style = self.view.style()
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, item, self.view)
        padding = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, item, self.view) + 1
        rect = QRectF(text_rect).adjusted(padding, 0, -padding, 0)
        text = item.fontMetrics.elidedText(item.text, item.textElideMode, int(rect.width()))
        if text not in self.texts:
            self.texts[text] = RevealText(text)
        layout = make_layout(text, item.font, rect.width(), alignment=item.displayAlignment)
        origin = text_origin(rect, layout, item.displayAlignment)
        item.text = ""
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, item, painter, self.view)
        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        painter.setFont(item.font)
        selected = item.state & QStyle.StateFlag.State_Selected
        painter.setPen(item.palette.color(QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text))
        self.texts[text].paint(
            painter, text_lines(layout, origin), self.scramble.elapsed, *palette_colors(item.palette),
            lambda: layout.draw(painter, origin),
        )
        painter.restore()
