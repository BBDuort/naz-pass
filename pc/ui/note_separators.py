import re


PARAGRAPH_SEPARATOR = "\u2029"
QT_PARAGRAPH = re.compile(r"\r\n|[\r\n\u2029]")


class NoteSeparators:
    def __init__(self, document):
        self.document = document
        document.undoCommandAdded.connect(self.begin_edit)
        self.reset("")

    def reset(self, text):
        self.history = {}
        self.breaks = tuple(QT_PARAGRAPH.findall(text))
        self.plain = "\r" not in text and PARAGRAPH_SEPARATOR not in text
        self.step = self.document.availableUndoSteps()

    def begin_edit(self):
        while self.history and next(reversed(self.history)) > self.step:
            self.history.popitem()

    def apply(self, position, added):
        step = self.document.availableUndoSteps()
        count = self.document.blockCount() - 1
        snapshot = None
        if step != self.step:
            self.history[self.step] = self.breaks
            snapshot = self.history.get(step)
            self.step = step
        if snapshot is not None and len(snapshot) == count:
            self.breaks = snapshot
        else:
            start = self.document.findBlock(position).blockNumber()
            end_position = min(position + added, self.document.characterCount() - 1)
            end = self.document.findBlock(end_position).blockNumber()
            inserted = end - start
            removed = len(self.breaks) + inserted - count
            if inserted or removed:
                self.breaks = self.breaks[:start] + ("\n",) * inserted + self.breaks[start + removed:]
        return self.restore(self.document.toRawText())

    def restore(self, raw):
        if self.plain:
            return raw.replace(PARAGRAPH_SEPARATOR, "\n")
        lines = raw.split(PARAGRAPH_SEPARATOR)
        parts = []
        previous = ""
        separators = iter(self.breaks)
        for line in lines[:-1]:
            separator = next(separators, "\n")
            if not line and previous == "\r" and separator == "\n":
                separator = "\r\n"
            parts.extend((line, separator))
            previous = separator
        parts.append(lines[-1])
        return "".join(parts)
