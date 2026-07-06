"""
Search panel — docked at the bottom of the file diff view.

Supports plain text and regex search, left/right/both scope,
match navigation, select-all, and bulk copy of matched rows.
"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QRadioButton, QVBoxLayout, QWidget,
)


class SearchPanel(QWidget):
    """Docked search panel with regex, scope, and bulk actions."""

    search_requested = Signal()
    navigate = Signal(bool)  # forward
    select_all_matches = Signal()
    copy_right_requested = Signal()
    copy_left_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setObjectName("searchPanel")
        self.setStyleSheet(
            "#searchPanel { background: #f9fafb; border-top: 1px solid #d1d5db; }"
            "#searchPanel QLabel { color: #1f2937; font-size: 12px; }"
            "#searchPanel QLineEdit { color: #111827; background: white;"
            "  border: 1px solid #9ca3af; padding: 3px 6px; font-size: 12px; }"
            "#searchPanel QCheckBox { color: #1f2937; font-size: 12px; spacing: 4px; }"
            "#searchPanel QCheckBox::indicator { width: 14px; height: 14px;"
            "  border: 1px solid #9ca3af; border-radius: 2px; background: white; }"
            "#searchPanel QCheckBox::indicator:checked { background: #2563eb;"
            "  border-color: #1d4ed8; }"
            "#searchPanel QRadioButton { color: #1f2937; font-size: 12px; spacing: 4px; }"
            "#searchPanel QRadioButton::indicator { width: 14px; height: 14px; }"
            "#searchPanel QPushButton { color: #1f2937; background: #ffffff;"
            "  border: 1px solid #d1d5db; border-radius: 3px;"
            "  padding: 4px 10px; font-size: 12px; }"
            "#searchPanel QPushButton:hover { background: #e5e7eb; border-color: #9ca3af; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4)

        # Row 1: search input + options
        row1 = QHBoxLayout()
        row1.setSpacing(6)

        row1.addWidget(QLabel("Search:"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search text or regex...")
        self.search_edit.returnPressed.connect(lambda: self.navigate.emit(True))
        self.search_edit.textChanged.connect(lambda: self.search_requested.emit())
        row1.addWidget(self.search_edit, 1)

        self.case_check = QCheckBox("Match Case")
        self.case_check.toggled.connect(lambda: self.search_requested.emit())
        row1.addWidget(self.case_check)

        self.regex_check = QCheckBox("Regex")
        self.regex_check.toggled.connect(lambda: self.search_requested.emit())
        row1.addWidget(self.regex_check)

        row1.addWidget(QLabel("Scope:"))
        self._scope_group = QButtonGroup(self)
        self._rb_both = QRadioButton("Both")
        self._rb_both.setChecked(True)
        self._rb_left = QRadioButton("Left")
        self._rb_right = QRadioButton("Right")
        self._scope_group.addButton(self._rb_both, 0)
        self._scope_group.addButton(self._rb_left, 1)
        self._scope_group.addButton(self._rb_right, 2)
        for rb in (self._rb_both, self._rb_left, self._rb_right):
            rb.toggled.connect(lambda: self.search_requested.emit())
            row1.addWidget(rb)

        self.match_label = QLabel("Matches: 0")
        self.match_label.setStyleSheet("font-weight: bold; color: #374151; min-width: 100px;")
        row1.addWidget(self.match_label)

        layout.addLayout(row1)

        # Row 2: navigation + actions
        row2 = QHBoxLayout()
        row2.setSpacing(6)

        prev_btn = QPushButton("\u25C0 Prev")
        prev_btn.clicked.connect(lambda: self.navigate.emit(False))
        row2.addWidget(prev_btn)

        next_btn = QPushButton("Next \u25B6")
        next_btn.clicked.connect(lambda: self.navigate.emit(True))
        row2.addWidget(next_btn)

        row2.addSpacing(12)

        sel_all_btn = QPushButton("Select All Matches")
        sel_all_btn.clicked.connect(self.select_all_matches.emit)
        row2.addWidget(sel_all_btn)

        row2.addSpacing(12)

        copy_right_btn = QPushButton("Copy Matches \u2192")
        copy_right_btn.setToolTip("Copy all matched diff rows from left to right")
        copy_right_btn.clicked.connect(self.copy_right_requested.emit)
        row2.addWidget(copy_right_btn)

        copy_left_btn = QPushButton("\u2190 Copy Matches")
        copy_left_btn.setToolTip("Copy all matched diff rows from right to left")
        copy_left_btn.clicked.connect(self.copy_left_requested.emit)
        row2.addWidget(copy_left_btn)

        row2.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close_requested.emit)
        row2.addWidget(close_btn)

        layout.addLayout(row2)

    @property
    def search_text(self) -> str:
        return self.search_edit.text()

    @property
    def case_sensitive(self) -> bool:
        return self.case_check.isChecked()

    @property
    def use_regex(self) -> bool:
        return self.regex_check.isChecked()

    @property
    def scope(self) -> str:
        checked = self._scope_group.checkedId()
        return ["both", "left", "right"][checked]

    def focus_input(self) -> None:
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def set_match_info(self, current: int, total: int) -> None:
        if total == 0:
            self.match_label.setText("No matches")
        else:
            self.match_label.setText(f"Match {current} of {total}")

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_requested.emit()
        else:
            super().keyPressEvent(event)
