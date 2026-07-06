"""
Self-contained file diff widget.

Each instance owns its own comparison state, models, trees, merge engine,
and file watcher. Multiple instances can coexist as tabs in the main window.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, QModelIndex, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QUndoStack
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from ..arxml_parser import parse_arxml
from ..arxml_writer import write_arxml
from ..autosar_model import AutosarFile
from ..comparator import Comparator, ComparisonItem, ComparisonResult
from ..diff_report import save_diff_report
from ..merge_engine import MergeEngine
from ..merge_report import save_merge_report
from ..validator import validate_arxml
from ..rule_engine import RuleBasedMergeEngine
from ..rule_parser import CopyKind, parse_ruleset
from .comparison_model import ComparisonFilterProxy, SideComparisonModel, ROLE_COMPARISON_ITEM
from .comparison_tree import ComparisonTreeView
from .diff_scrollbar import DiffScrollBar
from .log_panel import LogPanel
from .search_panel import SearchPanel

logger = logging.getLogger(__name__)

DEFAULT_FONT_SIZE = 13


class FilePathHeader(QFrame):
    """Header bar showing the full file path above a comparison pane."""

    def __init__(self, side: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)

        self._side_label = QLabel(f"{side}:")
        self._side_label.setStyleSheet("font-weight: bold; color: #374151; font-size: 11px;")
        layout.addWidget(self._side_label)

        self._path_label = QLabel("No file loaded")
        self._path_label.setStyleSheet("color: #6b7280; font-size: 11px;")
        self._path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._path_label, 1)

        bg = "#f0fdf4" if side == "Left" else "#eff6ff"
        border = "#86efac" if side == "Left" else "#93c5fd"
        self.setStyleSheet(
            f"FilePathHeader {{ background-color: {bg}; border: 1px solid {border}; border-radius: 3px; }}"
        )

    def set_path(self, path: str) -> None:
        self._path_label.setText(path)
        self._path_label.setToolTip(path)
        self._path_label.setStyleSheet("color: #1f2937; font-size: 11px;")


class FileDiffWidget(QWidget):
    """Self-contained file comparison widget. Owns all state for one diff."""

    dirty_changed = Signal()
    stats_changed = Signal(dict)
    title_changed = Signal(str)
    files_saved = Signal(str, str)  # left_path, right_path

    def __init__(self, left_path: str, right_path: str,
                 log_enabled: bool = False, font_size: int = DEFAULT_FONT_SIZE,
                 parent: QWidget | None = None):
        super().__init__(parent)

        self._left_file: Optional[AutosarFile] = None
        self._right_file: Optional[AutosarFile] = None
        self._left_path = left_path
        self._right_path = right_path
        self._comparison_root: Optional[ComparisonItem] = None
        self._merge_engine: Optional[MergeEngine] = None
        self._merge_count = 0
        self._left_dirty = False
        self._right_dirty = False
        self._filter_mode = "all"
        self._font_size = font_size
        self._log_enabled = log_enabled
        self._skip_uuids = False
        self._undo_stack = QUndoStack(self)
        self._search_matches: list[tuple] = []  # (tree, QModelIndex)
        self._search_match_idx: int = -1
        self._file_watcher = QFileSystemWatcher(self)
        self._file_watcher.fileChanged.connect(self._on_file_changed_externally)

        self._left_model = SideComparisonModel("left", self)
        self._right_model = SideComparisonModel("right", self)
        self._left_model.value_edited.connect(lambda side: self._on_value_edited(side))
        self._right_model.value_edited.connect(lambda side: self._on_value_edited(side))
        self._left_proxy = ComparisonFilterProxy(self)
        self._left_proxy.setSourceModel(self._left_model)
        self._right_proxy = ComparisonFilterProxy(self)
        self._right_proxy.setSourceModel(self._right_model)

        self._setup_ui()
        self._load_and_compare()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self._left_header = FilePathHeader("Left")
        self._right_header = FilePathHeader("Right")
        path_row.addWidget(self._left_header, 1)
        path_row.addWidget(self._right_header, 1)
        layout.addLayout(path_row)

        self._splitter = QSplitter(Qt.Orientation.Horizontal)

        self._left_tree = ComparisonTreeView(side="left", parent=self)
        self._left_tree.setModel(self._left_proxy)
        self._left_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._left_diff_sb = DiffScrollBar(self._left_tree)
        self._left_tree.setVerticalScrollBar(self._left_diff_sb)
        self._left_tree.header().setStretchLastSection(True)

        self._right_tree = ComparisonTreeView(side="right", parent=self)
        self._right_tree.setModel(self._right_proxy)
        self._right_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._right_diff_sb = DiffScrollBar(self._right_tree)
        self._right_tree.setVerticalScrollBar(self._right_diff_sb)
        self._right_tree.header().setStretchLastSection(True)

        self._splitter.addWidget(self._left_tree)
        self._splitter.addWidget(self._right_tree)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 1)

        # Bottom panel: Search + Log tabs inside a vertical splitter
        self._search_panel = SearchPanel(self)
        self._search_panel.search_requested.connect(self._do_search_all)
        self._search_panel.navigate.connect(self._on_search_navigate)
        self._search_panel.select_all_matches.connect(self._on_select_all_matches)
        self._search_panel.copy_right_requested.connect(lambda: self._copy_matches("right"))
        self._search_panel.copy_left_requested.connect(lambda: self._copy_matches("left"))
        self._search_panel.close_requested.connect(self._close_bottom_panel)

        self._log_panel = LogPanel(self)

        self._bottom_tabs = QTabWidget()
        self._bottom_tabs.addTab(self._search_panel, "Search")
        self._bottom_tabs.addTab(self._log_panel, "Log")

        self._vsplitter = QSplitter(Qt.Orientation.Vertical)
        self._vsplitter.addWidget(self._splitter)
        self._vsplitter.addWidget(self._bottom_tabs)
        self._vsplitter.setStretchFactor(0, 4)
        self._vsplitter.setStretchFactor(1, 1)
        layout.addWidget(self._vsplitter, 1)

        # Sync scrolling
        self._left_tree.verticalScrollBar().valueChanged.connect(
            self._right_tree.verticalScrollBar().setValue)
        self._right_tree.verticalScrollBar().valueChanged.connect(
            self._left_tree.verticalScrollBar().setValue)

        # Sync expand/collapse
        self._left_tree.expanded.connect(lambda idx: self._sync_expand(idx, "left"))
        self._left_tree.collapsed.connect(lambda idx: self._sync_collapse(idx, "left"))
        self._right_tree.expanded.connect(lambda idx: self._sync_expand(idx, "right"))
        self._right_tree.collapsed.connect(lambda idx: self._sync_collapse(idx, "right"))

        # Sync zoom
        self._left_tree.zoom_changed.connect(self._on_zoom_from_tree)
        self._right_tree.zoom_changed.connect(self._on_zoom_from_tree)

        # Inline copy arrows
        self._left_tree.inline_copy_requested.connect(self._on_inline_copy)
        self._right_tree.inline_copy_requested.connect(self._on_inline_copy)

    # ── Properties ───────────────────────────────────────────

    @property
    def left_path(self) -> str:
        return self._left_path

    @property
    def right_path(self) -> str:
        return self._right_path

    @property
    def is_dirty(self) -> bool:
        return self._left_dirty or self._right_dirty

    @property
    def is_left_dirty(self) -> bool:
        return self._left_dirty

    @property
    def is_right_dirty(self) -> bool:
        return self._right_dirty

    @property
    def merge_count(self) -> int:
        return self._merge_count

    @property
    def filter_mode(self) -> str:
        return self._filter_mode

    @property
    def font_size(self) -> int:
        return self._font_size

    @property
    def skip_uuids(self) -> bool:
        return self._skip_uuids

    @skip_uuids.setter
    def skip_uuids(self, value: bool) -> None:
        if self._skip_uuids == value:
            return
        self._skip_uuids = value
        self._left_proxy.set_skip_uuids(value)
        self._right_proxy.set_skip_uuids(value)
        self._emit_stats()
        self._update_scrollbar_markers()
        # Re-run any active search since the visible row set changed
        if self._search_panel.search_text:
            self._do_search_all()

    def _on_value_edited(self, side: str) -> None:
        """Called when a value is edited inline in the tree."""
        if side == "left":
            self._left_dirty = True
        else:
            self._right_dirty = True
        self._merge_count += 1
        self._refresh_after_merge()

    def tab_title(self) -> str:
        name = Path(self._left_path).name if self._left_path else "Untitled"
        prefix = "* " if self.is_dirty else ""
        return f"{prefix}{name}"

    # ── Load & Compare ───────────────────────────────────────

    def _load_and_compare(self) -> None:
        try:
            QApplication.processEvents()
            self._left_file = parse_arxml(self._left_path)
            self._right_file = parse_arxml(self._right_path)

            for p in [self._left_path, self._right_path]:
                vr = validate_arxml(p)
                if not vr.valid:
                    logger.warning("Schema validation issue in %s: %s", p, vr.messages[0])

            comparator = Comparator()
            self._comparison_root = comparator.compare(self._left_file, self._right_file)
            self._merge_engine = MergeEngine(self._left_file, self._right_file)
            self._merge_count = 0
            self._left_dirty = False
            self._right_dirty = False

            self._left_model.set_comparison(self._comparison_root)
            self._right_model.set_comparison(self._comparison_root)

            self._left_tree.setup_columns()
            self._right_tree.setup_columns()

            self._left_header.set_path(self._left_path)
            self._right_header.set_path(self._right_path)

            # Watch files
            watched = self._file_watcher.files()
            if watched:
                self._file_watcher.removePaths(watched)
            self._file_watcher.addPath(self._left_path)
            if self._left_path != self._right_path:
                self._file_watcher.addPath(self._right_path)

            # Auto-expand root and first children
            for tree, proxy in [(self._left_tree, self._left_proxy),
                                (self._right_tree, self._right_proxy)]:
                root_idx = proxy.index(0, 0)
                if root_idx.isValid():
                    tree.expand(root_idx)
                    for i in range(proxy.rowCount(root_idx)):
                        child = proxy.index(i, 0, root_idx)
                        if child.isValid():
                            tree.expand(child)

            self._left_tree.set_font_size(self._font_size)
            self._right_tree.set_font_size(self._font_size)
            self._emit_stats()
            self._update_scrollbar_markers()
            stats = self.get_stats()
            self._log_panel.log(
                f"Comparison loaded: {stats['diffs']} diffs, "
                f"{stats['left_orphans']} L-orphans, {stats['right_orphans']} R-orphans", "info")
            self.dirty_changed.emit()
            self.title_changed.emit(self.tab_title())
        except Exception as e:
            self._log_panel.log(f"Comparison failed: {e}", "error")
            QMessageBox.critical(self, "Error", f"Failed to compare files:\n{e}")

    # ── Sync ─────────────────────────────────────────────────

    def _sync_expand(self, index, source: str) -> None:
        other = self._right_tree if source == "left" else self._left_tree
        other_model = self._right_model if source == "left" else self._left_model
        other_proxy = self._right_proxy if source == "left" else self._left_proxy
        src_proxy = self._left_proxy if source == "left" else self._right_proxy
        src_source = src_proxy.mapToSource(index)
        item = src_source.data(ROLE_COMPARISON_ITEM) if src_source.isValid() else None
        if item is None:
            return
        target = other_model.index_for_item(item)
        if target is not None and target.isValid():
            proxy_idx = other_proxy.mapFromSource(target)
            if proxy_idx.isValid():
                other.expand(proxy_idx)

    def _sync_collapse(self, index, source: str) -> None:
        other = self._right_tree if source == "left" else self._left_tree
        other_model = self._right_model if source == "left" else self._left_model
        other_proxy = self._right_proxy if source == "left" else self._left_proxy
        src_proxy = self._left_proxy if source == "left" else self._right_proxy
        src_source = src_proxy.mapToSource(index)
        item = src_source.data(ROLE_COMPARISON_ITEM) if src_source.isValid() else None
        if item is None:
            return
        target = other_model.index_for_item(item)
        if target is not None and target.isValid():
            proxy_idx = other_proxy.mapFromSource(target)
            if proxy_idx.isValid():
                other.collapse(proxy_idx)

    def _on_zoom_from_tree(self, new_size: int) -> None:
        self._font_size = new_size
        self._left_tree.set_font_size(new_size)
        self._right_tree.set_font_size(new_size)

    # ── Stats ────────────────────────────────────────────────

    def get_stats(self) -> dict:
        if self._comparison_root is None:
            return {"diffs": 0, "left_orphans": 0, "right_orphans": 0, "equal": 0}
        counts = {r: 0 for r in ComparisonResult}
        self._count_results(self._comparison_root, counts)
        return {
            "diffs": (counts[ComparisonResult.DIFFERENT] +
                      counts[ComparisonResult.LEFT_ORPHAN] +
                      counts[ComparisonResult.RIGHT_ORPHAN]),
            "left_orphans": counts[ComparisonResult.LEFT_ORPHAN],
            "right_orphans": counts[ComparisonResult.RIGHT_ORPHAN],
            "equal": counts[ComparisonResult.EQUAL],
        }

    def _count_results(self, item: ComparisonItem, counts: dict) -> None:
        if self._skip_uuids and (item.left_property == "Uuid" or item.right_property == "Uuid"):
            return  # UUID rows are leaf rows; skip whole branch
        counts[item.result] = counts.get(item.result, 0) + 1
        for child in item.children:
            self._count_results(child, counts)

    def _emit_stats(self) -> None:
        self.stats_changed.emit(self.get_stats())

    # Scrollbar marker colors (saturated versions of RESULT_COLORS)
    _MARKER_COLORS = {
        ComparisonResult.DIFFERENT: QColor(220, 38, 38),
        ComparisonResult.LEFT_ORPHAN: QColor(22, 163, 74),
        ComparisonResult.RIGHT_ORPHAN: QColor(59, 130, 246),
        ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW: QColor(234, 179, 8),
    }

    def _update_scrollbar_markers(self) -> None:
        """Build diff markers for both scrollbars from the comparison tree."""
        if self._comparison_root is None:
            self._left_diff_sb.set_markers([])
            self._right_diff_sb.set_markers([])
            return

        markers = []
        total = [0]  # mutable counter
        skip_uuids = self._skip_uuids

        def count_items(item):
            if skip_uuids and (item.left_property == "Uuid" or item.right_property == "Uuid"):
                return
            total[0] += 1
            for child in item.children:
                count_items(child)

        count_items(self._comparison_root)
        if total[0] == 0:
            self._left_diff_sb.set_markers([])
            self._right_diff_sb.set_markers([])
            return

        idx = [0]

        def collect(item):
            if skip_uuids and (item.left_property == "Uuid" or item.right_property == "Uuid"):
                return
            ratio = idx[0] / total[0]
            idx[0] += 1
            color = self._MARKER_COLORS.get(item.result)
            if color is not None:
                markers.append((ratio, color))
            for child in item.children:
                collect(child)

        collect(self._comparison_root)
        self._left_diff_sb.set_markers(markers)
        self._right_diff_sb.set_markers(markers)

    # ── Public methods (called by MainWindow toolbar) ────────

    def save(self) -> None:
        if self._comparison_root is None:
            return

        watched = self._file_watcher.files()
        if watched:
            self._file_watcher.removePaths(watched)

        if self._left_file and self._left_dirty:
            write_arxml(self._left_file, self._left_path)
            self._left_dirty = False
            self._log_panel.log(f"Saved left: {self._left_path}", "action")
            if self._log_enabled:
                self._validate_and_log(self._left_path)
        if self._right_file and self._right_dirty:
            write_arxml(self._right_file, self._right_path)
            self._right_dirty = False
            self._log_panel.log(f"Saved right: {self._right_path}", "action")
            if self._log_enabled:
                self._validate_and_log(self._right_path)

        self.dirty_changed.emit()
        self.title_changed.emit(self.tab_title())
        self.files_saved.emit(self._left_path, self._right_path)
        QTimer.singleShot(1000, self._rewatch_files)

    def _rewatch_files(self) -> None:
        if self._left_path:
            self._file_watcher.addPath(self._left_path)
        if self._right_path and self._right_path != self._left_path:
            self._file_watcher.addPath(self._right_path)

    def _validate_and_log(self, path: str) -> None:
        log_dir = Path(__file__).resolve().parent.parent / "log"
        log_dir.mkdir(exist_ok=True)
        now = datetime.now()
        arxml_name = Path(path).stem
        log_file = log_dir / f"validation_{now.strftime('%Y%m%d_%H%M%S')}_{arxml_name}.log"
        result = validate_arxml(path)
        output = "\n".join(result.messages)
        log_content = (
            f"AUTOSAR Compare Validation Log\n"
            f"===============================\n"
            f"Timestamp: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"File:      {path}\n"
            f"Validator: AUTOSAR XSD Schema Validator"
            f"{f' ({result.schema_version})' if result.schema_version else ''}\n"
            f"Exit Code: {result.exit_code}\n"
            f"\n--- Output ---\n{output}\n"
        )
        log_file.write_text(log_content, encoding="utf-8")
        logger.info("Validation log written: %s (exit %d)", log_file, result.exit_code)

    def save_as(self) -> None:
        if self._left_file:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Left File As", self._left_path,
                "ARXML Files (*.arxml);;XML Files (*.xml)")
            if path:
                write_arxml(self._left_file, path)

    def reload(self) -> None:
        if self._left_path and self._right_path:
            if self.is_dirty:
                reply = QMessageBox.question(
                    self, "Reload",
                    "Do you want to reload both files?\nWarning: All changes will be lost.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if reply != QMessageBox.StandardButton.Yes:
                    return
            self._load_and_compare()

    def set_filter(self, mode: str) -> None:
        self._filter_mode = mode
        self._left_proxy.set_filter_mode(mode)
        self._right_proxy.set_filter_mode(mode)

    def next_diff(self) -> None:
        self._left_tree.navigate_next_diff()

    def prev_diff(self) -> None:
        self._left_tree.navigate_prev_diff()

    def swap(self) -> None:
        if not self._left_file or not self._right_file:
            return
        expanded_items = self._collect_expanded_items()

        self._left_path, self._right_path = self._right_path, self._left_path
        self._left_file, self._right_file = self._right_file, self._left_file
        self._left_dirty, self._right_dirty = self._right_dirty, self._left_dirty

        comparator = Comparator()
        self._comparison_root = comparator.compare(self._left_file, self._right_file)
        self._merge_engine = MergeEngine(self._left_file, self._right_file)

        self._left_model.set_comparison(self._comparison_root)
        self._right_model.set_comparison(self._comparison_root)

        self._left_header.set_path(self._left_path)
        self._right_header.set_path(self._right_path)

        watched = self._file_watcher.files()
        if watched:
            self._file_watcher.removePaths(watched)
        self._file_watcher.addPath(self._left_path)
        if self._left_path != self._right_path:
            self._file_watcher.addPath(self._right_path)

        self._restore_expanded_items(expanded_items)
        self._emit_stats()
        self._update_scrollbar_markers()
        self.dirty_changed.emit()
        self.title_changed.emit(self.tab_title())

    def expand_diffs(self) -> None:
        self._left_tree.expand_diffs()
        self._right_tree.expand_diffs()

    def collapse_all(self) -> None:
        self._left_tree.collapseAll()
        self._right_tree.collapseAll()
        for tree, proxy in [(self._left_tree, self._left_proxy),
                            (self._right_tree, self._right_proxy)]:
            root_idx = proxy.index(0, 0)
            if root_idx.isValid():
                tree.expand(root_idx)

    def expand_all(self) -> None:
        self._left_tree.expandAll()
        self._right_tree.expandAll()

    def _active_cell_selection(self) -> str:
        """Return the currently selected substring from a tree cell editor, or ""."""
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and fw.property("readOnlySelection"):
            p = fw.parent()
            while p is not None:
                if p is self._left_tree.viewport() or p is self._right_tree.viewport():
                    return fw.selectedText()
                p = p.parent()
        return ""

    def open_search(self) -> None:
        selection = self._active_cell_selection()
        self._bottom_tabs.setCurrentWidget(self._search_panel)
        if selection:
            # Pre-fill and run; textChanged in SearchPanel triggers _do_search_all
            self._search_panel.search_edit.setText(selection)
        self._search_panel.focus_input()

    def close_search(self) -> None:
        self._left_tree.setFocus()

    def search_next(self) -> None:
        self._on_search_navigate(True)

    def search_prev(self) -> None:
        self._on_search_navigate(False)

    def run_rule_merge(self, rule_path: str) -> None:
        if self._left_file is None or self._right_file is None or self._comparison_root is None:
            return
        try:
            rule_set = parse_ruleset(rule_path)
        except Exception as e:
            QMessageBox.critical(self, "Rule Set Error", f"Failed to load rule set:\n{e}")
            return
        engine = RuleBasedMergeEngine(self._left_file, self._right_file, rule_set)
        result = engine.execute(self._comparison_root)
        if result.critical_message:
            QMessageBox.warning(self, "Merge Aborted", result.critical_message)
            return
        self._merge_count += len(result.actions)
        self._left_dirty = True
        self._right_dirty = True
        self._log_panel.log(f"Rule merge: {len(result.actions)} actions from {Path(rule_path).name}", "action")
        if result.unsolved_messages:
            self._log_panel.log(f"Rule merge: {len(result.unsolved_messages)} unsolved", "warning")
        self._refresh_after_merge()
        msg = f"Rule-based merge complete.\n{len(result.actions)} actions applied."
        if result.unsolved_messages:
            msg += f"\n{len(result.unsolved_messages)} unsolved differences."
        QMessageBox.information(self, "Merge Complete", msg)

    def save_diff_report(self) -> None:
        if self._comparison_root is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Difference Report", "", "XML Files (*.xml)")
        if path:
            save_diff_report(self._comparison_root, self._left_path, self._right_path, path)

    def save_merge_report(self) -> None:
        if self._merge_engine is None:
            return
        from ..rule_engine import RuleMergeResult
        result = RuleMergeResult()
        result.actions = self._merge_engine.actions
        result.unsolved_messages = self._merge_engine.unsolved_messages
        path, _ = QFileDialog.getSaveFileName(self, "Save Merge Report", "", "XML Files (*.xml)")
        if path:
            save_merge_report(result, self._left_path, self._right_path, "", path)

    # ── Inline copy ──────────────────────────────────────────

    def _on_inline_copy(self, item: ComparisonItem, side: str) -> None:
        if self._merge_engine is None or item.result == ComparisonResult.EQUAL:
            return
        if side == "left":
            self._merge_engine.copy_right(item, CopyKind.DEEP, "InlineCopy")
            self._right_dirty = True
        else:
            self._merge_engine.copy_left(item, CopyKind.DEEP, "InlineCopy")
            self._left_dirty = True
        self._merge_count += 1
        direction = "right" if side == "left" else "left"
        name = item.left_name or item.right_name
        self._log_panel.log(f"Inline copy {direction}: {name}", "action")
        self._refresh_after_merge()

    # ── Bulk copy ────────────────────────────────────────────

    def copy_all_right(self) -> None:
        self._bulk_copy("right", lambda r: r in (
            ComparisonResult.DIFFERENT, ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN))

    def copy_all_left(self) -> None:
        self._bulk_copy("left", lambda r: r in (
            ComparisonResult.DIFFERENT, ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN))

    def copy_diffs_right(self) -> None:
        self._bulk_copy("right", lambda r: r == ComparisonResult.DIFFERENT)

    def copy_diffs_left(self) -> None:
        self._bulk_copy("left", lambda r: r == ComparisonResult.DIFFERENT)

    def copy_orphans_right(self) -> None:
        self._bulk_copy("right", lambda r: r in (ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN))

    def copy_orphans_left(self) -> None:
        self._bulk_copy("left", lambda r: r in (ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN))

    def _bulk_copy(self, direction: str, filter_fn) -> None:
        if self._comparison_root is None or self._merge_engine is None:
            return
        targets = []
        self._collect_leaf_diffs(self._comparison_root, filter_fn, targets)
        if self._skip_uuids:
            targets = [
                t for t in targets
                if not (t.left_property == "Uuid" or t.right_property == "Uuid")
            ]
        if not targets:
            return
        for item in targets:
            if direction == "right":
                self._merge_engine.copy_right(item, CopyKind.DEEP, "BulkCopy")
            else:
                self._merge_engine.copy_left(item, CopyKind.DEEP, "BulkCopy")
        if direction == "right":
            self._right_dirty = True
        else:
            self._left_dirty = True
        self._merge_count += len(targets)
        self._log_panel.log(f"Bulk copy {direction}: {len(targets)} items", "action")
        self._refresh_after_merge()

    def _collect_leaf_diffs(self, item: ComparisonItem, filter_fn, targets: list) -> None:
        if filter_fn(item.result):
            has_matching_child = any(
                filter_fn(c.result) or c.result == ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW
                for c in item.children
            )
            if not has_matching_child:
                targets.append(item)
                return
        for child in item.children:
            self._collect_leaf_diffs(child, filter_fn, targets)

    # ── Merge refresh ────────────────────────────────────────

    def _refresh_after_merge(self) -> None:
        self._left_model.layoutAboutToBeChanged.emit()
        self._left_model.layoutChanged.emit()
        self._right_model.layoutAboutToBeChanged.emit()
        self._right_model.layoutChanged.emit()
        self._emit_stats()
        self._update_scrollbar_markers()
        self.dirty_changed.emit()
        self.title_changed.emit(self.tab_title())

    # ── Expand helpers ───────────────────────────────────────

    def _collect_expanded_items(self) -> set[str]:
        expanded = set()
        self._walk_expanded(self._left_tree, self._left_proxy, QModelIndex(), expanded)
        return expanded

    def _walk_expanded(self, tree, proxy, parent: QModelIndex, result: set) -> None:
        for row in range(proxy.rowCount(parent)):
            idx = proxy.index(row, 0, parent)
            if not idx.isValid():
                continue
            if tree.isExpanded(idx):
                item = idx.data(ROLE_COMPARISON_ITEM)
                if item is not None:
                    path = item.left_path or item.right_path
                    if path:
                        result.add(path)
                self._walk_expanded(tree, proxy, idx, result)

    def _restore_expanded_items(self, paths: set[str]) -> None:
        for tree, proxy in [(self._left_tree, self._left_proxy),
                            (self._right_tree, self._right_proxy)]:
            self._expand_matching(tree, proxy, QModelIndex(), paths)

    def _expand_matching(self, tree, proxy, parent: QModelIndex, paths: set[str]) -> None:
        for row in range(proxy.rowCount(parent)):
            idx = proxy.index(row, 0, parent)
            if not idx.isValid():
                continue
            item = idx.data(ROLE_COMPARISON_ITEM)
            if item is not None:
                path = item.left_path or item.right_path
                if path in paths:
                    tree.expand(idx)
                    self._expand_matching(tree, proxy, idx, paths)

    # ── File watcher ─────────────────────────────────────────

    def _on_file_changed_externally(self, path: str) -> None:
        left_changed = Path(path).resolve() == Path(self._left_path).resolve() if self._left_path else False
        right_changed = Path(path).resolve() == Path(self._right_path).resolve() if self._right_path else False
        if not left_changed and not right_changed:
            return
        side = "Left" if left_changed else "Right"
        if left_changed and right_changed:
            side = "Both"
        reply = QMessageBox.warning(
            self, "File Changed Externally",
            f"The following file was modified externally:\n\n  {path}\n\n"
            f"Side: {side}\n\nDo you want to reload?\n"
            f"Warning: Any unsaved merge changes will be lost.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        self._file_watcher.addPath(path)
        if reply == QMessageBox.StandardButton.Yes:
            self._load_and_compare()

    # ── Search ───────────────────────────────────────────────

    # ── Search (new panel-based) ────────────────────────────

    def _close_bottom_panel(self) -> None:
        self._left_tree.setFocus()

    def _do_search_all(self) -> None:
        """Collect all matches based on current search panel settings."""
        import re as _re

        text = self._search_panel.search_text
        if not text:
            self._search_matches.clear()
            self._search_match_idx = -1
            self._search_panel.set_match_info(0, 0)
            return

        case = self._search_panel.case_sensitive
        use_regex = self._search_panel.use_regex
        scope = self._search_panel.scope

        # Compile matcher
        if use_regex:
            try:
                flags = 0 if case else _re.IGNORECASE
                pattern = _re.compile(text, flags)
            except _re.error:
                self._search_panel.set_match_info(0, 0)
                self._log_panel.log(f"Invalid regex: {text}", "error")
                return
            match_fn = lambda s: pattern.search(s) is not None
        else:
            if case:
                match_fn = lambda s: text in s
            else:
                text_lower = text.lower()
                match_fn = lambda s: text_lower in s.lower()

        # Collect matches from scope
        matches = []
        trees = []
        if scope in ("left", "both"):
            trees.append((self._left_tree, self._left_proxy))
        if scope in ("right", "both"):
            trees.append((self._right_tree, self._right_proxy))

        for tree, proxy in trees:
            indices = []
            tree._collect_visible_indices(proxy, QModelIndex(), indices)
            for idx in indices:
                for col in range(proxy.columnCount()):
                    data = proxy.index(idx.row(), col, idx.parent()).data(Qt.ItemDataRole.DisplayRole)
                    if data and match_fn(str(data)):
                        matches.append((tree, idx))
                        break  # one match per row

        self._search_matches = matches
        if matches:
            self._search_match_idx = 0
            self._navigate_to_match(0)
        else:
            self._search_match_idx = -1
        self._search_panel.set_match_info(
            self._search_match_idx + 1 if matches else 0, len(matches)
        )

    def _on_search_navigate(self, forward: bool) -> None:
        if not self._search_matches:
            return
        if forward:
            self._search_match_idx = (self._search_match_idx + 1) % len(self._search_matches)
        else:
            self._search_match_idx = (self._search_match_idx - 1) % len(self._search_matches)
        self._navigate_to_match(self._search_match_idx)
        self._search_panel.set_match_info(
            self._search_match_idx + 1, len(self._search_matches)
        )

    def _navigate_to_match(self, idx: int) -> None:
        tree, match_idx = self._search_matches[idx]
        if not match_idx.isValid():
            return
        # Make sure every ancestor is expanded so the row is laid out.
        ancestors = []
        parent = match_idx.parent()
        while parent.isValid():
            ancestors.append(parent)
            parent = parent.parent()
        for anc in reversed(ancestors):
            if not tree.isExpanded(anc):
                tree.expand(anc)
        tree.setCurrentIndex(match_idx)
        tree.scrollTo(match_idx, QAbstractItemView.ScrollHint.PositionAtCenter)

    def _on_select_all_matches(self) -> None:
        """Highlight all match rows in the tree using yellow background."""
        if not self._search_matches:
            return
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        # Group matches by tree
        by_tree: dict = {}
        for tree, idx in self._search_matches:
            by_tree.setdefault(id(tree), (tree, []))[1].append(idx)
        for _, (tree, indices) in by_tree.items():
            tree.setSelectionMode(tree.SelectionMode.ExtendedSelection)
            sel = QItemSelection()
            for idx in indices:
                sel.select(idx, idx)
            tree.selectionModel().select(
                sel, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows
            )
        self._log_panel.log(f"Selected {len(self._search_matches)} matching rows", "action")

    def _copy_matches(self, direction: str) -> None:
        """Copy all matched diff rows in the given direction."""
        if not self._search_matches or self._merge_engine is None:
            return
        copied = 0
        for tree, idx in self._search_matches:
            item = idx.data(ROLE_COMPARISON_ITEM)
            if item is None:
                continue
            if item.result not in (ComparisonResult.DIFFERENT,
                                   ComparisonResult.LEFT_ORPHAN,
                                   ComparisonResult.RIGHT_ORPHAN):
                continue
            if direction == "right":
                self._merge_engine.copy_right(item, CopyKind.DEEP, "SearchCopy")
            else:
                self._merge_engine.copy_left(item, CopyKind.DEEP, "SearchCopy")
            copied += 1
        if copied:
            if direction == "right":
                self._right_dirty = True
            else:
                self._left_dirty = True
            self._merge_count += copied
            self._refresh_after_merge()
            self._log_panel.log(f"Copied {copied} matched rows {direction}", "action")
