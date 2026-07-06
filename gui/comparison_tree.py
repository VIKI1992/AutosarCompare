"""
Custom QTreeView and delegate for the comparison display.

Each tree has its own 2-column model (Name, Value) with column 0 being the
tree-decorated column, so expand/collapse arrows always work on both sides.
"""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import (
    QHeaderView, QLineEdit, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView, QWidget,
)

from ..comparator import ComparisonResult
from .comparison_model import RESULT_COLORS, ROLE_RESULT, ROLE_COMPARISON_ITEM

ARROW_BTN_WIDTH = 22
FLASH_DARKEN = 60  # max amount to darken RGB channels
FLASH_DURATION_MS = 800
FLASH_TICK_MS = 40


class ComparisonDelegate(QStyledItemDelegate):
    """Delegate that adds result-colored backgrounds and inline copy arrows.

    Does NOT override the branch/expand area - Qt draws those natively.
    We only customize the cell content area via initStyleOption.
    """

    def __init__(self, side: str, parent=None):
        super().__init__(parent)
        self._side = side

    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        """Set background and foreground colors based on comparison result."""
        super().initStyleOption(option, index)
        option.textElideMode = Qt.TextElideMode.ElideNone
        result = index.data(ROLE_RESULT)
        if result is not None and result in RESULT_COLORS:
            bg = QColor(RESULT_COLORS[result])
            # Apply flash darkening if this item was just expanded/collapsed
            tree = self.parent()
            if tree and hasattr(tree, "_flash_intensity") and tree._flash_intensity > 0:
                item = index.data(ROLE_COMPARISON_ITEM)
                if item is not None and id(item) in tree._flash_items:
                    d = int(FLASH_DARKEN * tree._flash_intensity)
                    bg = QColor(max(bg.red() - d, 0),
                                max(bg.green() - d, 0),
                                max(bg.blue() - d, 0))
            # Guide line highlight: tint rows belonging to a highlighted parent's subtree
            if tree is None:
                tree = self.parent()
            if tree and hasattr(tree, "_highlighted_guides") and tree._highlighted_guides:
                if self._is_under_highlighted_guide(index, tree._highlighted_guides):
                    bg = QColor(
                        max(bg.red() - 20, 0),
                        max(bg.green() - 20, 0),
                        min(bg.blue() + 30, 255),
                    )
            # Highlight current row (search result / keyboard navigation target)
            if option.state & QStyle.StateFlag.State_HasFocus or option.state & QStyle.StateFlag.State_Selected:
                bg = QColor(255, 236, 153)  # warm yellow highlight
            option.backgroundBrush = bg
        if result == ComparisonResult.EQUAL:
            if option.state & QStyle.StateFlag.State_HasFocus or option.state & QStyle.StateFlag.State_Selected:
                option.palette.setColor(option.palette.ColorRole.Text, QColor(0, 0, 0))
            else:
                option.palette.setColor(option.palette.ColorRole.Text, QColor(107, 114, 128))

    @staticmethod
    def _is_under_highlighted_guide(index: QModelIndex, highlighted: set[int]) -> bool:
        """Check if this index or any ancestor's ComparisonItem is highlighted."""
        walk = index
        while walk.isValid():
            item = walk.data(ROLE_COMPARISON_ITEM)
            if item is not None and id(item) in highlighted:
                return True
            walk = walk.parent()
        return False

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if not index.isValid():
            return super().paint(painter, option, index)

        # Let Qt draw the standard item (background, text, branch decoration)
        super().paint(painter, option, index)

        # Left tree only: draw copy arrow at right edge of column 1 (against separator)
        # Right tree buttons are drawn in ComparisonTreeView.drawBranches instead
        if self._side == "left" and index.column() == 1:
            result = index.data(ROLE_RESULT)
            is_copyable = result in (
                ComparisonResult.DIFFERENT,
                ComparisonResult.LEFT_ORPHAN,
                ComparisonResult.RIGHT_ORPHAN,
            )
            if is_copyable:
                painter.save()
                try:
                    arrow_rect = QRect(
                        option.rect.right() - ARROW_BTN_WIDTH,
                        option.rect.top() + 2,
                        ARROW_BTN_WIDTH - 2,
                        option.rect.height() - 4,
                    )
                    tree = self.parent()
                    vp = tree.viewport() if tree else None
                    mouse_pos = vp.mapFromGlobal(QCursor.pos()) if vp else None
                    hovered = arrow_rect.contains(mouse_pos) if mouse_pos is not None else False
                    bg = QColor(191, 219, 254) if hovered else QColor(219, 234, 254)
                    painter.fillRect(arrow_rect, bg)
                    painter.setPen(QPen(QColor(37, 99, 235), 1))
                    painter.drawRect(arrow_rect.adjusted(0, 0, -1, -1))
                    font = painter.font()
                    font.setBold(True)
                    font.setPixelSize(max(font.pixelSize(), 11))
                    painter.setFont(font)
                    painter.drawText(arrow_rect, Qt.AlignmentFlag.AlignCenter, "\u25B6")
                finally:
                    painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex):
        hint = super().sizeHint(option, index)
        hint.setHeight(24)
        return hint

    def createEditor(self, parent, option, index):
        """Create a writable editor for ECUC value cells, otherwise a
        read-only QLineEdit so the user can drag-select substrings."""
        model = index.model()
        src_model = model.sourceModel() if hasattr(model, "sourceModel") else model
        src_index = model.mapToSource(index) if hasattr(model, "mapToSource") else index
        if hasattr(src_model, "is_cell_writable") and src_model.is_cell_writable(src_index):
            return super().createEditor(parent, option, index)
        editor = QLineEdit(parent)
        editor.setReadOnly(True)
        editor.setFont(option.font)
        editor.setStyleSheet(
            "QLineEdit {"
            " background: #ffffff;"
            " color: #111827;"
            " border: 2px solid #2563eb;"
            " border-radius: 2px;"
            " padding: 0 3px;"
            " selection-background-color: #fde68a;"
            " selection-color: #111827;"
            "}"
        )
        editor.setCursor(Qt.CursorShape.IBeamCursor)
        editor.setProperty("readOnlySelection", True)
        return editor

    def setEditorData(self, editor, index):
        if editor.property("readOnlySelection"):
            text = index.data(Qt.ItemDataRole.DisplayRole) or ""
            editor.setText(str(text))
            editor.setCursorPosition(0)
            return
        super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if editor.property("readOnlySelection"):
            return  # never write read-only editor contents back
        super().setModelData(editor, model, index)

    def editorEvent(self, event, model, option, index):
        # Only handle left tree; right tree handles clicks in mouseReleaseEvent
        if self._side != "left":
            return False
        if not index.isValid() or index.column() != 1:
            return False
        if event.type() != event.Type.MouseButtonRelease:
            return False
        result = index.data(ROLE_RESULT)
        if result not in (ComparisonResult.DIFFERENT, ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN):
            return False
        arrow_rect = QRect(
            option.rect.right() - ARROW_BTN_WIDTH,
            option.rect.top() + 2,
            ARROW_BTN_WIDTH - 2,
            option.rect.height() - 4,
        )
        if arrow_rect.contains(event.pos()):
            tree = self.parent()
            if isinstance(tree, ComparisonTreeView):
                item = index.data(ROLE_COMPARISON_ITEM)
                if item is not None:
                    tree.inline_copy_requested.emit(item, self._side)
            return True
        return False


