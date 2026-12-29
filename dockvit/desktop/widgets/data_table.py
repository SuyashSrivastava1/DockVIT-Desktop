"""Table used by every list in the app: typed columns, painted cells, sorting, paging, empty state."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QKeyEvent, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from dockvit.desktop.formatting import plain_tooltip
from dockvit.desktop.theme import tokens
from dockvit.desktop.widgets.buttons import make_button
from dockvit.desktop.widgets.cards import make_label

_SECONDARY_ROLE = Qt.ItemDataRole.UserRole + 1
_TONE_ROLE = Qt.ItemDataRole.UserRole + 2
_PADDING = 12


@dataclass(frozen=True)
class Column:
    """Column definition. A column without a `width` shares the remaining space, down to `min_width`."""

    title: str
    width: int | None = None
    sort_key: Callable[[Any], Any] | None = None
    numeric: bool = False
    min_width: int = 150


@dataclass(frozen=True)
class Cell:
    """Cell content. `secondary` adds a second line; `tone` draws the text as a status badge."""

    text: str
    secondary: str = ""
    tone: str = ""
    tooltip: str = ""


class _CellDelegate(QStyledItemDelegate):
    """Paints one-line text, two-line text, and status badges."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        opt.state &= ~QStyle.StateFlag.State_HasFocus
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        rect = option.rect.adjusted(_PADDING, 0, -_PADDING, -1)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = index.data(_TONE_ROLE)
        if tone:
            self._paint_badge(painter, opt, rect, text, tone)
        else:
            self._paint_text(painter, opt, rect, text, index.data(_SECONDARY_ROLE))
        painter.restore()

    @staticmethod
    def _paint_badge(
        painter: QPainter, opt: QStyleOptionViewItem, rect: QRect, text: str, tone: str
    ) -> None:
        background, foreground = tokens.TONES[tone]
        font = opt.font
        font.setPixelSize(11)
        font.setWeight(font.Weight.DemiBold)
        metrics = QFontMetrics(font)
        height = 20
        width = min(rect.width(), metrics.horizontalAdvance(text) + 32)
        pill = QRectF(rect.left(), rect.center().y() - height / 2 + 1, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(pill, height / 2, height / 2)
        painter.setBrush(QColor(foreground))
        painter.drawEllipse(QRectF(pill.left() + 9, pill.center().y() - 3, 6, 6))
        painter.setPen(QColor(foreground))
        painter.setFont(font)
        label = pill.adjusted(21, 0, -6, 0)
        painter.drawText(
            label,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(label.width()) + 1),
        )

    @staticmethod
    def _paint_text(
        painter: QPainter, opt: QStyleOptionViewItem, rect: QRect, text: str, secondary: str | None
    ) -> None:
        horizontal = opt.displayAlignment & Qt.AlignmentFlag.AlignHorizontal_Mask
        lines = [(text, opt.font, tokens.TEXT)]
        if secondary:
            small = type(opt.font)(opt.font)
            small.setPixelSize(12)
            lines.append((secondary, small, tokens.TEXT_SECONDARY))
        heights = [QFontMetrics(font).height() for _, font, _ in lines]
        top = rect.top() + (rect.height() - sum(heights)) // 2
        for (line, font, color), height in zip(lines, heights):
            painter.setFont(font)
            painter.setPen(QColor(color))
            painter.drawText(
                QRect(rect.left(), top, rect.width(), height),
                horizontal | Qt.AlignmentFlag.AlignVCenter,
                QFontMetrics(font).elidedText(line, Qt.TextElideMode.ElideRight, rect.width()),
            )
            top += height


