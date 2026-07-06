"""
Launcher for the AUTOSAR Compare GUI.

Usage:
    python AutosarCompare/run_gui.py
"""

import sys
import os

# Ensure project root is on path for imports
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from AutosarCompare.gui.app import main

if __name__ == "__main__":
    main()
