"""
Main Window for AUTOSAR Compare GUI.

- Tabbed interface: folder diff and multiple file diffs in closable tabs
- Context-sensitive toolbar: file-diff buttons hidden when folder tab active
- Keyboard shortcuts delegate to the active tab
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QLabel, QMainWindow,
    QMenu, QMessageBox, QStackedWidget, QStatusBar, QTabWidget, QToolBar,
    QToolButton, QVBoxLayout, QWidget,
)

from ..rule_parser import parse_ruleset
from .file_diff_widget import FileDiffWidget
from .folder_diff_view import FolderDiffView
from .dialogs.new_session import NewSessionDialog

logger = logging.getLogger(__name__)

DEFAULT_FONT_SIZE = 13


class MainWindow(QMainWindow):

    def __init__(self, log_enabled: bool = False) -> None:
        super().__init__()
        self._log_enabled = log_enabled
        self.setWindowTitle("AUTOSAR Compare")
        self.resize(1400, 850)

        self._font_size = DEFAULT_FONT_SIZE

        self._setup_menubar()
        self._setup_toolbar()
        self._setup_central()
        self._setup_statusbar()
        self._setup_shortcuts()
        self._show_welcome()

    # ── UI SETUP ──────────────────────────────────────────────

    def _setup_menubar(self) -> None:
        mb = self.menuBar()

        file_menu = mb.addMenu("&File")
        file_menu.addAction("File Diff...", self._on_new_session, QKeySequence("Ctrl+Shift+N"))
        file_menu.addAction("Compare Directories...", self._on_folder_diff)
        file_menu.addSeparator()
        self._act_save = file_menu.addAction("Save", self._on_save, QKeySequence.StandardKey.Save)
        self._act_save_as = file_menu.addAction("Save As...", self._on_save_as)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close, QKeySequence("Alt+F4"))

        view_menu = mb.addMenu("&View")
        self._act_swap = view_menu.addAction("Swap Sides", self._on_swap, QKeySequence("Ctrl+Shift+S"))
        view_menu.addSeparator()
        self._act_expand_diffs = view_menu.addAction("Expand Diffs", self._on_expand_diffs)
        self._act_collapse_all = view_menu.addAction("Collapse All", self._on_collapse_all)
        self._act_expand_all = view_menu.addAction("Expand All", self._on_expand_all)
        view_menu.addSeparator()
        self._act_reload = view_menu.addAction("Reload", self._on_reload, QKeySequence("F5"))

    def _setup_toolbar(self) -> None:
        tb = QToolBar("Home")
        tb.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)

        # ── Always-visible actions ──
        tb.addAction("File Diff", self._on_new_session)
        tb.addAction("Folder Diff", self._on_folder_diff)
        tb.addAction("Save", self._on_save)
        tb.addSeparator()

        # ── File-diff-only actions (hidden when folder tab or no tab active) ──
        # Track QAction objects — for widgets added via addWidget(), track the
        # QAction returned by addWidget() which controls toolbar visibility.
        self._file_diff_actions: list[QAction] = []

        def _track_action(action: QAction) -> QAction:
            self._file_diff_actions.append(action)
            return action

        # Filters
        self._filter_actions: dict[str, QAction] = {}
        for label, mode in [("All", "all"), ("Diffs", "diffs"), ("Orphans", "orphans"), ("Same", "same")]:
            act = QAction(label, self)
            act.setCheckable(True)
            act.setChecked(mode == "all")
            act.triggered.connect(lambda checked, m=mode: self._set_filter(m))
            tb.addAction(act)
            self._filter_actions[mode] = act
            _track_action(act)
        _track_action(tb.addSeparator())

        # Copy Left dropdown
        copy_left_btn = QToolButton()
        copy_left_btn.setText("\u2190 Copy Left")
        copy_left_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        copy_left_menu = QMenu(self)
        copy_left_menu.addAction("All Diffs + Orphans \u2190", self._on_copy_all_left)
        copy_left_menu.addAction("All Diffs \u2190", self._on_copy_diffs_left)
        copy_left_menu.addAction("All Orphans \u2190", self._on_copy_orphans_left)
        copy_left_btn.setMenu(copy_left_menu)
        copy_left_btn.clicked.connect(self._on_copy_all_left)
        _track_action(tb.addWidget(copy_left_btn))

        # Copy Right dropdown
        copy_right_btn = QToolButton()
        copy_right_btn.setText("Copy Right \u2192")
        copy_right_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        copy_right_menu = QMenu(self)
        copy_right_menu.addAction("\u2192 All Diffs + Orphans", self._on_copy_all_right)
        copy_right_menu.addAction("\u2192 All Diffs", self._on_copy_diffs_right)
        copy_right_menu.addAction("\u2192 All Orphans", self._on_copy_orphans_right)
        copy_right_btn.setMenu(copy_right_menu)
        copy_right_btn.clicked.connect(self._on_copy_all_right)
        _track_action(tb.addWidget(copy_right_btn))

        self._skip_uuid_checkbox = QCheckBox("Skip UUIDs")
        self._skip_uuid_checkbox.setToolTip(
            "Hide UUID-only differences from view and exclude them from bulk copy operations"
        )
        self._skip_uuid_checkbox.setChecked(False)
        self._skip_uuid_checkbox.toggled.connect(self._on_skip_uuid_toggled)
        _track_action(tb.addWidget(self._skip_uuid_checkbox))
        _track_action(tb.addSeparator())

        # Rule-based merge
        merge_btn = QToolButton()
        merge_btn.setText("Rule-Based Merge")
        merge_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._merge_menu = QMenu(self)
        self._populate_merge_menu()
        merge_btn.setMenu(self._merge_menu)
        merge_btn.clicked.connect(lambda: self._merge_menu.exec(merge_btn.mapToGlobal(merge_btn.rect().bottomLeft())))
        _track_action(tb.addWidget(merge_btn))
        _track_action(tb.addSeparator())

        _track_action(tb.addAction("Save DiffReport", self._on_save_diff_report))
        _track_action(tb.addAction("Save MergeReport", self._on_save_merge_report))
        _track_action(tb.addSeparator())

        _track_action(tb.addAction("Swap", self._on_swap))
        _track_action(tb.addAction("Expand Diffs", self._on_expand_diffs))
        _track_action(tb.addAction("Collapse", self._on_collapse_all))

        self._dirty_label = QLabel("")
        self._dirty_label.setStyleSheet(
            "color: #c2410c; font-weight: bold; margin-left: 12px; border: none; background: transparent;"
        )
        _track_action(tb.addWidget(self._dirty_label))

    def _setup_central(self) -> None:
        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        # Page 0: Welcome
        self._welcome = QLabel(
            "<div style='text-align:center; padding:60px;'>"
            "<h2 style='color:#1f2937;'>AUTOSAR Compare</h2>"
            "<p style='color:#6b7280;'>Structural comparison and merge tool for AUTOSAR XML files</p>"
            "<p style='color:#9ca3af; font-size:11px;'>File &gt; File Diff or Folder Diff to start</p>"
            "</div>"
        )
        self._welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._stack.addWidget(self._welcome)  # index 0

        # Page 1: Tab widget
        self._tabs = QTabWidget()
        self._tabs.setTabsClosable(True)
        self._tabs.setMovable(True)
        self._tabs.tabCloseRequested.connect(self._on_tab_close_requested)
        self._tabs.currentChanged.connect(self._on_tab_changed)
        self._stack.addWidget(self._tabs)  # index 1

    def _setup_statusbar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)

        self._stat_diffs = QLabel("Differences: 0")
        self._stat_diffs.setStyleSheet("color: #b91c1c; font-weight: bold;")
        sb.addWidget(self._stat_diffs)

        self._stat_left = QLabel("Left orphans: 0")
        self._stat_left.setStyleSheet("color: #166534; font-weight: bold;")
        sb.addWidget(self._stat_left)

        self._stat_right = QLabel("Right orphans: 0")
        self._stat_right.setStyleSheet("color: #1e40af; font-weight: bold;")
        sb.addWidget(self._stat_right)

        self._stat_equal = QLabel("Equal: 0")
        sb.addWidget(self._stat_equal)

        self._stat_zoom = QLabel(f"Zoom: {self._font_size}px")
        self._stat_zoom.setStyleSheet("color: gray;")
        sb.addPermanentWidget(self._stat_zoom)

        self._stat_filter = QLabel("")
        self._stat_filter.setStyleSheet("color: gray;")
        sb.addPermanentWidget(self._stat_filter)

    def _setup_shortcuts(self) -> None:
        shortcuts = {
            "Ctrl+N": self._on_next_diff,
            "Ctrl+P": self._on_prev_diff,
            "Ctrl+F": self._on_search,
            "F3": self._on_search_next,
            "Shift+F3": self._on_search_prev,
        }
        for key, slot in shortcuts.items():
            act = QAction(self)
            act.setShortcut(QKeySequence(key))
            act.triggered.connect(slot)
            self.addAction(act)

    # ── Tab helpers ───────────────────────────────────────────

    def _active_file_diff(self) -> FileDiffWidget | None:
        w = self._tabs.currentWidget()
        return w if isinstance(w, FileDiffWidget) else None

    def _ensure_tabs_visible(self) -> None:
        if self._stack.currentIndex() != 1:
            self._stack.setCurrentIndex(1)

    def _show_welcome(self) -> None:
        self._stack.setCurrentIndex(0)
        self._update_toolbar_visibility()

    # ── Toolbar visibility ───────────────────────────────────

    def _update_toolbar_visibility(self) -> None:
        is_file_diff = isinstance(self._tabs.currentWidget(), FileDiffWidget) if self._tabs.count() > 0 else False
        for act in self._file_diff_actions:
            act.setVisible(is_file_diff)

        # Menu items
        has_fd = is_file_diff
        self._act_save.setEnabled(has_fd)
        self._act_save_as.setEnabled(has_fd)
        self._act_swap.setEnabled(has_fd)
        self._act_expand_diffs.setEnabled(has_fd)
        self._act_collapse_all.setEnabled(has_fd)
        self._act_expand_all.setEnabled(has_fd)
        self._act_reload.setEnabled(has_fd)

    def _sync_toolbar_to_tab(self, widget: FileDiffWidget) -> None:
        # Filter buttons
        for m, act in self._filter_actions.items():
            act.setChecked(m == widget.filter_mode)
        labels = {"all": "All", "diffs": "Diffs only", "orphans": "Orphans only", "same": "Same only"}
        self._stat_filter.setText(f"Filter: {labels.get(widget.filter_mode, widget.filter_mode)}")
        # Skip UUIDs
        self._skip_uuid_checkbox.setChecked(widget.skip_uuids)
        # Dirty label
        self._update_dirty_label(widget)
        # Zoom
        self._stat_zoom.setText(f"Zoom: {widget.font_size}px")

    def _update_dirty_label(self, widget: FileDiffWidget) -> None:
        if widget.merge_count > 0:
            parts = [f"{widget.merge_count} merges"]
            if widget.is_left_dirty:
                parts.append("Left modified")
            if widget.is_right_dirty:
                parts.append("Right modified")
            self._dirty_label.setText(" | ".join(parts))
        else:
            self._dirty_label.setText("")

    # ── Tab events ───────────────────────────────────────────

    def _on_tab_changed(self, index: int) -> None:
        self._update_toolbar_visibility()
        if index < 0:
            return
        widget = self._tabs.widget(index)
        if isinstance(widget, FileDiffWidget):
            self._sync_toolbar_to_tab(widget)
            stats = widget.get_stats()
            self._stat_diffs.setText(f"Differences: {stats['diffs']}")
            self._stat_left.setText(f"Left orphans: {stats['left_orphans']}")
            self._stat_right.setText(f"Right orphans: {stats['right_orphans']}")
            self._stat_equal.setText(f"Equal: {stats['equal']}")
            left_name = Path(widget.left_path).name
            right_name = Path(widget.right_path).name
            self.setWindowTitle(f"AUTOSAR Compare - {left_name} vs {right_name}")
        elif isinstance(widget, FolderDiffView):
            counts = widget.counts
            self._stat_diffs.setText(f"Different files: {counts.get('different', 0)}")
            self._stat_left.setText(f"UUID only: {counts.get('uuid_only', 0)}  |  Left only: {counts.get('left_only', 0)}")
            self._stat_right.setText(f"Right only: {counts.get('right_only', 0)}")
            self._stat_equal.setText("")
            self._stat_filter.setText("")
            self._dirty_label.setText("")
            self.setWindowTitle("AUTOSAR Compare - Folder Diff")

    def _on_tab_close_requested(self, index: int) -> None:
        widget = self._tabs.widget(index)
        if isinstance(widget, FileDiffWidget) and widget.is_dirty:
            reply = QMessageBox.question(
                self, "Unsaved Changes",
                f"'{self._tabs.tabText(index)}' has unsaved changes.\n"
                "Do you want to save before closing?",
                QMessageBox.StandardButton.Save |
                QMessageBox.StandardButton.Discard |
                QMessageBox.StandardButton.Cancel)
            if reply == QMessageBox.StandardButton.Save:
                widget.save()
            elif reply == QMessageBox.StandardButton.Cancel:
                return
        self._tabs.removeTab(index)
        widget.deleteLater()
        if self._tabs.count() == 0:
            self._show_welcome()

    # ── Open tabs ────────────────────────────────────────────

    def _open_file_diff_tab(self, left_path: str, right_path: str) -> None:
        # Deduplicate: focus existing tab for same file pair
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, FileDiffWidget):
                if w.left_path == left_path and w.right_path == right_path:
                    self._tabs.setCurrentIndex(i)
                    return

        self._ensure_tabs_visible()
        self.setWindowTitle("AUTOSAR Compare - Loading...")
        QApplication.processEvents()

        widget = FileDiffWidget(
            left_path, right_path,
            log_enabled=self._log_enabled,
            font_size=self._font_size,
            parent=self,
        )
        widget.dirty_changed.connect(lambda: self._on_file_diff_dirty_changed(widget))
        widget.stats_changed.connect(lambda stats: self._on_file_diff_stats_changed(widget, stats))
        widget.title_changed.connect(lambda title: self._on_file_diff_title_changed(widget, title))
        widget.files_saved.connect(self._on_file_diff_saved)

        name = Path(left_path).name
        idx = self._tabs.addTab(widget, name)
        self._tabs.setCurrentIndex(idx)
        self.statusBar().showMessage("Comparison complete.", 3000)

    def _on_folder_diff(self) -> None:
        # Find existing folder diff tab
        for i in range(self._tabs.count()):
            if isinstance(self._tabs.widget(i), FolderDiffView):
                self._tabs.setCurrentIndex(i)
                return
        self._ensure_tabs_visible()
        fdv = FolderDiffView(self)
        fdv.file_compare_requested.connect(self._on_folder_file_selected)
        fdv.stats_changed.connect(self._on_folder_stats_changed)
        idx = self._tabs.addTab(fdv, "Folder Diff")
        self._tabs.setCurrentIndex(idx)

    # ── File diff tab signal handlers ────────────────────────

    def _on_file_diff_dirty_changed(self, widget: FileDiffWidget) -> None:
        idx = self._tabs.indexOf(widget)
        if idx >= 0:
            self._tabs.setTabText(idx, widget.tab_title())
        if widget == self._tabs.currentWidget():
            self._update_dirty_label(widget)

    def _on_file_diff_stats_changed(self, widget: FileDiffWidget, stats: dict) -> None:
        if widget == self._tabs.currentWidget():
            self._stat_diffs.setText(f"Differences: {stats['diffs']}")
            self._stat_left.setText(f"Left orphans: {stats['left_orphans']}")
            self._stat_right.setText(f"Right orphans: {stats['right_orphans']}")
            self._stat_equal.setText(f"Equal: {stats['equal']}")

    def _on_file_diff_title_changed(self, widget: FileDiffWidget, title: str) -> None:
        idx = self._tabs.indexOf(widget)
        if idx >= 0:
            self._tabs.setTabText(idx, title)

    def _on_file_diff_saved(self, left_path: str, right_path: str) -> None:
        # Re-diff this file pair in any open folder diff tabs so the row
        # reflects the just-saved state without a full folder re-compare.
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, FolderDiffView):
                w.refresh_file_pair(left_path, right_path)
        self.statusBar().showMessage("File saved.", 3000)

    # ── Folder diff handlers ─────────────────────────────────

    def _on_folder_file_selected(self, left_path: str, right_path: str) -> None:
        self._open_file_diff_tab(left_path, right_path)

    def _on_folder_stats_changed(self, different: int, uuid_only: int, left_only: int, right_only: int) -> None:
        # Only update status bar if folder tab is active
        widget = self._tabs.currentWidget()
        if isinstance(widget, FolderDiffView):
            self._stat_diffs.setText(f"Different files: {different}")
            self._stat_left.setText(f"UUID only: {uuid_only}  |  Left only: {left_only}")
            self._stat_right.setText(f"Right only: {right_only}")
            self._stat_equal.setText("")

    # ── Actions (delegated to active tab) ────────────────────

    def _on_new_session(self) -> None:
        w = self._active_file_diff()
        default_dir = str(Path(w.left_path).parent) if w and w.left_path else ""
        dlg = NewSessionDialog(self, default_dir)
        dlg.files_selected.connect(self._open_file_diff_tab)
        dlg.exec()

    def _on_save(self) -> None:
        w = self._active_file_diff()
        if w:
            w.save()

    def _on_save_as(self) -> None:
        w = self._active_file_diff()
        if w:
            w.save_as()

    def _on_reload(self) -> None:
        w = self._active_file_diff()
        if w:
            w.reload()

    def _on_swap(self) -> None:
        w = self._active_file_diff()
        if w:
            w.swap()
            left_name = Path(w.left_path).name
            right_name = Path(w.right_path).name
            self.setWindowTitle(f"AUTOSAR Compare - {left_name} vs {right_name}")

    def _set_filter(self, mode: str) -> None:
        w = self._active_file_diff()
        if w:
            w.set_filter(mode)
            for m, act in self._filter_actions.items():
                act.setChecked(m == mode)
            labels = {"all": "All", "diffs": "Diffs only", "orphans": "Orphans only", "same": "Same only"}
            self._stat_filter.setText(f"Filter: {labels.get(mode, mode)}")

    def _on_next_diff(self) -> None:
        w = self._active_file_diff()
        if w:
            w.next_diff()

    def _on_prev_diff(self) -> None:
        w = self._active_file_diff()
        if w:
            w.prev_diff()

    def _on_search(self) -> None:
        w = self._active_file_diff()
        if w:
            w.open_search()

    def _on_search_next(self) -> None:
        w = self._active_file_diff()
        if w:
            w.search_next()

    def _on_search_prev(self) -> None:
        w = self._active_file_diff()
        if w:
            w.search_prev()

    def _on_skip_uuid_toggled(self, checked: bool) -> None:
        w = self._active_file_diff()
        if w:
            w.skip_uuids = checked


    def _on_copy_all_right(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_all_right()

    def _on_copy_all_left(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_all_left()

    def _on_copy_diffs_right(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_diffs_right()

    def _on_copy_diffs_left(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_diffs_left()

    def _on_copy_orphans_right(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_orphans_right()

    def _on_copy_orphans_left(self) -> None:
        w = self._active_file_diff()
        if w:
            w.copy_orphans_left()

    def _on_expand_diffs(self) -> None:
        w = self._active_file_diff()
        if w:
            w.expand_diffs()

    def _on_collapse_all(self) -> None:
        w = self._active_file_diff()
        if w:
            w.collapse_all()

    def _on_expand_all(self) -> None:
        w = self._active_file_diff()
        if w:
            w.expand_all()

    def _on_save_diff_report(self) -> None:
        w = self._active_file_diff()
        if w:
            w.save_diff_report()

    def _on_save_merge_report(self) -> None:
        w = self._active_file_diff()
        if w:
            w.save_merge_report()

    def _populate_merge_menu(self) -> None:
        self._merge_menu.clear()
        rulesets_dir = Path(__file__).parent.parent / "rulesets"
        if rulesets_dir.exists():
            for xrs_file in sorted(rulesets_dir.glob("*.xrs")):
                act = self._merge_menu.addAction(xrs_file.stem)
                act.triggered.connect(lambda checked, p=str(xrs_file): self._on_rule_merge(p))
        if self._merge_menu.isEmpty():
            self._merge_menu.addAction("(No rule sets found)").setEnabled(False)
        self._merge_menu.addSeparator()
        self._merge_menu.addAction("Load Rule Set...", self._on_load_ruleset)

    def _on_rule_merge(self, rule_path: str) -> None:
        w = self._active_file_diff()
        if w:
            w.run_rule_merge(rule_path)

    def _on_load_ruleset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load Rule Set", "", "Rule Sets (*.xrs);;All Files (*)")
        if path:
            self._on_rule_merge(path)

    # ── Close ─────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        dirty_tabs = []
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if isinstance(w, FileDiffWidget) and w.is_dirty:
                dirty_tabs.append(self._tabs.tabText(i))
        if dirty_tabs:
            reply = QMessageBox.question(
                self, "Unsaved Changes",
                "The following tabs have unsaved changes:\n" +
                "\n".join(f"  - {t}" for t in dirty_tabs) +
                "\n\nDiscard changes and close?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        super().closeEvent(event)