class DataTable(QTableWidget):
    """Read-only table that renders `rows` through `render_row`.

    Sorting and paging act on the row objects, so action buttons always belong to the row
    they are shown on and sorting covers every page.
    """

    row_activated = Signal(object)
    page_changed = Signal()

    def __init__(
        self,
        columns: Sequence[Column],
        render_row: Callable[[Any], Sequence[Cell | QWidget]],
        empty_text: str = "Nothing to show.",
        row_height: int = 44,
        page_size: int | None = None,
        fit_rows: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """`fit_rows` sizes the table to its content, reserving space for at least that many rows."""
        super().__init__(0, len(columns), parent)
        self._columns = list(columns)
        self._render_row = render_row
        self._rows: list[Any] = []
        self._visible: list[Any] = []
        self._page_size = page_size
        self._fit_rows = fit_rows
        self._sort_column: int | None = None
        self._sort_descending = False
        self.page = 1

        self.setItemDelegate(_CellDelegate(self))
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.setTabKeyNavigation(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(row_height)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(64)
        header.setSectionsClickable(True)
        for i, column in enumerate(self._columns):
            item = QTableWidgetItem(column.title)
            item.setTextAlignment(self._alignment(column))
            self.setHorizontalHeaderItem(i, item)
            if column.width is not None:
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
                self.setColumnWidth(i, column.width)
        header.sectionClicked.connect(self._on_header_clicked)
        self.cellDoubleClicked.connect(lambda row, _column: self._activate(row))

        self._empty_label = make_label(empty_text, "EmptyState", wrap=True)
        self._empty_label.setParent(self.viewport())
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._render()

    @staticmethod
    def _alignment(column: Column) -> Qt.AlignmentFlag:
        side = Qt.AlignmentFlag.AlignRight if column.numeric else Qt.AlignmentFlag.AlignLeft
        return side | Qt.AlignmentFlag.AlignVCenter

    # -- data -----------------------------------------------------------------

    @property
    def total(self) -> int:
        return len(self._rows)

    @property
    def page_count(self) -> int:
        return max(1, -(-self.total // self._page_size)) if self._page_size else 1

    @property
    def visible_rows(self) -> list[Any]:
        return list(self._visible)

    def set_rows(self, rows: Sequence[Any], reset_page: bool = False) -> None:
        self._rows = list(rows)
        if reset_page:
            self.page = 1
        self._render()

    def set_empty_text(self, text: str) -> None:
        self._empty_label.setText(text)

    def go_to_page(self, page: int) -> None:
        self.page = page
        self._render()

    def _sorted_rows(self) -> list[Any]:
        if self._sort_column is None:
            return self._rows
        key = self._columns[self._sort_column].sort_key
        assert key is not None
        present = [row for row in self._rows if key(row) is not None]
        missing = [row for row in self._rows if key(row) is None]
        return sorted(present, key=key, reverse=self._sort_descending) + missing

    def _render(self) -> None:
        self.page = max(1, min(self.page, self.page_count))
        rows = self._sorted_rows()
        if self._page_size:
            start = (self.page - 1) * self._page_size
            rows = rows[start : start + self._page_size]
        self._visible = list(rows)

        self._clear_cell_widgets()
        self.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, cell in enumerate(self._render_row(row)):
                if isinstance(cell, QWidget):
                    self.setCellWidget(row_index, column_index, cell)
                    continue
                item = QTableWidgetItem(cell.text)
                item.setTextAlignment(self._alignment(self._columns[column_index]))
                item.setData(_SECONDARY_ROLE, cell.secondary)
                item.setData(_TONE_ROLE, tokens.tone_for(cell.tone) if cell.tone else "")
                item.setToolTip(plain_tooltip(cell.tooltip))
                self.setItem(row_index, column_index, item)

        self._empty_label.setVisible(not rows)
        if self._fit_rows is not None:
            shown = max(len(rows), self._fit_rows)
            header_height = self.horizontalHeader().sizeHint().height()
            self.setFixedHeight(header_height + shown * self.verticalHeader().defaultSectionSize() + 4)
        self.page_changed.emit()

    def _clear_cell_widgets(self) -> None:
        """Hide old cell widgets now; Qt deletes them later and would show them until then."""
        for row in range(self.rowCount()):
            for column in range(self.columnCount()):
                if (widget := self.cellWidget(row, column)) is not None:
                    widget.hide()
                    self.removeCellWidget(row, column)

    # -- interaction ----------------------------------------------------------

    def _on_header_clicked(self, column: int) -> None:
        if self._columns[column].sort_key is None:
            return
        self._sort_descending = self._sort_column == column and not self._sort_descending
        self._sort_column = column
        order = Qt.SortOrder.DescendingOrder if self._sort_descending else Qt.SortOrder.AscendingOrder
        self.horizontalHeader().setSortIndicatorShown(True)
        self.horizontalHeader().setSortIndicator(column, order)
        self._render()

    def _activate(self, row: int) -> None:
        if 0 <= row < len(self._visible):
            self.row_activated.emit(self._visible[row])

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._activate(self.currentRow())
            return
        super().keyPressEvent(event)

    def _fit_flexible_columns(self) -> None:
        """Stretch the flexible columns, or scroll sideways once they would become unreadable."""
        flexible = [i for i, column in enumerate(self._columns) if column.width is None]
        if not flexible:
            return
        fixed = sum(self.columnWidth(i) for i in range(len(self._columns)) if i not in flexible)
        fits = self.viewport().width() - fixed >= sum(self._columns[i].min_width for i in flexible)
        mode = QHeaderView.ResizeMode.Stretch if fits else QHeaderView.ResizeMode.Interactive
        header = self.horizontalHeader()
        for i in flexible:
            if header.sectionResizeMode(i) != mode:
                header.setSectionResizeMode(i, mode)
            if not fits:
                self.setColumnWidth(i, self._columns[i].min_width)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_flexible_columns()
        self._empty_label.setGeometry(self.viewport().rect().adjusted(24, 8, -24, -8))


class TableFooter(QWidget):
    """Row range and page navigation for a paged `DataTable`."""

    def __init__(self, table: DataTable, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._table = table
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.range_label = make_label("", "Caption")
        self.prev_button = make_button("Previous", compact=True)
        self.next_button = make_button("Next", compact=True)
        self.prev_button.clicked.connect(lambda: table.go_to_page(table.page - 1))
        self.next_button.clicked.connect(lambda: table.go_to_page(table.page + 1))
        layout.addWidget(self.range_label)
        layout.addStretch()
        layout.addWidget(self.prev_button)
        layout.addWidget(self.next_button)
        table.page_changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        table = self._table
        shown = len(table.visible_rows)
        first = (table.page - 1) * (table._page_size or 0) + 1
        self.range_label.setText(f"Showing {first}–{first + shown - 1} of {table.total}" if shown else "No results")
        for button in (self.prev_button, self.next_button):
            button.setVisible(table.page_count > 1)
        self.prev_button.setEnabled(table.page > 1)
        self.next_button.setEnabled(table.page < table.page_count)
