"""
New Session Dialog - file picker for left and right ARXML files.
Matches dSPACE ComparisonViewer.Command.NewSession.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget,
)

ARXML_FILTER = "ARXML Files (*.arxml);;XML Files (*.xml);;All Files (*)"


class NewSessionDialog(QDialog):
    """Dialog for selecting two ARXML files to compare."""

    files_selected = Signal(str, str)  # left_path, right_path

    def __init__(self, parent: QWidget | None = None, default_dir: str = ""):
        super().__init__(parent)
        self.setWindowTitle("File Diff")
        self.setMinimumWidth(560)
        self._default_dir = default_dir
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # Left file
        layout.addWidget(QLabel("Left File:"))
        left_row = QHBoxLayout()
        self._left_edit = QLineEdit()
        self._left_edit.setPlaceholderText("Select left ARXML file...")
        self._left_edit.setReadOnly(True)
        left_row.addWidget(self._left_edit)
        left_browse = QPushButton("Browse...")
        left_browse.clicked.connect(self._browse_left)
        left_row.addWidget(left_browse)
        layout.addLayout(left_row)

        # Right file
        layout.addWidget(QLabel("Right File:"))
        right_row = QHBoxLayout()
        self._right_edit = QLineEdit()
        self._right_edit.setPlaceholderText("Select right ARXML file...")
        self._right_edit.setReadOnly(True)
        right_row.addWidget(self._right_edit)
        right_browse = QPushButton("Browse...")
        right_browse.clicked.connect(self._browse_right)
        right_row.addWidget(right_browse)
        layout.addLayout(right_row)

        # Buttons
        layout.addSpacing(8)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        self._compare_btn = QPushButton("Compare")
        self._compare_btn.setEnabled(False)
        self._compare_btn.setDefault(True)
        self._compare_btn.clicked.connect(self._on_compare)
        self._compare_btn.setStyleSheet(
            "QPushButton { background-color: #2563eb; color: white; padding: 6px 20px; "
            "border-radius: 4px; } QPushButton:hover { background-color: #1d4ed8; } "
            "QPushButton:disabled { background-color: #93c5fd; }"
        )
        btn_row.addWidget(self._compare_btn)
        layout.addLayout(btn_row)

    def _browse_left(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Left ARXML File", self._default_dir, ARXML_FILTER
        )
        if path:
            self._left_edit.setText(path)
            self._default_dir = str(Path(path).parent)
            self._update_compare_btn()

    def _browse_right(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Right ARXML File", self._default_dir, ARXML_FILTER
        )
        if path:
            self._right_edit.setText(path)
            self._default_dir = str(Path(path).parent)
            self._update_compare_btn()

    def _update_compare_btn(self) -> None:
        self._compare_btn.setEnabled(
            bool(self._left_edit.text()) and bool(self._right_edit.text())
        )

    def _on_compare(self) -> None:
        left = self._left_edit.text()
        right = self._right_edit.text()
        if left and right:
            self.files_selected.emit(left, right)
            self.accept()
