"""
Directory Compare Dialog - batch compare all ARXML files in two directories.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...arxml_parser import parse_arxml
from ...comparator import Comparator, ComparisonResult
from ...folder_matcher import detect_common_prefix, match_folder_files
from ..folder_diff_view import _count_comparison


class DirectoryCompareDialog(QDialog):
    """Dialog for comparing all ARXML files in two directories."""

    file_pair_selected = Signal(str, str)  # left_path, right_path

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Compare Directories")
        self.setMinimumSize(700, 500)
        self._left_dir = ""
        self._right_dir = ""
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Directory pickers
        dir_row = QHBoxLayout()

        left_btn = QPushButton("Select Left Directory...")
        left_btn.clicked.connect(self._browse_left)
        dir_row.addWidget(left_btn)
        self._left_label = QLabel("No directory selected")
        self._left_label.setStyleSheet("color: gray;")
        dir_row.addWidget(self._left_label, 1)

        right_btn = QPushButton("Select Right Directory...")
        right_btn.clicked.connect(self._browse_right)
        dir_row.addWidget(right_btn)
        self._right_label = QLabel("No directory selected")
        self._right_label.setStyleSheet("color: gray;")
        dir_row.addWidget(self._right_label, 1)

        layout.addLayout(dir_row)

        # Prefix stripping row
        prefix_row = QHBoxLayout()
        self._strip_checkbox = QCheckBox("Strip filename prefixes")
        self._strip_checkbox.toggled.connect(self._on_strip_toggled)
        prefix_row.addWidget(self._strip_checkbox)
        prefix_row.addWidget(QLabel("Left prefix:"))
        self._left_prefix_edit = QLineEdit()
        self._left_prefix_edit.setPlaceholderText("e.g. Front_ECU_")
        self._left_prefix_edit.setMaximumWidth(180)
        self._left_prefix_edit.setEnabled(False)
        prefix_row.addWidget(self._left_prefix_edit)
        prefix_row.addWidget(QLabel("Right prefix:"))
        self._right_prefix_edit = QLineEdit()
        self._right_prefix_edit.setPlaceholderText("e.g. Rear_ECU_")
        self._right_prefix_edit.setMaximumWidth(180)
        self._right_prefix_edit.setEnabled(False)
        prefix_row.addWidget(self._right_prefix_edit)
        self._auto_detect_btn = QPushButton("Auto-Detect")
        self._auto_detect_btn.setEnabled(False)
        self._auto_detect_btn.clicked.connect(self._auto_detect_prefixes)
        prefix_row.addWidget(self._auto_detect_btn)
        prefix_row.addStretch()
        layout.addLayout(prefix_row)

        # Compare button
        btn_row = QHBoxLayout()
        self._compare_btn = QPushButton("Compare Directories")
        self._compare_btn.setEnabled(False)
        self._compare_btn.clicked.connect(self._run_compare)
        btn_row.addWidget(self._compare_btn)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Results table
        self._table = QTableWidget()
        self._table.setColumnCount(3)
        self._table.setHorizontalHeaderLabels(["File", "Status", "Action"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self._table)

        # Summary
        self._summary = QLabel("")
        self._summary.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(self._summary)

    def _browse_left(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Left Directory")
        if path:
            self._left_dir = path
            count = len(list(Path(path).glob("*.arxml")))
            self._left_label.setText(f"{path} ({count} .arxml files)")
            self._left_label.setStyleSheet("")
            self._update_compare_btn()

    def _browse_right(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Right Directory")
        if path:
            self._right_dir = path
            count = len(list(Path(path).glob("*.arxml")))
            self._right_label.setText(f"{path} ({count} .arxml files)")
            self._right_label.setStyleSheet("")
            self._update_compare_btn()

    def _update_compare_btn(self) -> None:
        self._compare_btn.setEnabled(bool(self._left_dir) and bool(self._right_dir))

    def _on_strip_toggled(self, checked: bool) -> None:
        self._left_prefix_edit.setEnabled(checked)
        self._right_prefix_edit.setEnabled(checked)
        self._auto_detect_btn.setEnabled(checked)

    def _auto_detect_prefixes(self) -> None:
        if self._left_dir:
            lp = detect_common_prefix(Path(self._left_dir), recursive=False)
            self._left_prefix_edit.setText(lp)
        if self._right_dir:
            rp = detect_common_prefix(Path(self._right_dir), recursive=False)
            self._right_prefix_edit.setText(rp)

    def _run_compare(self) -> None:
        left_prefix = ""
        right_prefix = ""
        if self._strip_checkbox.isChecked():
            left_prefix = self._left_prefix_edit.text().strip()
            right_prefix = self._right_prefix_edit.text().strip()

        pairs = match_folder_files(
            Path(self._left_dir), Path(self._right_dir),
            left_prefix=left_prefix,
            right_prefix=right_prefix,
            recursive=False,
        )

        self._table.setRowCount(0)
        self._table.setRowCount(len(pairs))

        counts = {"different": 0, "uuid_only": 0, "left_only": 0, "right_only": 0, "identical": 0}

        for row, pair in enumerate(pairs):
            # Build display name: show both filenames if they differ
            left_name = Path(pair.left_rel).name if pair.left_rel else ""
            right_name = Path(pair.right_rel).name if pair.right_rel else ""
            if left_name and right_name and left_name != right_name:
                display_name = f"{left_name}  /  {right_name}"
            else:
                display_name = left_name or right_name

            name_item = QTableWidgetItem(display_name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            if pair.left_abs and pair.right_abs:
                try:
                    left_doc = parse_arxml(str(pair.left_abs))
                    right_doc = parse_arxml(str(pair.right_abs))
                    comp = Comparator()
                    result = comp.compare(left_doc, right_doc)

                    if result.result == ComparisonResult.EQUAL:
                        status = "Identical"
                        color = QColor(107, 114, 128)
                        bg = QColor(255, 255, 255)
                        counts["identical"] += 1
                    else:
                        n_diffs, n_uuid, n_lo, n_ro = _count_comparison(result)
                        if n_diffs == 0 and n_lo == 0 and n_ro == 0 and n_uuid > 0:
                            status = f"UUID only ({n_uuid})"
                            color = QColor(133, 100, 4)
                            bg = QColor(254, 252, 232)
                            counts["uuid_only"] += 1
                        else:
                            status = "Different"
                            color = QColor(185, 28, 28)
                            bg = QColor(254, 242, 242)
                            counts["different"] += 1
                except Exception:
                    status = "Error"
                    color = QColor(185, 28, 28)
                    bg = QColor(254, 242, 242)
                    counts["different"] += 1

                status_item = QTableWidgetItem(status)
                status_item.setForeground(color)

                for item in [name_item, status_item]:
                    item.setBackground(bg)

                self._table.setItem(row, 0, name_item)
                self._table.setItem(row, 1, status_item)

                if status in ("Different", ) or status.startswith("UUID only"):
                    action_btn = QPushButton("Compare")
                    action_btn.setStyleSheet("color: #2563eb; border: none; text-decoration: underline;")
                    lp, rp = str(pair.left_abs), str(pair.right_abs)
                    action_btn.clicked.connect(lambda checked, l=lp, r=rp: self._open_pair(l, r))
                    self._table.setCellWidget(row, 2, action_btn)

            elif pair.left_abs:
                name_item.setBackground(QColor(240, 253, 244))
                name_item.setForeground(QColor(22, 101, 52))
                status_item = QTableWidgetItem("Left only")
                status_item.setForeground(QColor(22, 101, 52))
                status_item.setBackground(QColor(240, 253, 244))
                self._table.setItem(row, 0, name_item)
                self._table.setItem(row, 1, status_item)
                counts["left_only"] += 1

            else:
                name_item.setBackground(QColor(239, 246, 255))
                name_item.setForeground(QColor(30, 64, 175))
                status_item = QTableWidgetItem("Right only")
                status_item.setForeground(QColor(30, 64, 175))
                status_item.setBackground(QColor(239, 246, 255))
                self._table.setItem(row, 0, name_item)
                self._table.setItem(row, 1, status_item)
                counts["right_only"] += 1

        self._summary.setText(
            f"{counts['different']} different, {counts['uuid_only']} UUID only, "
            f"{counts['left_only']} left only, {counts['right_only']} right only, "
            f"{counts['identical']} identical"
        )

    def _open_pair(self, left: str, right: str) -> None:
        self.file_pair_selected.emit(left, right)
        self.close()
