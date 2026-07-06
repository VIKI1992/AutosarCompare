"""
Custom vertical scrollbar with colored diff markers (minimap).

Paints small colored ticks on the scrollbar track to show the distribution
of diffs, orphans, and other non-equal items at their proportional positions.
The handle is drawn on top of the markers with high contrast.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QScrollBar, QStyleOptionSlider, QStyle


class DiffScrollBar(QScrollBar):
    """Vertical scrollbar with colored diff markers on the track."""

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Vertical, parent)
        self._markers: list[tuple[float, QColor]] = []
        self.setStyleSheet(
            "QScrollBar:vertical {"
            "  background: #e8eaed;"
            "  width: 18px;"
            "  border: none;"
            "}"
            "QScrollBar::handle:vertical {"
            "  background: #5f6368;"
            "  min-height: 30px;"
            "  border-radius: 4px;"
            "  margin: 2px;"
            "}"
            "QScrollBar::handle:vertical:hover {"
            "  background: #3c4043;"
            "}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
            "  height: 0px;"
            "}"
        )

    def set_markers(self, markers: list[tuple[float, QColor]]) -> None:
        """Set markers as (position_ratio 0.0-1.0, color) pairs."""
        self._markers = markers
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._markers:
            return

        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_ScrollBar, opt,
            QStyle.SubControl.SC_ScrollBarGroove, self,
        )

        if groove.height() <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        track_top = groove.top()
        track_h = groove.height()
        bar_w = groove.width()
        bar_left = groove.left()
        tick_h = 3

        for ratio, color in self._markers:
            y = track_top + int(ratio * track_h)
            y = max(track_top, min(y, track_top + track_h - tick_h))
            painter.fillRect(bar_left + 2, y, bar_w - 4, tick_h, color)

        painter.end()
