"""
Application entry point for AUTOSAR Compare GUI.
"""

import sys
import logging

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from .main_window import MainWindow


def main():
    """Launch the AUTOSAR Compare GUI application."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    log_enabled = "--log" in sys.argv
    argv = [a for a in sys.argv if a != "--log"]

    app = QApplication(argv)
    app.setApplicationName("AUTOSAR Compare")
    app.setOrganizationName("AutosarCompare")

    # Global stylesheet
    app.setStyleSheet("""
        QMainWindow { background-color: white; }

        /* Tree view */
        QTreeView {
            font-size: 13px;
            font-family: 'Segoe UI', system-ui, sans-serif;
            border: 1px solid #d1d5db;
        }
        QTreeView::item { height: 24px; }

        /* Always-visible scrollbars */
        QScrollBar:vertical {
            background: #f1f5f9;
            width: 14px;
            border: none;
        }
        QScrollBar::handle:vertical {
            background: #94a3b8;
            min-height: 30px;
            border-radius: 4px;
            margin: 2px;
        }
        QScrollBar::handle:vertical:hover { background: #64748b; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QScrollBar:horizontal {
            background: #f1f5f9;
            height: 14px;
            border: none;
        }
        QScrollBar::handle:horizontal {
            background: #94a3b8;
            min-width: 30px;
            border-radius: 4px;
            margin: 2px;
        }
        QScrollBar::handle:horizontal:hover { background: #64748b; }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
            width: 0px;
        }

        /* Toolbar - visible buttons */
        QToolBar {
            background-color: #f9fafb;
            border-bottom: 1px solid #d1d5db;
            spacing: 3px;
            padding: 3px 6px;
        }
        QToolBar QToolButton {
            font-size: 12px;
            padding: 4px 10px;
            border-radius: 3px;
            border: 1px solid #d1d5db;
            background-color: #ffffff;
            color: #1f2937;
        }
        QToolBar QToolButton:hover {
            background-color: #e5e7eb;
            border-color: #9ca3af;
        }
        QToolBar QToolButton:pressed {
            background-color: #d1d5db;
        }
        QToolBar QToolButton:checked {
            background-color: #2563eb;
            color: white;
            border-color: #1d4ed8;
        }
        /* Dropdown buttons need extra right padding for the arrow */
        QToolBar QToolButton[popupMode="1"],
        QToolBar QToolButton::menu-button {
            padding-right: 20px;
        }
        QToolBar QToolButton::menu-indicator {
            subcontrol-position: right center;
            subcontrol-origin: padding;
            right: 4px;
        }
        QToolBar QToolButton::menu-arrow {
            width: 10px;
            height: 10px;
        }
        QToolBar QCheckBox {
            font-size: 12px;
            color: #1f2937;
            background-color: transparent;
            border: none;
            spacing: 4px;
            padding: 4px 6px;
        }
        QToolBar QCheckBox:hover {
            color: #1f2937;
            background-color: #e5e7eb;
            border: none;
            border-radius: 3px;
        }
        QToolBar QCheckBox::indicator {
            width: 14px;
            height: 14px;
            border: 1px solid #9ca3af;
            border-radius: 2px;
            background: white;
        }
        QToolBar QCheckBox::indicator:checked {
            background: #2563eb;
            border-color: #1d4ed8;
            image: none;
        }
        /* Prevent QToolButton wrapper from overriding checkbox styles */
        QToolBar QToolButton:has(QCheckBox),
        QToolBar > QWidget {
            background: transparent;
            border: none;
        }
        QToolBar::separator {
            width: 1px;
            background: #d1d5db;
            margin: 2px 4px;
        }

        /* Tab widget */
        QTabWidget::pane {
            border: 1px solid #d1d5db;
            background: white;
        }
        QTabBar::tab {
            padding: 6px 14px;
            font-size: 12px;
            border: 1px solid #d1d5db;
            border-bottom: none;
            background: #f9fafb;
            color: #374151;
            margin-right: 2px;
        }
        QTabBar::tab:selected {
            background: white;
            border-bottom: 2px solid #2563eb;
            font-weight: bold;
        }
        QTabBar::tab:hover {
            background: #e5e7eb;
        }

        /* Status bar */
        QStatusBar {
            background-color: #f3f4f6;
            border-top: 1px solid #d1d5db;
            font-size: 11px;
        }
        QStatusBar QLabel { margin: 0 8px; }

        /* Header - high contrast */
        QHeaderView::section {
            background-color: #e5e7eb;
            border: 1px solid #9ca3af;
            padding: 5px 10px;
            font-size: 12px;
            font-weight: bold;
            color: #111827;
        }

        /* Menu bar - always visible text */
        QMenuBar {
            background-color: #f9fafb;
            border-bottom: 1px solid #d1d5db;
        }
        QMenuBar::item {
            padding: 4px 10px;
            background: transparent;
            color: #1f2937;
        }
        QMenuBar::item:selected { background-color: #e5e7eb; }
        QMenuBar::item:pressed { background-color: #d1d5db; }
    """)

    window = MainWindow(log_enabled=log_enabled)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
