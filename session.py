"""
Session management for the JSON-RPC server.

Each session holds the in-memory state for a file comparison:
parsed files, comparison tree, and merge engine.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .arxml_parser import parse_arxml
from .arxml_writer import write_arxml
from .autosar_model import AutosarFile
from .comparator import Comparator, ComparisonItem, ComparisonResult
from .merge_engine import MergeEngine
from .rule_parser import CopyKind


@dataclass
class SessionStats:
    equal: int = 0
    different: int = 0
    left_orphans: int = 0
    right_orphans: int = 0
    equal_below: int = 0
    resolved: int = 0

    def to_dict(self) -> dict:
        return {
            "equal": self.equal,
            "different": self.different,
            "leftOrphans": self.left_orphans,
            "rightOrphans": self.right_orphans,
            "equalBelow": self.equal_below,
            "resolved": self.resolved,
        }


class Session:
    """Holds in-memory state for a file comparison session."""

    def __init__(self, left_path: str, right_path: str) -> None:
        self.session_id = str(uuid.uuid4())[:8]
        self.left_path = left_path
        self.right_path = right_path
        self.left_file: AutosarFile = parse_arxml(left_path)
        self.right_file: AutosarFile = parse_arxml(right_path)
        self.left_dirty = False
        self.right_dirty = False
        self.last_merge_result = None
        self.last_rule_set_path = ""
        self._compare()

    def _compare(self) -> None:
        comparator = Comparator()
        self.comparison_root = comparator.compare(self.left_file, self.right_file)
        self.merge_engine = MergeEngine(self.left_file, self.right_file)
        self.last_merge_result = None
        self.last_rule_set_path = ""
        self._build_index()

    def _build_index(self) -> None:
        """Build O(1) lookup from comparison_id to ComparisonItem."""
        self._id_index: dict[int, ComparisonItem] = {}
        self._walk_index(self.comparison_root)

    def _walk_index(self, item: ComparisonItem) -> None:
        self._id_index[item.comparison_id] = item
        for child in item.children:
            self._walk_index(child)

    def get_item(self, comparison_id: int) -> ComparisonItem | None:
        return self._id_index.get(comparison_id)

    def get_stats(self) -> SessionStats:
        stats = SessionStats()
        self._count_stats(self.comparison_root, stats)
        return stats

    def _count_stats(self, item: ComparisonItem, stats: SessionStats) -> None:
        if item.is_resolved:
            stats.resolved += 1
        elif item.result == ComparisonResult.EQUAL:
            stats.equal += 1
        elif item.result == ComparisonResult.DIFFERENT:
            stats.different += 1
        elif item.result == ComparisonResult.LEFT_ORPHAN:
            stats.left_orphans += 1
        elif item.result == ComparisonResult.RIGHT_ORPHAN:
            stats.right_orphans += 1
        elif item.result == ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW:
            stats.equal_below += 1
        for child in item.children:
            self._count_stats(child, stats)

    def copy_element(self, comparison_id: int, direction: str,
                     copy_kind: str = "Deep") -> ComparisonItem | None:
        item = self.get_item(comparison_id)
        if item is None:
            return None
        ck = CopyKind[copy_kind.upper()]
        if direction == "right":
            self.merge_engine.copy_right(item, ck, "VSCodeCopy")
            self.right_dirty = True
        elif direction == "left":
            self.merge_engine.copy_left(item, ck, "VSCodeCopy")
            self.left_dirty = True
        return item

    def bulk_copy(self, direction: str, filter_type: str) -> int:
        """Copy all matching items. Returns count of items copied."""
        filter_fn = {
            "all": lambda r: r in (ComparisonResult.DIFFERENT,
                                   ComparisonResult.LEFT_ORPHAN,
                                   ComparisonResult.RIGHT_ORPHAN),
            "diffs": lambda r: r == ComparisonResult.DIFFERENT,
            "orphans": lambda r: r in (ComparisonResult.LEFT_ORPHAN,
                                       ComparisonResult.RIGHT_ORPHAN),
        }.get(filter_type)
        if filter_fn is None:
            return 0

        targets: list[ComparisonItem] = []
        self._collect_leaf_diffs(self.comparison_root, filter_fn, targets)

        for item in targets:
            if direction == "right":
                self.merge_engine.copy_right(item, CopyKind.DEEP, "BulkCopy")
            else:
                self.merge_engine.copy_left(item, CopyKind.DEEP, "BulkCopy")

        if targets:
            if direction == "right":
                self.right_dirty = True
            else:
                self.left_dirty = True
        return len(targets)

    def _collect_leaf_diffs(self, item: ComparisonItem, filter_fn,
                            targets: list[ComparisonItem]) -> None:
        if filter_fn(item.result):
            has_matching_child = any(
                filter_fn(c.result) or c.result == ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW
                for c in item.children
            )
            if not has_matching_child:
                targets.append(item)
                return
        for child in item.children:
            self._collect_leaf_diffs(child, filter_fn, targets)

    def save(self, side: str | None = None) -> list[str]:
        """Save dirty file(s). Returns list of saved paths."""
        saved = []
        if (side is None or side == "left") and self.left_dirty:
            write_arxml(self.left_file, self.left_path)
            self.left_dirty = False
            saved.append(self.left_path)
        if (side is None or side == "right") and self.right_dirty:
            write_arxml(self.right_file, self.right_path)
            self.right_dirty = False
            saved.append(self.right_path)
        return saved

    def save_as(self, side: str, output_path: str) -> None:
        if side == "left":
            write_arxml(self.left_file, output_path)
        elif side == "right":
            write_arxml(self.right_file, output_path)

    def swap(self) -> None:
        self.left_path, self.right_path = self.right_path, self.left_path
        self.left_file, self.right_file = self.right_file, self.left_file
        self.left_dirty, self.right_dirty = self.right_dirty, self.left_dirty
        self._compare()

    def reload(self) -> None:
        self.left_file = parse_arxml(self.left_path)
        self.right_file = parse_arxml(self.right_path)
        self.left_dirty = False
        self.right_dirty = False
        self._compare()

    def search(self, text: str, case_sensitive: bool = False,
               start_id: int | None = None, forward: bool = True) -> int | None:
        """Search for text in element names/values. Returns comparison_id or None."""
        items = list(self._id_index.values())
        if not case_sensitive:
            text = text.lower()

        start_idx = 0
        if start_id is not None:
            for i, item in enumerate(items):
                if item.comparison_id == start_id:
                    start_idx = i + (1 if forward else -1)
                    break

        n = len(items)
        for offset in range(n):
            idx = (start_idx + (offset if forward else -offset)) % n
            item = items[idx]
            fields = [item.left_name, item.left_value, item.right_name, item.right_value]
            for f in fields:
                check = f if case_sensitive else f.lower()
                if text in check:
                    return item.comparison_id
        return None


def serialize_node(item: ComparisonItem, depth: int = 0,
                   max_depth: int = 3) -> dict:
    """Serialize a ComparisonItem to a JSON-compatible dict."""
    node = {
        "id": item.comparison_id,
        "kind": item.kind.value,
        "result": item.result.value,
        "leftName": item.left_name,
        "leftValue": item.left_value,
        "rightName": item.right_name,
        "rightValue": item.right_value,
        "leftProperty": item.left_property,
        "rightProperty": item.right_property,
        "isResolved": item.is_resolved,
        "isMinorDifference": item.is_minor_difference,
        "childCount": len(item.children),
    }
    if depth < max_depth and item.children:
        node["children"] = [
            serialize_node(child, depth + 1, max_depth)
            for child in item.children
        ]
    return node
