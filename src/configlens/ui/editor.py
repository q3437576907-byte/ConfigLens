"""Config editor widget: line-number gutter plus lightweight JSON/YAML/TOML highlighting."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRegularExpression, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import QPlainTextEdit, QWidget


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        self._editor.paint_line_number_area(event)


class CodeEditor(QPlainTextEdit):
    """Plain-text editor with a line-number gutter that follows scrolling and block changes."""

    GUTTER_PADDING = 8

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._line_number_area = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self._update_line_number_area_width(0)

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return self.GUTTER_PADDING * 2 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _block_count: int = 0) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        content_rect = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(content_rect.left(), content_rect.top(), self.line_number_area_width(), content_rect.height())
        )

    def paint_line_number_area(self, event: QPaintEvent) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor("#eef2f7"))
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        line_height = self.fontMetrics().height()
        painter.setPen(QColor("#8492a6"))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - self.GUTTER_PADDING,
                    line_height,
                    Qt.AlignmentFlag.AlignRight,
                    number,
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1
        painter.end()


class ConfigSyntaxHighlighter(QSyntaxHighlighter):
    """Basic highlighting for config text: comments, strings, numbers, booleans and keys."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._rules: list[tuple[QRegularExpression, QTextCharFormat]] = []

        def add(pattern: str, color: str, *, italic: bool = False, bold: bool = False, options: QRegularExpression.PatternOption = QRegularExpression.PatternOption.NoPatternOption) -> None:
            expression = QRegularExpression(pattern)
            expression.setPatternOptions(options)
            text_format = QTextCharFormat()
            text_format.setForeground(QColor(color))
            if italic:
                text_format.setFontItalic(True)
            if bold:
                text_format.setFontWeight(QFont.Weight.Bold)
            self._rules.append((expression, text_format))

        # Order matters: later rules paint over earlier ones for overlapping text.
        add(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b", "#b45309")
        add(r"\b(?:true|false|null|yes|no|on|off)\b", "#7c3aed", options=QRegularExpression.PatternOption.CaseInsensitiveOption)
        add(r'"(?:\\.|[^"\\])*"', "#15803d")
        add(r"'(?:\\.|[^'\\])*'", "#15803d")
        add(r"#[^\n]*", "#8492a6", italic=True)
        add(r"//[^\n]*", "#8492a6", italic=True)
        add(r'^\s*"[^"]*"\s*(?=:)', "#1d4ed8", bold=True)
        add(r"^\s*[A-Za-z0-9_.-]+\s*(?=[:=])", "#1d4ed8", bold=True)

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt override name)
        for expression, text_format in self._rules:
            iterator = expression.globalMatch(text)
            while iterator.hasNext():
                match = iterator.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), text_format)