class ComparisonTreeView(QTreeView):
    """Tree view with Ctrl+scroll zoom and inline copy arrow support."""

    diff_navigated = Signal(QModelIndex)
    inline_copy_requested = Signal(object, str)
    zoom_changed = Signal(int)

    def __init__(self, side: str = "left", parent: QWidget | None = None):
        super().__init__(parent)
        self._side = side
        self._font_px = 13
        self._pending_font_px = 13
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.setInterval(50)
        self._zoom_timer.timeout.connect(self._apply_zoom)

        # Highlighted guide lines — set of id(ComparisonItem) whose vertical line is highlighted
        self._highlighted_guides: set[int] = set()

        # Flash state for expand/collapse visual feedback
        self._flash_items: set[int] = set()  # set of id(ComparisonItem)
        self._flash_intensity: float = 0.0
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(FLASH_TICK_MS)
        self._flash_timer.timeout.connect(self._flash_tick)
        self.expanded.connect(self._on_flash_expand)
        self.collapsed.connect(self._on_flash_collapse)

        self.setItemDelegate(ComparisonDelegate(side, self))
        self.setAlternatingRowColors(False)
        self.setSelectionMode(QTreeView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QTreeView.SelectionBehavior.SelectRows)
        self.setUniformRowHeights(True)
        self.setAnimated(False)
        self.setIndentation(20)
        self.setExpandsOnDoubleClick(True)
        self.setMouseTracking(True)
        self.setRootIsDecorated(True)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        # Click on a selected cell opens a read-only editor for text selection
        self.setEditTriggers(
            QTreeView.EditTrigger.SelectedClicked
            | QTreeView.EditTrigger.EditKeyPressed
        )

        header = self.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setDefaultSectionSize(250)

    def drawBranches(self, painter: QPainter, rect: QRect, index: QModelIndex) -> None:
        """Draw result-colored background and custom black expand/collapse triangles."""
        result = index.data(ROLE_RESULT)
        bg = RESULT_COLORS.get(result, QColor(255, 255, 255)) if result else QColor(255, 255, 255)
        # Flash darkening
        if self._flash_intensity > 0:
            item = index.data(ROLE_COMPARISON_ITEM)
            if item is not None and id(item) in self._flash_items:
                d = int(FLASH_DARKEN * self._flash_intensity)
                bg = QColor(max(bg.red() - d, 0), max(bg.green() - d, 0), max(bg.blue() - d, 0))
        # Highlight current row in branch area
        sel_model = self.selectionModel()
        if sel_model and sel_model.currentIndex().isValid():
            if sel_model.currentIndex().siblingAtColumn(0).row() == index.row() and sel_model.currentIndex().parent() == index.parent():
                bg = QColor(255, 236, 153)
        painter.fillRect(rect, bg)

        # Tree guide lines (vertical + horizontal connectors)
        indent = self.indentation()
        model = self.model()
        if model and indent > 0:
            # Collect ancestor info: (is_last_child, ComparisonItem) at each level
            ancestors: list[tuple[bool, object]] = []  # (is_last, item_or_None)
            walk = index
            while walk.parent().isValid():
                parent = walk.parent()
                comp_item = parent.data(ROLE_COMPARISON_ITEM)
                ancestors.append((walk.row() == model.rowCount(parent) - 1, comp_item))
                walk = parent
            ancestors.reverse()

            depth = len(ancestors)
            cy = rect.center().y()
            line_color = QColor(200, 200, 200)
            highlight_color = QColor(100, 100, 240)
            painter.save()

            for level in range(depth):
                is_last, comp_item = ancestors[level]
                lx = indent * level + indent // 2
                highlighted = comp_item is not None and id(comp_item) in self._highlighted_guides
                pen = QPen(highlight_color if highlighted else line_color,
                           2 if highlighted else 1, Qt.PenStyle.SolidLine)
                painter.setPen(pen)

                if level < depth - 1:
                    if not is_last:
                        painter.drawLine(lx, rect.top(), lx, rect.bottom())
                else:
                    if is_last:
                        painter.drawLine(lx, rect.top(), lx, cy)
                    else:
                        painter.drawLine(lx, rect.top(), lx, rect.bottom())
                    painter.drawLine(lx, cy, lx + indent // 2, cy)

            painter.restore()

        # Do NOT call super() - Qt's default arrows are invisible on some themes.
        # Instead draw our own triangles.
        model = self.model()
        if model and model.rowCount(index) > 0:
            # Draw a filled triangle: ▶ (collapsed) or ▼ (expanded)
            expanded = self.isExpanded(index)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setBrush(QColor(55, 65, 81))  # dark gray, always visible
            painter.setPen(Qt.PenStyle.NoPen)
            # Position: right side of branch rect, vertically centered
            sz = 8
            cx = rect.right() - sz - 2
            cy = rect.center().y()
            if expanded:
                # ▼ pointing down
                tri = QPolygonF([
                    QPointF(cx - sz / 2, cy - sz / 3),
                    QPointF(cx + sz / 2, cy - sz / 3),
                    QPointF(cx, cy + sz / 3),
                ])
            else:
                # ▶ pointing right
                tri = QPolygonF([
                    QPointF(cx - sz / 3, cy - sz / 2),
                    QPointF(cx - sz / 3, cy + sz / 2),
                    QPointF(cx + sz / 3, cy),
                ])
            painter.drawPolygon(tri)
            painter.restore()

        # Right tree: draw copy arrow at leftmost edge (against separator)
        if self._side == "right":
            is_copyable = result in (
                ComparisonResult.DIFFERENT,
                ComparisonResult.LEFT_ORPHAN,
                ComparisonResult.RIGHT_ORPHAN,
            )
            if is_copyable:
                arrow_rect = QRect(0, rect.top() + 2, ARROW_BTN_WIDTH - 2, rect.height() - 4)
                vp = self.viewport()
                mouse_pos = vp.mapFromGlobal(QCursor.pos())
                arrow_hovered = arrow_rect.contains(mouse_pos)
                painter.save()
                painter.fillRect(arrow_rect, QColor(191, 219, 254) if arrow_hovered else QColor(219, 234, 254))
                painter.setPen(QPen(QColor(37, 99, 235), 1))
                painter.drawRect(arrow_rect.adjusted(0, 0, -1, -1))
                font = painter.font()
                font.setBold(True)
                font.setPixelSize(max(font.pixelSize(), 11))
                painter.setFont(font)
                painter.drawText(arrow_rect, Qt.AlignmentFlag.AlignCenter, "\u25C0")
                painter.restore()

    # ── Flash on expand/collapse ───────────────────────────────

    def _on_flash_expand(self, index: QModelIndex) -> None:
        self._start_flash(index, include_children=True)

    def _on_flash_collapse(self, index: QModelIndex) -> None:
        self._start_flash(index, include_children=False)

    def _start_flash(self, index: QModelIndex, include_children: bool) -> None:
        self._flash_items.clear()
        item = index.data(ROLE_COMPARISON_ITEM)
        if item is None:
            return
        self._flash_items.add(id(item))
        if include_children:
            self._collect_descendant_ids(item, self._flash_items)
        self._flash_intensity = 1.0
        self._flash_timer.start()
        self.viewport().update()

    def _collect_descendant_ids(self, item, ids: set[int]) -> None:
        for child in item.children:
            ids.add(id(child))
            self._collect_descendant_ids(child, ids)

    def _flash_tick(self) -> None:
        step = FLASH_TICK_MS / FLASH_DURATION_MS
        self._flash_intensity -= step
        if self._flash_intensity <= 0:
            self._flash_intensity = 0.0
            self._flash_items.clear()
            self._flash_timer.stop()
        self.viewport().update()

    def mousePressEvent(self, event) -> None:
        """Detect clicks on tree guide lines to highlight them."""
        index = self.indexAt(event.pos())
        if index.isValid() and event.button() == Qt.MouseButton.LeftButton:
            vrect = self.visualRect(index)
            x = event.pos().x()
            # Guide lines live in the branch area (left of the content rect)
            if x < vrect.left():
                guide_item = self._hit_test_guide(index, x)
                if guide_item is not None:
                    item_id = id(guide_item)
                    if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                        # Ctrl+click: toggle this guide line
                        if item_id in self._highlighted_guides:
                            self._highlighted_guides.discard(item_id)
                        else:
                            self._highlighted_guides.add(item_id)
                    else:
                        # Plain click: clear others, set this one
                        if self._highlighted_guides == {item_id}:
                            self._highlighted_guides.clear()  # click same = deselect
                        else:
                            self._highlighted_guides = {item_id}
                    self.viewport().update()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def _hit_test_guide(self, index: QModelIndex, x: int):
        """Return the ComparisonItem whose guide line was clicked, or None."""
        indent = self.indentation()
        model = self.model()
        if not model or indent <= 0:
            return None

        # Build ancestor list: (ComparisonItem) from outermost to innermost
        ancestors = []
        walk = index
        while walk.parent().isValid():
            parent = walk.parent()
            comp_item = parent.data(ROLE_COMPARISON_ITEM)
            ancestors.append(comp_item)
            walk = parent
        ancestors.reverse()

        # Check which guide line column the click x falls into
        hit_margin = 6  # pixels around the center line
        for level, comp_item in enumerate(ancestors):
            lx = indent * level + indent // 2
            if abs(x - lx) <= hit_margin:
                return comp_item
        return None

    def mouseMoveEvent(self, event) -> None:
        """Repaint so arrow hover highlights update as the cursor moves."""
        self.viewport().update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Handle clicks on the right tree's branch-area copy button."""
        if self._side == "right" and event.button() == Qt.MouseButton.LeftButton:
            pos = event.pos()
            if pos.x() < ARROW_BTN_WIDTH:
                index = self.indexAt(pos)
                if index.isValid():
                    result = index.data(ROLE_RESULT)
                    if result in (ComparisonResult.DIFFERENT, ComparisonResult.LEFT_ORPHAN,
                                  ComparisonResult.RIGHT_ORPHAN):
                        item = index.data(ROLE_COMPARISON_ITEM)
                        if item is not None:
                            self.inline_copy_requested.emit(item, self._side)
                            event.accept()
                            return
        super().mouseReleaseEvent(event)

    def setup_columns(self) -> None:
        header = self.header()
        if header.count() >= 2:
            header.resizeSection(0, 350)
            header.resizeSection(1, 200)

    def set_font_size(self, px: int) -> None:
        if self._font_px == px:
            return
        self._font_px = px
        self._pending_font_px = px
        self._apply_zoom()

    def _apply_zoom(self) -> None:
        px = max(self._pending_font_px, 8)
        self.setStyleSheet(
            f"QTreeView {{ font-size: {px}px; }}"
            f" QTreeView::item {{ height: {px + 11}px; }}"
        )
        self.doItemsLayout()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            new_px = self._pending_font_px
            if delta > 0 and new_px < 28:
                new_px += 1
            elif delta < 0 and new_px > 8:
                new_px -= 1
            else:
                event.accept()
                return
            self._font_px = new_px
            self._pending_font_px = new_px
            self._zoom_timer.start()
            self.zoom_changed.emit(new_px)
            event.accept()
        else:
            super().wheelEvent(event)

    def expand_diffs(self) -> None:
        model = self.model()
        if model:
            self._expand_diffs_recursive(model, QModelIndex())

    def _expand_diffs_recursive(self, model, parent: QModelIndex) -> bool:
        has_diff = False
        for row in range(model.rowCount(parent)):
            index = model.index(row, 0, parent)
            result = index.data(ROLE_RESULT)
            child_has_diff = self._expand_diffs_recursive(model, index)
            if result and result != ComparisonResult.EQUAL:
                has_diff = True
            if child_has_diff:
                has_diff = True
                self.expand(index)
        return has_diff

    def navigate_next_diff(self) -> QModelIndex | None:
        return self._find_diff(self.currentIndex(), forward=True)

    def navigate_prev_diff(self) -> QModelIndex | None:
        return self._find_diff(self.currentIndex(), forward=False)

    def _find_diff(self, start: QModelIndex, forward: bool) -> QModelIndex | None:
        model = self.model()
        if not model:
            return None
        indices = []
        self._collect_visible_indices(model, QModelIndex(), indices)
        if not indices:
            return None
        current_pos = -1
        for i, idx in enumerate(indices):
            if idx == start:
                current_pos = i
                break
        rng = (list(range(current_pos + 1, len(indices))) + list(range(0, current_pos + 1))
               if forward else
               list(range(current_pos - 1, -1, -1)) + list(range(len(indices) - 1, current_pos - 1, -1)))
        for i in rng:
            result = indices[i].data(ROLE_RESULT)
            if result in (ComparisonResult.DIFFERENT, ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN):
                self.setCurrentIndex(indices[i])
                self.scrollTo(indices[i])
                self.diff_navigated.emit(indices[i])
                return indices[i]
        return None

    def _collect_visible_indices(self, model, parent: QModelIndex, result: list) -> None:
        for row in range(model.rowCount(parent)):
            index = model.index(row, 0, parent)
            result.append(index)
            if self.isExpanded(index):
                self._collect_visible_indices(model, index, result)
