"""
Log panel — docked at the bottom of the file diff view.

Displays a chronological log of user actions and errors.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QTextEdit, QVBoxLayout, QWidget


class LogPanel(QWidget):
    """Scrollable log of actions and errors."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        self._text = QTextEdit()
        self._text.setReadOnly(True)
        self._text.setStyleSheet(
            "QTextEdit { font-family: 'Consolas', 'Courier New', monospace;"
            " font-size: 12px; background: #1e1e1e; color: #d4d4d4;"
            " border: none; }"
        )
        layout.addWidget(self._text, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self._text.clear)
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)

    def log(self, message: str, level: str = "info") -> None:
        """Append a log entry. level: 'info', 'action', 'warning', 'error'."""
        ts = datetime.now().strftime("%H:%M:%S")
        fmt = QTextCharFormat()

        if level == "error":
            fmt.setForeground(QColor(244, 67, 54))
            prefix = "ERROR"
        elif level == "warning":
            fmt.setForeground(QColor(255, 183, 77))
            prefix = "WARN "
        elif level == "action":
            fmt.setForeground(QColor(129, 199, 132))
            prefix = "ACT  "
        else:
            fmt.setForeground(QColor(176, 190, 197))
            prefix = "INFO "

        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        ts_fmt = QTextCharFormat()
        ts_fmt.setForeground(QColor(100, 100, 100))
        cursor.insertText(f"[{ts}] ", ts_fmt)
        cursor.insertText(f"{prefix}  ", fmt)
        cursor.insertText(f"{message}\n", fmt)

        self._text.setTextCursor(cursor)
        self._text.ensureCursorVisible()
