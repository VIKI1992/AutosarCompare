"""
Folder Diff View - two-column display of directory comparison results.

Left column shows files from the left directory, right column from the right.
Color-coded rows: red=different, green=left orphan, blue=right orphan, gray=identical.
Each file row shows the number of diffs and orphans inside it.
Double-click a file to open the file diff view.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import shutil

from PySide6.QtCore import QRect, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QPainter, QPen, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu,
    QMessageBox, QProgressBar, QPushButton, QRadioButton, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ..arxml_parser import parse_arxml
from ..comparator import Comparator, ComparisonItem, ComparisonResult
from ..folder_matcher import MatchedFilePair, detect_common_prefix, match_folder_files
from .diff_scrollbar import DiffScrollBar


class FileStatus:
    DIFFERENT = "different"
    UUID_ONLY = "uuid_only"
    LEFT_ONLY = "left_only"
    RIGHT_ONLY = "right_only"
    IDENTICAL = "identical"


# (text color, background color)
STATUS_COLORS = {
    FileStatus.DIFFERENT: (QColor(185, 28, 28), QColor(254, 242, 242)),
    FileStatus.UUID_ONLY: (QColor(133, 100, 4), QColor(254, 252, 232)),
    FileStatus.LEFT_ONLY: (QColor(22, 101, 52), QColor(240, 253, 244)),
    FileStatus.RIGHT_ONLY: (QColor(30, 64, 175), QColor(239, 246, 255)),
    FileStatus.IDENTICAL: (QColor(107, 114, 128), QColor(249, 250, 251)),
}


def _is_uuid_item(item: ComparisonItem) -> bool:
    return item.left_property == "Uuid" or item.right_property == "Uuid"


def _count_comparison(root: ComparisonItem) -> tuple[int, int, int, int]:
    """Count (real_diffs, uuid_diffs, left_orphans, right_orphans).

    UUID-related differences and orphans are counted under *uuid_diffs*
    and excluded from the other counters.
    """
    real_diffs = uuid_diffs = left_orphans = right_orphans = 0

    def walk(item: ComparisonItem):
        nonlocal real_diffs, uuid_diffs, left_orphans, right_orphans
        if item.result == ComparisonResult.DIFFERENT:
            if _is_uuid_item(item):
                uuid_diffs += 1
            else:
                real_diffs += 1
        elif item.result == ComparisonResult.LEFT_ORPHAN:
            if _is_uuid_item(item):
                uuid_diffs += 1
            else:
                left_orphans += 1
        elif item.result == ComparisonResult.RIGHT_ORPHAN:
            if _is_uuid_item(item):
                uuid_diffs += 1
            else:
                right_orphans += 1
        for c in item.children:
            walk(c)

    walk(root)
    return real_diffs, uuid_diffs, left_orphans, right_orphans


_ARROW_W = 26


class _FolderDiffDelegate(QStyledItemDelegate):
    """Draws inline copy-arrow buttons on folder diff tree rows.

    Column 0 (Left): right edge gets a "▶" arrow  (copy to right).
    Column 1 (Right): left edge gets a "◀" arrow  (copy to left).
    Only shown for non-identical, non-directory rows.
    """

    def __init__(self, tree: QTreeWidget, parent=None):
        super().__init__(parent)
        self._tree = tree

    def initStyleOption(self, option: QStyleOptionViewItem, index) -> None:
        super().initStyleOption(option, index)
        option.textElideMode = Qt.TextElideMode.ElideNone

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        item = self._tree.itemFromIndex(index)
        if item is None:
            super().paint(painter, option, index)
            return
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key is None:
            super().paint(painter, option, index)
            return

        # Skip identical rows (gray foreground)
        fg = item.foreground(0).color()
        if fg == QColor(107, 114, 128):
            super().paint(painter, option, index)
            return

        col = index.column()

        if col == 1 and item.text(1):
            # Shift text right to make room for the ◀ arrow on the left edge
            adjusted = QStyleOptionViewItem(option)
            adjusted.rect = QRect(option.rect)
            adjusted.rect.setLeft(option.rect.left() + _ARROW_W)
            super().paint(painter, adjusted, index)
            arrow_r = QRect(option.rect.left() + 2, option.rect.top() + 2,
                            _ARROW_W - 2, option.rect.height() - 4)
            hovered = self._is_mouse_over(arrow_r)
            self._draw_arrow(painter, option, hovered, "\u25C0", at_right=False)
            return

        super().paint(painter, option, index)
        if col == 0 and item.text(0):
            arrow_r = QRect(option.rect.right() - _ARROW_W, option.rect.top() + 2,
                            _ARROW_W - 2, option.rect.height() - 4)
            hovered = self._is_mouse_over(arrow_r)
            self._draw_arrow(painter, option, hovered, "\u25B6", at_right=True)

    def _is_mouse_over(self, rect: QRect) -> bool:
        """Check if the mouse cursor is actually over the given rect in viewport coords."""
        vp = self._tree.viewport()
        mouse_pos = vp.mapFromGlobal(QCursor.pos())
        return rect.contains(mouse_pos)

    def _draw_arrow(self, painter: QPainter, option, hovered: bool, glyph: str, at_right: bool) -> None:
        painter.save()
        try:
            if at_right:
                r = QRect(
                    option.rect.right() - _ARROW_W,
                    option.rect.top() + 2,
                    _ARROW_W - 2,
                    option.rect.height() - 4,
                )
            else:
                r = QRect(
                    option.rect.left() + 2,
                    option.rect.top() + 2,
                    _ARROW_W - 2,
                    option.rect.height() - 4,
                )
            bg = QColor(191, 219, 254) if hovered else QColor(219, 234, 254)
            painter.fillRect(r, bg)
            painter.setPen(QPen(QColor(37, 99, 235), 1))
            painter.drawRect(r.adjusted(0, 0, -1, -1))
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(max(font.pixelSize(), 11))
            painter.setFont(font)
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, glyph)
        finally:
            painter.restore()


class _ZoomableTreeWidget(QTreeWidget):
    """QTreeWidget with Ctrl+scroll zoom and inline copy-arrow click handling."""

    arrow_copy_requested = Signal(str, str)  # canonical_key, direction

    zoom_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        self._font_px = 13
        self._pending_font_px = 13
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.setInterval(50)
        self._zoom_timer.timeout.connect(self._apply_zoom)

    def drawBranches(self, painter: QPainter, rect, index) -> None:
        """Draw tree guide lines and black expand/collapse triangles (matches file diff view)."""
        # Background — use item's background color if set
        item = self.itemFromIndex(index)
        bg = QColor(255, 255, 255)
        if item:
            item_bg = item.background(0)
            if item_bg and item_bg.color().isValid() and item_bg.color() != QColor(0, 0, 0):
                bg = item_bg.color()
        painter.fillRect(rect, bg)

        # Tree guide lines
        indent = self.indentation()
        model = self.model()
        if model and indent > 0:
            ancestors_last: list[bool] = []
            walk = index
            while walk.parent().isValid():
                parent = walk.parent()
                ancestors_last.append(walk.row() == model.rowCount(parent) - 1)
                walk = parent
            ancestors_last.reverse()

            depth = len(ancestors_last)
            cy = rect.center().y()
            painter.save()
            painter.setPen(QPen(QColor(200, 200, 200), 1, Qt.PenStyle.SolidLine))

            for level in range(depth):
                is_last = ancestors_last[level]
                lx = indent * level + indent // 2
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

        # Black expand/collapse triangles
        if model and model.rowCount(index) > 0:
            from PySide6.QtCore import QPointF
            from PySide6.QtGui import QPolygonF
            expanded = self.isExpanded(index)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setBrush(QColor(55, 65, 81))
            painter.setPen(Qt.PenStyle.NoPen)
            sz = 8
            cx = rect.right() - sz - 2
            cy = rect.center().y()
            if expanded:
                tri = QPolygonF([
                    QPointF(cx - sz / 2, cy - sz / 3),
                    QPointF(cx + sz / 2, cy - sz / 3),
                    QPointF(cx, cy + sz / 3),
                ])
            else:
                tri = QPolygonF([
                    QPointF(cx - sz / 3, cy - sz / 2),
                    QPointF(cx - sz / 3, cy + sz / 2),
                    QPointF(cx + sz / 3, cy),
                ])
            painter.drawPolygon(tri)
            painter.restore()

    def mouseMoveEvent(self, event) -> None:
        """Repaint cells under the cursor so arrow hover highlights update."""
        self.viewport().update()
        super().mouseMoveEvent(event)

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
            self._pending_font_px = new_px
            self._zoom_timer.start()
            self.zoom_changed.emit(new_px)
            event.accept()
        else:
            super().wheelEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        pos = event.pos()
        index = self.indexAt(pos)
        if index.isValid():
            item = self.itemFromIndex(index)
            if item is not None:
                key = item.data(0, Qt.ItemDataRole.UserRole)
                if key is not None:
                    # Skip identical (gray)
                    fg = item.foreground(0).color()
                    if fg != QColor(107, 114, 128):
                        col = index.column()
                        rect = self.visualRect(index)
                        if col == 0 and item.text(0):
                            arrow = QRect(
                                rect.right() - _ARROW_W, rect.top() + 2,
                                _ARROW_W - 2, rect.height() - 4,
                            )
                            if arrow.contains(pos):
                                self.arrow_copy_requested.emit(key, "right")
                                event.accept()
                                return
                        elif col == 1 and item.text(1):
                            arrow = QRect(
                                rect.left() + 2, rect.top() + 2,
                                _ARROW_W - 2, rect.height() - 4,
                            )
                            if arrow.contains(pos):
                                self.arrow_copy_requested.emit(key, "left")
                                event.accept()
                                return
        super().mouseReleaseEvent(event)

    def set_font_size(self, px: int) -> None:
        if px == self._font_px:
            return
        self._font_px = px
        self._pending_font_px = px
        self._apply_zoom()

    def _apply_zoom(self) -> None:
        px = max(self._pending_font_px, 8)
        self._font_px = px
        self.setStyleSheet(
            f"QTreeWidget {{ font-size: {px}px; }}"
            f" QTreeWidget::item {{ height: {px + 11}px; }}"
        )
        self.doItemsLayout()


class _CompareWorker(QThread):
    """Background thread that parses and compares file pairs."""

    progress = Signal(int, int)     # current, total
    finished_all = Signal(list)     # list of result tuples

    def __init__(self, pairs: list[MatchedFilePair], parent=None):
        super().__init__(parent)
        self._pairs = pairs

    def run(self) -> None:
        results = []
        total = len(self._pairs)
        for i, pair in enumerate(self._pairs):
            if self.isInterruptionRequested():
                break
            self.progress.emit(i + 1, total)
            results.append(self._compare_pair(pair))
        self.finished_all.emit(results)

    @staticmethod
    def _compare_pair(pair: MatchedFilePair) -> tuple:
        n_diffs = n_uuid = n_left = n_right = 0
        status = FileStatus.IDENTICAL

        if pair.left_abs and pair.right_abs:
            try:
                ld = parse_arxml(str(pair.left_abs))
                rd = parse_arxml(str(pair.right_abs))
                comp = Comparator()
                cmp_root = comp.compare(ld, rd)
                n_diffs, n_uuid, n_left, n_right = _count_comparison(cmp_root)
                if cmp_root.result == ComparisonResult.EQUAL:
                    status = FileStatus.IDENTICAL
                elif n_diffs == 0 and n_left == 0 and n_right == 0 and n_uuid > 0:
                    status = FileStatus.UUID_ONLY
                else:
                    status = FileStatus.DIFFERENT
            except Exception:
                status = FileStatus.DIFFERENT
        elif pair.left_abs:
            status = FileStatus.LEFT_ONLY
        else:
            status = FileStatus.RIGHT_ONLY

        left_name = PurePosixPath(pair.left_rel).name if pair.left_rel else ""
        right_name = PurePosixPath(pair.right_rel).name if pair.right_rel else ""

        return (
            pair.canonical_key, status,
            str(pair.left_abs) if pair.left_abs else "",
            str(pair.right_abs) if pair.right_abs else "",
            left_name, right_name,
            n_diffs, n_uuid, n_left, n_right,
        )


class CopyNameDialog(QDialog):
    """Dialog asking how the copied file should be named."""

    def __init__(
        self,
        source_name: str,
        target_prefix: str,
        source_prefix: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose File Name")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        layout.addWidget(QLabel(f"<b>Copying:</b> {source_name}"))
        layout.addWidget(QLabel("How should the file be named in the target directory?"))

        self._group = QButtonGroup(self)

        # Option 1: keep original name
        self._rb_keep = QRadioButton(f"Keep original name:  {source_name}")
        self._rb_keep.setChecked(True)
        self._group.addButton(self._rb_keep, 0)
        layout.addWidget(self._rb_keep)

        # Option 2: adjust prefix
        adjusted = source_name
        if source_prefix and source_name.startswith(source_prefix):
            adjusted = target_prefix + source_name[len(source_prefix):]
        elif target_prefix:
            adjusted = target_prefix + source_name
        self._adjusted_name = adjusted
        self._rb_adjust = QRadioButton(f"Adjust to target prefix:  {adjusted}")
        self._group.addButton(self._rb_adjust, 1)
        layout.addWidget(self._rb_adjust)

        # Option 3: custom name
        self._rb_custom = QRadioButton("Custom name:")
        self._group.addButton(self._rb_custom, 2)
        custom_row = QHBoxLayout()
        custom_row.addWidget(self._rb_custom)
        self._custom_edit = QLineEdit(source_name)
        self._custom_edit.setEnabled(False)
        custom_row.addWidget(self._custom_edit, 1)
        layout.addLayout(custom_row)

        self._rb_custom.toggled.connect(self._custom_edit.setEnabled)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._source_name = source_name

    def chosen_name(self) -> str:
        checked = self._group.checkedId()
        if checked == 0:
            return self._source_name
        elif checked == 1:
            return self._adjusted_name
        else:
            return self._custom_edit.text().strip() or self._source_name


class FolderDiffView(QWidget):
    """Two-column folder comparison view."""

    file_compare_requested = Signal(str, str)  # left_path, right_path
    stats_changed = Signal(int, int, int, int)  # different, uuid_only, left_only, right_only

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._left_dir = ""
        self._right_dir = ""
        # (rel_path, status, left_abs, right_abs, diffs, left_orphans, right_orphans)
        self._results: list[tuple[str, str, str, str, int, int, int]] = []
        self._counts = {"different": 0, "left_only": 0, "right_only": 0, "identical": 0}
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Directory headers with browse buttons
        path_row = QHBoxLayout()
        path_row.setSpacing(8)

        # Left dir header
        left_frame = QFrame()
        left_frame.setStyleSheet(
            "QFrame { background-color: #d1fae5; border: 1px solid #6ee7b7; border-radius: 3px; }"
        )
        ll = QHBoxLayout(left_frame)
        ll.setContentsMargins(8, 5, 8, 5)
        left_title = QLabel("<b style='color:#065f46;'>Left Directory:</b>")
        ll.addWidget(left_title)
        self._left_path_label = QLabel("No directory selected")
        self._left_path_label.setStyleSheet("color: #065f46; font-size: 11px;")
        self._left_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ll.addWidget(self._left_path_label, 1)
        left_browse = QPushButton("Browse...")
        left_browse.setStyleSheet(
            "QPushButton { background: #065f46; color: white; padding: 3px 10px; "
            "border-radius: 3px; font-size: 11px; } QPushButton:hover { background: #047857; }"
        )
        left_browse.clicked.connect(self._browse_left)
        ll.addWidget(left_browse)
        path_row.addWidget(left_frame, 1)

        # Right dir header
        right_frame = QFrame()
        right_frame.setStyleSheet(
            "QFrame { background-color: #dbeafe; border: 1px solid #93c5fd; border-radius: 3px; }"
        )
        rl = QHBoxLayout(right_frame)
        rl.setContentsMargins(8, 5, 8, 5)
        right_title = QLabel("<b style='color:#1e3a5f;'>Right Directory:</b>")
        rl.addWidget(right_title)
        self._right_path_label = QLabel("No directory selected")
        self._right_path_label.setStyleSheet("color: #1e3a5f; font-size: 11px;")
        self._right_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rl.addWidget(self._right_path_label, 1)
        right_browse = QPushButton("Browse...")
        right_browse.setStyleSheet(
            "QPushButton { background: #1e3a5f; color: white; padding: 3px 10px; "
            "border-radius: 3px; font-size: 11px; } QPushButton:hover { background: #1e40af; }"
        )
        right_browse.clicked.connect(self._browse_right)
        rl.addWidget(right_browse)
        path_row.addWidget(right_frame, 1)

        layout.addLayout(path_row)

        # Prefix stripping row — wrapped in a visible frame
        prefix_frame = QFrame()
        prefix_frame.setStyleSheet(
            "QFrame#prefixFrame { background-color: #f9fafb; border: 1px solid #d1d5db;"
            " border-radius: 3px; }"
            "QFrame#prefixFrame QCheckBox { font-size: 11px; color: #1f2937; }"
            "QFrame#prefixFrame QLabel { font-size: 11px; color: #1f2937; font-weight: bold; }"
        )
        prefix_frame.setObjectName("prefixFrame")
        prefix_row = QHBoxLayout(prefix_frame)
        prefix_row.setContentsMargins(8, 5, 8, 5)
        prefix_row.setSpacing(8)

        self._strip_checkbox = QCheckBox("Strip filename prefixes")
        self._strip_checkbox.toggled.connect(self._on_strip_toggled)
        prefix_row.addWidget(self._strip_checkbox)

        lbl_left = QLabel("Left prefix:")
        prefix_row.addWidget(lbl_left)
        self._left_prefix_edit = QLineEdit()
        self._left_prefix_edit.setPlaceholderText("e.g. Front_ECU_")
        self._left_prefix_edit.setMaximumWidth(200)
        self._left_prefix_edit.setEnabled(False)
        self._left_prefix_edit.setStyleSheet(
            "QLineEdit { font-size: 11px; color: #111827; background: #ffffff;"
            " border: 1px solid #9ca3af; padding: 2px 4px; }"
            "QLineEdit:disabled { color: #6b7280; background: #e5e7eb;"
            " border: 1px solid #d1d5db; }"
        )
        prefix_row.addWidget(self._left_prefix_edit)

        lbl_right = QLabel("Right prefix:")
        prefix_row.addWidget(lbl_right)
        self._right_prefix_edit = QLineEdit()
        self._right_prefix_edit.setPlaceholderText("e.g. Rear_ECU_")
        self._right_prefix_edit.setMaximumWidth(200)
        self._right_prefix_edit.setEnabled(False)
        self._right_prefix_edit.setStyleSheet(
            "QLineEdit { font-size: 11px; color: #111827; background: #ffffff;"
            " border: 1px solid #9ca3af; padding: 2px 4px; }"
            "QLineEdit:disabled { color: #6b7280; background: #e5e7eb;"
            " border: 1px solid #d1d5db; }"
        )
        prefix_row.addWidget(self._right_prefix_edit)

        self._auto_detect_btn = QPushButton("Auto-Detect")
        self._auto_detect_btn.setEnabled(False)
        self._auto_detect_btn.setStyleSheet(
            "QPushButton { background: #6b7280; color: white; padding: 3px 10px; "
            "border-radius: 3px; font-size: 11px; } QPushButton:hover { background: #4b5563; }"
            "QPushButton:disabled { background: #d1d5db; color: #9ca3af; }"
        )
        self._auto_detect_btn.clicked.connect(self._auto_detect_prefixes)
        prefix_row.addWidget(self._auto_detect_btn)

        prefix_row.addStretch()
        layout.addWidget(prefix_frame)

        # Compare button
        action_row = QHBoxLayout()
        self._compare_btn = QPushButton("Compare Directories")
        self._compare_btn.setEnabled(False)
        self._compare_btn.setStyleSheet(
            "QPushButton { background-color: #2563eb; color: white; padding: 6px 16px; "
            "border-radius: 4px; font-weight: bold; }"
            "QPushButton:hover { background-color: #1d4ed8; }"
            "QPushButton:disabled { background-color: #93c5fd; color: #dbeafe; }"
        )
        self._compare_btn.clicked.connect(self._run_compare)
        action_row.addWidget(self._compare_btn)
        action_row.addStretch()
        layout.addLayout(action_row)

        # Progress row (hidden until compare starts)
        self._progress_row = QWidget()
        prog_layout = QHBoxLayout(self._progress_row)
        prog_layout.setContentsMargins(0, 0, 0, 0)
        prog_layout.setSpacing(8)
        self._progress_label = QLabel("Comparing...")
        self._progress_label.setStyleSheet("font-size: 11px; color: #1f2937;")
        prog_layout.addWidget(self._progress_label)
        self._progress_bar = QProgressBar()
        self._progress_bar.setStyleSheet(
            "QProgressBar { border: 1px solid #d1d5db; border-radius: 3px;"
            " background: #f3f4f6; height: 18px; text-align: center; font-size: 11px; }"
            "QProgressBar::chunk { background: #2563eb; border-radius: 2px; }"
        )
        prog_layout.addWidget(self._progress_bar, 1)
        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.setStyleSheet(
            "QPushButton { background: #dc2626; color: white; padding: 3px 12px;"
            " border-radius: 3px; font-size: 11px; }"
            "QPushButton:hover { background: #b91c1c; }"
        )
        prog_layout.addWidget(self._cancel_btn)
        self._progress_row.setVisible(False)
        layout.addWidget(self._progress_row)

        self._worker: _CompareWorker | None = None

        # Two-column tree: Left File | Right File
        self._tree = _ZoomableTreeWidget()
        self._tree.setColumnCount(2)
        self._tree.setHeaderLabels(["Left", "Right"])
        self._tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._tree.header().setStretchLastSection(False)
        self._tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._folder_diff_sb = DiffScrollBar(self._tree)
        self._tree.setVerticalScrollBar(self._folder_diff_sb)
        self._tree.setRootIsDecorated(True)
        self._tree.setAnimated(True)
        self._tree.setIndentation(20)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setMouseTracking(True)
        self._delegate = _FolderDiffDelegate(self._tree, parent=self._tree)
        self._tree.setItemDelegate(self._delegate)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.arrow_copy_requested.connect(self._on_arrow_copy)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._tree, 1)

    def _browse_left(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Left Directory", self._left_dir)
        if path:
            self._left_dir = path
            count = len(list(Path(path).rglob("*.arxml")))
            self._left_path_label.setText(f"{path}  ({count} .arxml)")
            self._update_compare_btn()

    def _browse_right(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Right Directory", self._right_dir)
        if path:
            self._right_dir = path
            count = len(list(Path(path).rglob("*.arxml")))
            self._right_path_label.setText(f"{path}  ({count} .arxml)")
            self._update_compare_btn()

    def _update_compare_btn(self) -> None:
        self._compare_btn.setEnabled(bool(self._left_dir) and bool(self._right_dir))

    def _on_strip_toggled(self, checked: bool) -> None:
        self._left_prefix_edit.setEnabled(checked)
        self._right_prefix_edit.setEnabled(checked)
        self._auto_detect_btn.setEnabled(checked)

    def _auto_detect_prefixes(self) -> None:
        if self._left_dir:
            lp = detect_common_prefix(Path(self._left_dir), recursive=True)
            self._left_prefix_edit.setText(lp)
        if self._right_dir:
            rp = detect_common_prefix(Path(self._right_dir), recursive=True)
            self._right_prefix_edit.setText(rp)

    def set_directories(self, left_dir: str, right_dir: str,
                        left_prefix: str = "", right_prefix: str = "") -> None:
        self._left_dir = left_dir
        self._right_dir = right_dir
        lc = len(list(Path(left_dir).rglob("*.arxml")))
        rc = len(list(Path(right_dir).rglob("*.arxml")))
        self._left_path_label.setText(f"{left_dir}  ({lc} .arxml)")
        self._right_path_label.setText(f"{right_dir}  ({rc} .arxml)")
        if left_prefix or right_prefix:
            self._strip_checkbox.setChecked(True)
            self._left_prefix_edit.setText(left_prefix)
            self._right_prefix_edit.setText(right_prefix)
        self._compare_btn.setEnabled(True)
        self._run_compare()

    def refresh(self) -> None:
        """Re-run the comparison (called after saving files in file diff view)."""
        if self._left_dir and self._right_dir:
            self._run_compare()

    def refresh_file_pair(self, left_path: str, right_path: str) -> None:
        """Re-diff a single file pair after it was saved in a file diff tab.

        Looks up the row in _results by absolute paths and updates only that
        row — no full folder re-compare. No-op if the pair is not in this view.
        """
        if not self._results:
            return
        for r in self._results:
            if r[2] == left_path and r[3] == right_path:
                self._update_single_row(r[0])
                self._update_folder_scrollbar_markers()
                return

    def _run_compare(self) -> None:
        # Prevent double-start
        if self._worker is not None and self._worker.isRunning():
            return

        left_root = Path(self._left_dir)
        right_root = Path(self._right_dir)

        left_prefix = ""
        right_prefix = ""
        if self._strip_checkbox.isChecked():
            left_prefix = self._left_prefix_edit.text().strip()
            right_prefix = self._right_prefix_edit.text().strip()

        pairs = match_folder_files(
            left_root, right_root,
            left_prefix=left_prefix,
            right_prefix=right_prefix,
            recursive=True,
        )

        # Clear previous results
        self._results.clear()
        self._tree.clear()
        self._counts = {"different": 0, "uuid_only": 0, "left_only": 0, "right_only": 0, "identical": 0}

        if not pairs:
            return

        # Show progress, disable controls
        self._progress_bar.setRange(0, len(pairs))
        self._progress_bar.setValue(0)
        self._progress_label.setText(f"Comparing 0/{len(pairs)}...")
        self._progress_row.setVisible(True)
        self._compare_btn.setEnabled(False)

        # Start background worker
        self._worker = _CompareWorker(pairs, parent=self)
        self._worker.progress.connect(self._on_compare_progress)
        self._worker.finished_all.connect(self._on_compare_finished)
        self._cancel_btn.clicked.connect(self._worker.requestInterruption)
        self._worker.start()

    def _on_compare_progress(self, current: int, total: int) -> None:
        self._progress_bar.setValue(current)
        self._progress_label.setText(f"Comparing {current}/{total}...")

    def _on_compare_finished(self, results: list[tuple]) -> None:
        # Hide progress, re-enable controls
        self._progress_row.setVisible(False)
        self._compare_btn.setEnabled(True)
        self._worker = None

        # Store results and compute counts
        self._results = list(results)
        self._counts = {"different": 0, "uuid_only": 0, "left_only": 0, "right_only": 0, "identical": 0}
        for r in self._results:
            status = r[1]
            if status in self._counts:
                self._counts[status] += 1

        # Build tree
        self._tree.clear()
        dir_items: dict[str, QTreeWidgetItem] = {}

        for r in self._results:
            canonical_key, status = r[0], r[1]
            left_name, right_name = r[4], r[5]
            n_diffs, n_uuid, n_left, n_right = r[6], r[7], r[8], r[9]

            parts = PurePosixPath(canonical_key)
            parent_dir = str(parts.parent)
            parent_item = self._ensure_dir(parent_dir, dir_items) if parent_dir != "." else None

            item = QTreeWidgetItem()
            item.setData(0, Qt.ItemDataRole.UserRole, canonical_key)
            self._style_tree_item(item, status, left_name, right_name,
                                  n_diffs, n_uuid, n_left, n_right)

            if parent_item:
                parent_item.addChild(item)
            else:
                self._tree.addTopLevelItem(item)

        self._tree.expandAll()
        self._color_dirs(dir_items)

        # Size columns to fit content, with a minimum of half the viewport
        self._tree.resizeColumnToContents(0)
        self._tree.resizeColumnToContents(1)
        total = self._tree.viewport().width()
        if total > 0:
            half = total // 2
            if self._tree.columnWidth(0) < half:
                self._tree.setColumnWidth(0, half)
            if self._tree.columnWidth(1) < half:
                self._tree.setColumnWidth(1, half)

        self.stats_changed.emit(
            self._counts["different"], self._counts["uuid_only"],
            self._counts["left_only"], self._counts["right_only"]
        )
        self._update_folder_scrollbar_markers()

    def _update_folder_scrollbar_markers(self) -> None:
        """Build diff markers for folder scrollbar from results."""
        if not self._results:
            self._folder_diff_sb.set_markers([])
            return
        _FOLDER_MARKER_COLORS = {
            FileStatus.DIFFERENT: QColor(220, 38, 38),
            FileStatus.UUID_ONLY: QColor(234, 179, 8),
            FileStatus.LEFT_ONLY: QColor(22, 163, 74),
            FileStatus.RIGHT_ONLY: QColor(59, 130, 246),
        }
        total = len(self._results)
        markers = []
        for i, r in enumerate(self._results):
            color = _FOLDER_MARKER_COLORS.get(r[1])
            if color is not None:
                markers.append((i / total, color))
        self._folder_diff_sb.set_markers(markers)

    def _ensure_dir(self, dir_path: str, items: dict[str, QTreeWidgetItem]) -> QTreeWidgetItem:
        if dir_path in items:
            return items[dir_path]
        parts = PurePosixPath(dir_path)
        parent = self._ensure_dir(str(parts.parent), items) if str(parts.parent) not in (".", dir_path) else None

        item = QTreeWidgetItem()
        item.setText(0, parts.name)
        item.setText(1, parts.name)
        for c in (0, 1):
            item.setForeground(c, QColor(55, 65, 81))
            f = item.font(c)
            f.setBold(True)
            item.setFont(c, f)

        if parent:
            parent.addChild(item)
        else:
            self._tree.addTopLevelItem(item)
        items[dir_path] = item
        return item

    def _color_dirs(self, items: dict[str, QTreeWidgetItem]) -> None:
        for item in items.values():
            has_real_diff = False
            has_uuid_only = False
            for i in range(item.childCount()):
                child = item.child(i)
                rel = child.data(0, Qt.ItemDataRole.UserRole)
                if rel:
                    for r in self._results:
                        if r[0] == rel:
                            if r[1] in (FileStatus.DIFFERENT, FileStatus.LEFT_ONLY, FileStatus.RIGHT_ONLY):
                                has_real_diff = True
                            elif r[1] == FileStatus.UUID_ONLY:
                                has_uuid_only = True
                            break
                # Check if child dir has colored children (recursive)
                if child.childCount() > 0:
                    child_fg_red = child.foreground(0).color().red()
                    if child_fg_red > 150:
                        has_real_diff = True
                    elif child_fg_red > 100 and child.background(0).color().green() > 240:
                        has_uuid_only = True
                if has_real_diff:
                    break
            if has_real_diff:
                for c in (0, 1):
                    item.setForeground(c, QColor(185, 28, 28))
                    item.setBackground(c, QColor(254, 249, 245))
            elif has_uuid_only:
                for c in (0, 1):
                    item.setForeground(c, QColor(133, 100, 4))
                    item.setBackground(c, QColor(254, 252, 232))

    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        rel = item.data(0, Qt.ItemDataRole.UserRole)
        if rel is None:
            return
        for name, status, lp, rp, *_ in self._results:
            if name == rel and status in (FileStatus.DIFFERENT, FileStatus.UUID_ONLY) and lp and rp:
                self.file_compare_requested.emit(lp, rp)
                return

    def _on_arrow_copy(self, canonical_key: str, direction: str) -> None:
        """Handle inline arrow button click."""
        result = None
        for r in self._results:
            if r[0] == canonical_key:
                result = r
                break
        if result is None:
            return

        status = result[1]
        left_abs = result[2]
        right_abs = result[3]
        left_name = result[4]
        right_name = result[5]

        if direction == "right":
            if status in (FileStatus.DIFFERENT, FileStatus.UUID_ONLY, FileStatus.IDENTICAL):
                self._copy_file("right", left_abs, right_abs, left_name, right_name, canonical_key)
            elif status == FileStatus.LEFT_ONLY:
                self._copy_orphan("right", left_abs, left_name, canonical_key)
        else:  # left
            if status in (FileStatus.DIFFERENT, FileStatus.UUID_ONLY, FileStatus.IDENTICAL):
                self._copy_file("left", right_abs, left_abs, right_name, left_name, canonical_key)
            elif status == FileStatus.RIGHT_ONLY:
                self._copy_orphan("left", right_abs, right_name, canonical_key)

    def _on_context_menu(self, pos) -> None:
        item = self._tree.itemAt(pos)
        if item is None:
            return
        rel = item.data(0, Qt.ItemDataRole.UserRole)
        if rel is None:
            return

        result = None
        for r in self._results:
            if r[0] == rel:
                result = r
                break
        if result is None:
            return

        status = result[1]
        left_abs = result[2]
        right_abs = result[3]
        left_name = result[4]
        right_name = result[5]

        menu = QMenu(self)
        key = rel

        if status in (FileStatus.DIFFERENT, FileStatus.UUID_ONLY, FileStatus.IDENTICAL):
            menu.addAction(
                f"\u2192 Copy to Right (overwrite)",
                lambda: self._copy_file("right", left_abs, right_abs, left_name, right_name, key),
            )
            menu.addAction(
                f"\u2190 Copy to Left (overwrite)",
                lambda: self._copy_file("left", right_abs, left_abs, right_name, left_name, key),
            )
        elif status == FileStatus.LEFT_ONLY:
            menu.addAction(
                f"\u2192 Copy to Right",
                lambda: self._copy_orphan("right", left_abs, left_name, key),
            )
        elif status == FileStatus.RIGHT_ONLY:
            menu.addAction(
                f"\u2190 Copy to Left",
                lambda: self._copy_orphan("left", right_abs, right_name, key),
            )

        if not menu.isEmpty():
            menu.exec(self._tree.viewport().mapToGlobal(pos))

    def _copy_file(self, direction: str, src_abs: str, dst_abs: str,
                   src_name: str, dst_name: str, canonical_key: str = "") -> None:
        """Copy a file that exists on both sides (overwrite)."""
        if not src_abs or not dst_abs:
            return

        src_path = Path(src_abs)
        dst_path = Path(dst_abs)

        # If names differ (prefix stripping), ask for target name
        if src_name != dst_name:
            chosen = self._ask_copy_name(direction, src_name, dst_name)
            if chosen is None:
                return  # cancelled
            dst_path = dst_path.parent / chosen

        try:
            shutil.copy2(src_path, dst_path)
            self.statusBar_msg(f"Copied to: {dst_path}")
            if canonical_key:
                self._update_single_row(canonical_key, dst_path=str(dst_path), direction=direction)
            else:
                self._run_compare()
        except Exception as e:
            QMessageBox.critical(self, "Copy Failed", str(e))

    def _copy_orphan(self, direction: str, src_abs: str, src_name: str,
                     canonical_key: str = "") -> None:
        """Copy an orphan file to the other directory."""
        if not src_abs:
            return

        src_path = Path(src_abs)
        # Determine target directory root and relative subdir
        if direction == "right":
            target_root = Path(self._right_dir)
            src_root = Path(self._left_dir)
        else:
            target_root = Path(self._left_dir)
            src_root = Path(self._right_dir)

        try:
            rel_dir = src_path.parent.relative_to(src_root)
        except ValueError:
            rel_dir = Path(".")

        target_dir = target_root / rel_dir
        dst_name = src_name

        # Check if prefix stripping is active — ask for target name
        left_prefix = ""
        right_prefix = ""
        if self._strip_checkbox.isChecked():
            left_prefix = self._left_prefix_edit.text().strip()
            right_prefix = self._right_prefix_edit.text().strip()

        if left_prefix or right_prefix:
            chosen = self._ask_copy_name(direction, src_name, "")
            if chosen is None:
                return
            dst_name = chosen

        dst_path = target_dir / dst_name

        if dst_path.exists():
            answer = QMessageBox.question(
                self, "File Exists",
                f"'{dst_path.name}' already exists in the target directory.\nOverwrite?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            self.statusBar_msg(f"Copied to: {dst_path}")
            if canonical_key:
                self._update_single_row(canonical_key, dst_path=str(dst_path), direction=direction)
            else:
                self._run_compare()
        except Exception as e:
            QMessageBox.critical(self, "Copy Failed", str(e))

    def statusBar_msg(self, msg: str) -> None:
        """Show a brief status message (if parent has a status bar)."""
        parent = self.window()
        if hasattr(parent, "statusBar"):
            parent.statusBar().showMessage(msg, 4000)

    def _update_single_row(self, canonical_key: str, dst_path: str = "",
                           direction: str = "") -> None:
        """Re-diff a single file pair and update its tree row without full re-compare."""
        # Find the result index
        idx = None
        for i, r in enumerate(self._results):
            if r[0] == canonical_key:
                idx = i
                break
        if idx is None:
            return

        old = self._results[idx]
        old_status = old[1]
        left_abs = old[2]
        right_abs = old[3]
        left_name = old[4]
        right_name = old[5]

        # For orphan copies, the destination now exists — update paths
        if old_status == FileStatus.LEFT_ONLY and direction == "right" and dst_path:
            right_abs = dst_path
            right_name = Path(dst_path).name
        elif old_status == FileStatus.RIGHT_ONLY and direction == "left" and dst_path:
            left_abs = dst_path
            left_name = Path(dst_path).name

        # Re-diff just this pair
        n_diffs = n_uuid = n_left = n_right = 0
        if left_abs and right_abs:
            try:
                ld = parse_arxml(left_abs)
                rd = parse_arxml(right_abs)
                comp = Comparator()
                cmp_root = comp.compare(ld, rd)
                n_diffs, n_uuid, n_left, n_right = _count_comparison(cmp_root)
                if cmp_root.result == ComparisonResult.EQUAL:
                    status = FileStatus.IDENTICAL
                elif n_diffs == 0 and n_left == 0 and n_right == 0 and n_uuid > 0:
                    status = FileStatus.UUID_ONLY
                else:
                    status = FileStatus.DIFFERENT
            except Exception:
                status = FileStatus.DIFFERENT
        elif left_abs:
            status = FileStatus.LEFT_ONLY
        else:
            status = FileStatus.RIGHT_ONLY

        # Update counts
        if old_status in self._counts:
            self._counts[old_status] = max(0, self._counts[old_status] - 1)
        if status in self._counts:
            self._counts[status] = self._counts.get(status, 0) + 1

        # Update result tuple
        self._results[idx] = (
            canonical_key, status, left_abs, right_abs,
            left_name, right_name, n_diffs, n_uuid, n_left, n_right,
        )

        # Find and update tree item
        tree_item = self._find_tree_item(canonical_key)
        if tree_item:
            self._style_tree_item(tree_item, status, left_name, right_name,
                                  n_diffs, n_uuid, n_left, n_right)

        self.stats_changed.emit(
            self._counts.get("different", 0), self._counts.get("uuid_only", 0),
            self._counts.get("left_only", 0), self._counts.get("right_only", 0),
        )

    def _find_tree_item(self, canonical_key: str) -> QTreeWidgetItem | None:
        """Find a tree item by its canonical key stored in UserRole."""
        def walk(parent_item):
            for i in range(parent_item.childCount()):
                child = parent_item.child(i)
                if child.data(0, Qt.ItemDataRole.UserRole) == canonical_key:
                    return child
                found = walk(child)
                if found:
                    return found
            return None
        for i in range(self._tree.topLevelItemCount()):
            top = self._tree.topLevelItem(i)
            if top.data(0, Qt.ItemDataRole.UserRole) == canonical_key:
                return top
            found = walk(top)
            if found:
                return found
        return None

    def _style_tree_item(self, item: QTreeWidgetItem, status: str,
                         left_name: str, right_name: str,
                         n_diffs: int, n_uuid: int, n_left: int, n_right: int) -> None:
        """Apply status-based styling to a single tree item."""
        fg, bg = STATUS_COLORS[status]

        # Reset bold
        for c in (0, 1):
            f = item.font(c)
            f.setBold(False)
            item.setFont(c, f)

        if status == FileStatus.DIFFERENT:
            detail = []
            if n_diffs:
                detail.append(f"{n_diffs} diffs")
            if n_uuid:
                detail.append(f"{n_uuid} UUID diffs")
            if n_left:
                detail.append(f"{n_left} L-orphans")
            if n_right:
                detail.append(f"{n_right} R-orphans")
            suffix = f"  ({', '.join(detail)})" if detail else ""
            item.setText(0, f"{left_name}{suffix}")
            item.setText(1, f"{right_name}{suffix}")
            for c in (0, 1):
                item.setForeground(c, fg)
                item.setBackground(c, bg)
                f = item.font(c)
                f.setBold(True)
                item.setFont(c, f)
        elif status == FileStatus.UUID_ONLY:
            suffix = f"  ({n_uuid} UUID diffs)"
            item.setText(0, f"{left_name}{suffix}")
            item.setText(1, f"{right_name}{suffix}")
            for c in (0, 1):
                item.setForeground(c, fg)
                item.setBackground(c, bg)
        elif status == FileStatus.LEFT_ONLY:
            item.setText(0, left_name)
            item.setText(1, "")
            item.setForeground(0, fg)
            item.setBackground(0, bg)
            item.setBackground(1, QColor(249, 250, 251))
        elif status == FileStatus.RIGHT_ONLY:
            item.setText(0, "")
            item.setText(1, right_name)
            item.setForeground(1, fg)
            item.setBackground(1, bg)
            item.setBackground(0, QColor(249, 250, 251))
        else:  # IDENTICAL
            item.setText(0, left_name)
            item.setText(1, right_name)
            for c in (0, 1):
                item.setForeground(c, fg)
                item.setBackground(c, bg)

    def _ask_copy_name(self, direction: str, src_name: str, dst_name: str) -> str | None:
        """Show the naming dialog. Returns chosen name or None if cancelled."""
        left_prefix = self._left_prefix_edit.text().strip() if self._strip_checkbox.isChecked() else ""
        right_prefix = self._right_prefix_edit.text().strip() if self._strip_checkbox.isChecked() else ""

        if direction == "right":
            target_prefix = right_prefix
            source_prefix = left_prefix
        else:
            target_prefix = left_prefix
            source_prefix = right_prefix

        dlg = CopyNameDialog(src_name, target_prefix, source_prefix, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            name = dlg.chosen_name()
            if name:
                return name
        return None

    @property
    def counts(self) -> dict[str, int]:
        return dict(self._counts)
