"""
Search Dialog - find text in comparison tree.
Matches dSPACE ComparisonViewer.Command.Search (Ctrl+F).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget,
)


class SearchDialog(QDialog):
    """Non-modal search dialog for the comparison tree."""

    search_next = Signal(str, bool)  # text, case_sensitive
    search_prev = Signal(str, bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Search")
        self.setMinimumWidth(400)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Search input
        input_row = QHBoxLayout()
        input_row.addWidget(QLabel("Find:"))
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Search text...")
        self._search_edit.returnPressed.connect(self._on_find_next)
        input_row.addWidget(self._search_edit)
        layout.addLayout(input_row)

        # Options
        self._case_check = QCheckBox("Case sensitive")
        layout.addWidget(self._case_check)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        prev_btn = QPushButton("Find Previous")
        prev_btn.clicked.connect(self._on_find_prev)
        btn_row.addWidget(prev_btn)

        next_btn = QPushButton("Find Next")
        next_btn.setDefault(True)
        next_btn.clicked.connect(self._on_find_next)
        btn_row.addWidget(next_btn)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

    def _on_find_next(self) -> None:
        text = self._search_edit.text()
        if text:
            self.search_next.emit(text, self._case_check.isChecked())

    def _on_find_prev(self) -> None:
        text = self._search_edit.text()
        if text:
            self.search_prev.emit(text, self._case_check.isChecked())

    def focus_search(self) -> None:
        self._search_edit.setFocus()
        self._search_edit.selectAll()
