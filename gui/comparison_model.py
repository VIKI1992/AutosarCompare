"""
QAbstractItemModel wrapping the ComparisonItem tree from the backend.

Two model classes:
- SideComparisonModel: 2-column model (Name, Value) for one side.
  Column 0 is always the tree-decorated column, so expand/collapse arrows work.
- ComparisonFilterProxy: filter proxy for All/Diffs/Orphans/Same modes.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt, QSortFilterProxyModel, Signal
from PySide6.QtGui import QColor, QFont

from ..autosar_model import ItemKind
from ..comparator import ComparisonItem, ComparisonResult

# Custom roles
ROLE_RESULT = Qt.ItemDataRole.UserRole + 1
ROLE_ITEM_KIND = Qt.ItemDataRole.UserRole + 2
ROLE_COMPARISON_ITEM = Qt.ItemDataRole.UserRole + 3

# Row background colors
RESULT_COLORS = {
    ComparisonResult.EQUAL: QColor(255, 255, 255),
    ComparisonResult.DIFFERENT: QColor(254, 242, 242),
    ComparisonResult.LEFT_ORPHAN: QColor(240, 253, 244),
    ComparisonResult.RIGHT_ORPHAN: QColor(239, 246, 255),
    ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW: QColor(254, 252, 232),
}

SELECTED_COLOR = QColor(196, 181, 253)  # lavender — distinct from all result colors

RESULT_ICONS = {
    ComparisonResult.DIFFERENT: "\u2260",  # ≠
    ComparisonResult.LEFT_ORPHAN: "\u2190",  # ←
    ComparisonResult.RIGHT_ORPHAN: "\u2192",  # →
    ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW: "\u2022",  # •
}


class SideComparisonModel(QAbstractItemModel):
    """2-column tree model for one side (left or right).

    Column 0 = Name (with tree decoration / expand-collapse arrows)
    Column 1 = Value
    """

    value_edited = Signal(str)  # side ("left" or "right")

    def __init__(self, side: str, parent=None):
        super().__init__(parent)
        self._side = side  # "left" or "right"
        self._root: ComparisonItem | None = None
        self._edit_mode = False

    def set_edit_mode(self, enabled: bool) -> None:
        self._edit_mode = enabled

    def set_comparison(self, root: ComparisonItem | None) -> None:
        self.beginResetModel()
        self._root = root
        self.endResetModel()

    @property
    def root_item(self) -> ComparisonItem | None:
        return self._root

    def get_item(self, index: QModelIndex) -> ComparisonItem | None:
        if not index.isValid():
            return self._root
        return index.internalPointer()

    def index_for_item(self, item: ComparisonItem) -> QModelIndex:
        """Fast lookup: get the QModelIndex for a ComparisonItem by walking its parent chain.
        O(depth) instead of O(n) tree walk."""
        if item is self._root or item is None:
            return QModelIndex()
        # Build path from item to root
        path = []
        current = item
        while current is not None and current is not self._root:
            path.append(current)
            current = current.parent
        if not path:
            return QModelIndex()
        path.reverse()  # root-first order
        # Walk down from root creating indices
        parent_idx = QModelIndex()
        for node in path:
            if node.parent is None or node.parent is self._root:
                parent_item = self._root
            else:
                parent_item = node.parent
            if parent_item is None:
                return QModelIndex()
            row = -1
            for i, sibling in enumerate(parent_item.children):
                if sibling is node:
                    row = i
                    break
            if row < 0:
                return QModelIndex()
            parent_idx = self.createIndex(row, 0, node)
        return parent_idx

    def index(self, row: int, column: int, parent: QModelIndex = QModelIndex()) -> QModelIndex:
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        parent_item = self.get_item(parent) if parent.isValid() else self._root
        if parent_item is None:
            return QModelIndex()
        if row < len(parent_item.children):
            return self.createIndex(row, column, parent_item.children[row])
        return QModelIndex()

    def parent(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return QModelIndex()
        child_item = index.internalPointer()
        if child_item is None:
            return QModelIndex()
        parent_item = child_item.parent
        if parent_item is None or parent_item is self._root:
            return QModelIndex()
        grandparent = parent_item.parent if parent_item.parent else self._root
        if grandparent is None:
            return QModelIndex()
        for i, sibling in enumerate(grandparent.children):
            if sibling is parent_item:
                return self.createIndex(i, 0, parent_item)
        return QModelIndex()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.column() > 0:
            return 0
        item = self.get_item(parent) if parent.isValid() else self._root
        return len(item.children) if item else 0

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 2

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item: ComparisonItem = index.internalPointer()
        if item is None:
            return None

        col = index.column()

        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            if col == 0:
                # Name column
                icon = RESULT_ICONS.get(item.result, "")
                prefix = f"{icon} " if icon else ""
                name = item.left_name if self._side == "left" else item.right_name
                return f"{prefix}{name}"
            elif col == 1:
                return item.left_value if self._side == "left" else item.right_value

        elif role == Qt.ItemDataRole.BackgroundRole:
            return RESULT_COLORS.get(item.result, QColor(255, 255, 255))

        elif role == Qt.ItemDataRole.ForegroundRole:
            # Editable value cells get a distinct blue color
            if self._edit_mode and col == 1:
                elem = self._get_element(item)
                if self._get_editable_value_element(elem) is not None:
                    return QColor(37, 99, 235)  # blue for all editables
            if item.result == ComparisonResult.EQUAL:
                return QColor(107, 114, 128)
            return QColor(0, 0, 0)

        elif role == Qt.ItemDataRole.FontRole:
            is_editable = False
            if self._edit_mode and col == 1:
                elem = self._get_element(item)
                is_editable = self._get_editable_value_element(elem) is not None
            if item.result != ComparisonResult.EQUAL:
                font = QFont()
                font.setBold(True)
                if is_editable:
                    font.setUnderline(True)
                return font
            if is_editable:
                font = QFont()
                font.setUnderline(True)
                return font

        elif role == Qt.ItemDataRole.ToolTipRole:
            parts = []
            if item.left_element:
                parts.append(f"Left: {item.left_element.path}")
            if item.right_element:
                parts.append(f"Right: {item.right_element.path}")
            parts.append(f"Result: {item.result.value}")
            parts.append(f"Kind: {item.kind.value}")
            return "\n".join(parts)

        elif role == ROLE_RESULT:
            return item.result
        elif role == ROLE_ITEM_KIND:
            return item.kind
        elif role == ROLE_COMPARISON_ITEM:
            return item

        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            if section == 0:
                return "Name"
            elif section == 1:
                return "Value"
        return None

    def _get_element(self, item: ComparisonItem):
        """Get the element for this side, falling back to the other side for orphans."""
        elem = item.left_element if self._side == "left" else item.right_element
        if elem is None:
            elem = item.right_element if self._side == "left" else item.left_element
        return elem

    @staticmethod
    def _get_editable_value_element(elem):
        """For OBJECT elements (ECUC params), find the VALUE child to edit.

        Returns the element whose .value should be modified, or None.
        """
        if elem is None:
            return None
        if elem.kind in (ItemKind.VALUE, ItemKind.REFERENCE):
            if not elem.is_attribute_value:
                return elem
        # OBJECT with a VALUE child (e.g., EcucNumericalParamValue)
        if elem.kind == ItemKind.OBJECT:
            for child in elem.children:
                if child.tag == "VALUE" and child.kind == ItemKind.VALUE:
                    return child
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        # ItemIsEditable is always set so the delegate can open a read-only
        # editor for text selection. The delegate decides whether the editor
        # is actually writable (ECUC edit mode) or read-only (selection only).
        return (Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEditable)

    def is_cell_writable(self, index: QModelIndex) -> bool:
        """True if the cell should open a writable editor (ECUC edit mode)."""
        if not self._edit_mode or not index.isValid() or index.column() != 1:
            return False
        item = index.internalPointer()
        if item is None:
            return False
        elem = self._get_element(item)
        return self._get_editable_value_element(elem) is not None

    def setData(self, index: QModelIndex, value, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid() or index.column() != 1:
            return False
        item: ComparisonItem = index.internalPointer()
        if item is None:
            return False
        elem = self._get_element(item)
        target = self._get_editable_value_element(elem)
        if target is None:
            return False

        new_value = str(value).strip()
        if new_value == target.value:
            return False  # no change

        if not self._validate_value(target, new_value):
            return False

        # Update the element value
        target.value = new_value

        # Update comparison item display value (recalculate from parent element)
        if self._side == "left":
            item.left_value = elem.display_value
            item.left_name = elem.display_name
        else:
            item.right_value = elem.display_value
            item.right_name = elem.display_name

        # Update result based on whether both sides now match
        other_value = item.right_value if self._side == "left" else item.left_value
        my_value = item.left_value if self._side == "left" else item.right_value
        if item.left_element and item.right_element:
            if my_value == other_value:
                item.result = ComparisonResult.EQUAL
            else:
                item.result = ComparisonResult.DIFFERENT

        self.dataChanged.emit(index, index)
        self.value_edited.emit(self._side)
        return True

    @staticmethod
    def _validate_value(element, new_value: str) -> bool:
        """Check if new_value is acceptable for this element's type context."""
        if not new_value:
            return False
        parent = element.parent
        if parent and parent.autosar_type == "EcucNumericalParamValue":
            if new_value.lower() in ("true", "false"):
                return True
            try:
                float(new_value)
                return True
            except ValueError:
                return False
        return True


class ComparisonFilterProxy(QSortFilterProxyModel):
    """Filter proxy for showing All/Diffs/Orphans/Same modes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._filter_mode = "all"
        self._skip_uuids = False
        self.setRecursiveFilteringEnabled(True)

    def set_filter_mode(self, mode: str) -> None:
        self._filter_mode = mode
        self.invalidateFilter()

    def set_skip_uuids(self, enabled: bool) -> None:
        if self._skip_uuids == enabled:
            return
        self._skip_uuids = enabled
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        src = self.sourceModel()
        index = src.index(source_row, 0, source_parent)
        item = src.get_item(index)
        # Skip UUIDs takes precedence — UUID rows are hidden in every mode
        if self._skip_uuids and item is not None:
            if item.left_property == "Uuid" or item.right_property == "Uuid":
                return False
        if self._filter_mode == "all":
            return True
        if item is None:
            return True
        result = item.result
        if self._filter_mode == "diffs":
            return result != ComparisonResult.EQUAL
        elif self._filter_mode == "orphans":
            return result in (ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN,
                            ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW)
        elif self._filter_mode == "same":
            return result in (ComparisonResult.EQUAL, ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW)
        return True
