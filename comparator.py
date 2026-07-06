"""
Two-Way AUTOSAR Comparison Engine

Performs semantic comparison of two ARXML files, producing a hierarchical
difference tree. Matches dSPACE AUTOSAR Compare behavior:

- Element alignment by shortName (split key)
- ECUC values sorted by DefinitionRef then Index
- Collection elements sorted by name
- 5 result types: Equal, Different, LeftOrphan, RightOrphan, EqualButDifferenceBelow
- Minor differences filtering
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .autosar_model import AutosarElement, AutosarFile, ItemKind


class ComparisonResult(Enum):
    """Result of comparing two items (from DiffReport_1-0-0.xsd)."""
    EQUAL = "Equal"
    DIFFERENT = "Different"
    LEFT_ORPHAN = "LeftOrphan"
    RIGHT_ORPHAN = "RightOrphan"
    EQUAL_BUT_DIFFERENCE_BELOW = "EqualButDifferenceBelow"


@dataclass
class ComparisonItem:
    """A node in the comparison tree."""

    kind: ItemKind
    result: ComparisonResult

    left_element: Optional[AutosarElement] = None
    right_element: Optional[AutosarElement] = None

    left_name: str = ""
    left_value: str = ""
    right_name: str = ""
    right_value: str = ""

    left_property: str = ""
    right_property: str = ""
    left_index: Optional[int] = None
    right_index: Optional[int] = None

    is_minor_difference: bool = False

    children: list[ComparisonItem] = field(default_factory=list)
    parent: Optional[ComparisonItem] = field(default=None, repr=False)

    # Internal tracking for merge operations
    comparison_id: int = 0
    is_resolved: bool = False
    resolved_by: str = ""
    resolved_with: str = ""

    @property
    def has_difference(self) -> bool:
        return self.result != ComparisonResult.EQUAL

    @property
    def is_orphan(self) -> bool:
        return self.result in (ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN)

    @property
    def left_path(self) -> str:
        if self.left_element:
            return self.left_element.path
        return ""

    @property
    def right_path(self) -> str:
        if self.right_element:
            return self.right_element.path
        return ""

    def get_all_descendants(self) -> list[ComparisonItem]:
        result = []
        for child in self.children:
            result.append(child)
            result.extend(child.get_all_descendants())
        return result

    def has_difference_below(self) -> bool:
        return any(d.has_difference for d in self.get_all_descendants())


@dataclass
class MinorDifferencesSet:
    """Configuration for properties considered minor differences."""
    name: str
    source_file: str = ""
    properties: set[str] = field(default_factory=set)

    def is_minor(self, property_name: str) -> bool:
        return property_name in self.properties


class Comparator:
    """Two-way AUTOSAR comparison engine."""

    _next_comparison_id: int = 0

    def __init__(self, minor_diffs: Optional[MinorDifferencesSet] = None):
        self.minor_diffs = minor_diffs
        self._next_comparison_id = 0

    def _new_id(self) -> int:
        self._next_comparison_id += 1
        return self._next_comparison_id

    def compare(self, left: AutosarFile, right: AutosarFile) -> ComparisonItem:
        """Compare two ARXML files and return the root comparison item."""
        self._next_comparison_id = 0
        root = self._compare_elements(left.root, right.root)
        return root

    def _compare_elements(
        self,
        left: Optional[AutosarElement],
        right: Optional[AutosarElement],
        parent: Optional[ComparisonItem] = None,
    ) -> ComparisonItem:
        """Compare two AUTOSAR elements recursively."""

        # Determine kind
        kind = ItemKind.OBJECT
        if left:
            kind = left.kind
        elif right:
            kind = right.kind

        item = ComparisonItem(
            kind=kind,
            result=ComparisonResult.EQUAL,
            left_element=left,
            right_element=right,
            left_name=left.display_name if left else "",
            right_name=right.display_name if right else "",
            left_value=left.display_value if left else "",
            right_value=right.display_value if right else "",
            left_property=left.role if left else "",
            right_property=right.role if right else "",
            parent=parent,
            comparison_id=self._new_id(),
        )

        # Orphan detection
        if left is None and right is not None:
            item.result = ComparisonResult.RIGHT_ORPHAN
            self._check_minor(item)
            return item
        if left is not None and right is None:
            item.result = ComparisonResult.LEFT_ORPHAN
            self._check_minor(item)
            return item

        assert left is not None and right is not None

        # Value comparison for leaf elements
        if kind in (ItemKind.VALUE, ItemKind.REFERENCE):
            if left.value != right.value:
                item.result = ComparisonResult.DIFFERENT
            self._check_minor(item)
            return item

        # Compare children
        if kind in (ItemKind.OBJECT_COLLECTION, ItemKind.VALUE_COLLECTION):
            self._compare_collection_children(left, right, item)
        else:
            self._compare_object_children(left, right, item)

        # Determine aggregate result
        if item.children:
            has_diff_children = any(c.has_difference for c in item.children)
            if has_diff_children:
                # Check if the object itself differs (name, type, etc.)
                if left.value != right.value or left.autosar_type != right.autosar_type:
                    item.result = ComparisonResult.DIFFERENT
                else:
                    item.result = ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW
            else:
                item.result = ComparisonResult.EQUAL
        else:
            # No children, compare values
            if left.value != right.value:
                item.result = ComparisonResult.DIFFERENT
            elif left.autosar_type != right.autosar_type:
                item.result = ComparisonResult.DIFFERENT

        self._check_minor(item)
        return item

    def _compare_collection_children(
        self,
        left: AutosarElement,
        right: AutosarElement,
        parent_item: ComparisonItem,
    ) -> None:
        """Compare children of a collection element by aligning on split key."""

        # Build alignment maps
        left_by_key = self._build_alignment_map(left.children)
        right_by_key = self._build_alignment_map(right.children)

        all_keys = list(dict.fromkeys(list(left_by_key.keys()) + list(right_by_key.keys())))
        # Sort keys for consistent output (dSPACE sorts collection elements by name)
        all_keys.sort()

        left_idx = 0
        right_idx = 0
        for key in all_keys:
            left_child = left_by_key.get(key)
            right_child = right_by_key.get(key)

            child_item = self._compare_elements(left_child, right_child, parent=parent_item)

            if left_child:
                child_item.left_index = left_idx
                left_idx += 1
            if right_child:
                child_item.right_index = right_idx
                right_idx += 1

            parent_item.children.append(child_item)

    def _compare_object_children(
        self,
        left: AutosarElement,
        right: AutosarElement,
        parent_item: ComparisonItem,
    ) -> None:
        """Compare children of an object element by role/tag matching."""

        # Group children by role (tag)
        left_by_role: dict[str, list[AutosarElement]] = {}
        for c in left.children:
            left_by_role.setdefault(c.role, []).append(c)

        right_by_role: dict[str, list[AutosarElement]] = {}
        for c in right.children:
            right_by_role.setdefault(c.role, []).append(c)

        all_roles = list(dict.fromkeys(
            list(left_by_role.keys()) + list(right_by_role.keys())
        ))
        all_roles.sort()

        for role in all_roles:
            left_children = left_by_role.get(role, [])
            right_children = right_by_role.get(role, [])

            if len(left_children) <= 1 and len(right_children) <= 1:
                # Simple 1:1 matching
                lc = left_children[0] if left_children else None
                rc = right_children[0] if right_children else None
                child_item = self._compare_elements(lc, rc, parent=parent_item)
                parent_item.children.append(child_item)
            else:
                # Multiple children with same role - align by split key
                self._align_and_compare_multiple(
                    left_children, right_children, parent_item
                )

    def _align_and_compare_multiple(
        self,
        left_list: list[AutosarElement],
        right_list: list[AutosarElement],
        parent_item: ComparisonItem,
    ) -> None:
        """Align and compare multiple elements sharing the same role."""
        left_by_key = self._build_alignment_map(left_list)
        right_by_key = self._build_alignment_map(right_list)

        all_keys = list(dict.fromkeys(
            list(left_by_key.keys()) + list(right_by_key.keys())
        ))
        all_keys.sort()

        for key in all_keys:
            lc = left_by_key.get(key)
            rc = right_by_key.get(key)
            child_item = self._compare_elements(lc, rc, parent=parent_item)
            parent_item.children.append(child_item)

    def _build_alignment_map(self, elements: list[AutosarElement]) -> dict[str, AutosarElement]:
        """Build a map from split key to element for alignment.

        Split key priority:
        1. shortName (primary key for Referrable elements)
        2. DEFINITION-REF value (for ECUC parameter/reference values)
        3. Role + index (fallback)
        """
        result: dict[str, AutosarElement] = {}
        index_counters: dict[str, int] = {}

        for elem in elements:
            key = self._get_split_key(elem, index_counters)
            # Handle duplicates by appending index
            if key in result:
                base_key = key
                counter = 1
                while key in result:
                    key = f"{base_key}#{counter}"
                    counter += 1
            result[key] = elem

        return result

    def _get_split_key(self, elem: AutosarElement, index_counters: dict[str, int]) -> str:
        """Get the split key for an element (used for alignment).

        Mirrors dSPACE behavior: elements aligned by shortName primarily,
        with ECUC values sorted by DefinitionRef.
        """
        # 1. shortName is the primary split key
        if elem.short_name:
            return elem.short_name

        # 2. For ECUC parameter values, use DEFINITION-REF as key
        def_ref = self._find_definition_ref(elem)
        if def_ref:
            return def_ref

        # 3. For references, use the reference path as key
        if elem.is_reference and elem.reference_path:
            return f"{elem.role}:{elem.reference_path}"

        # 4. For values, use role + value
        if elem.kind == ItemKind.VALUE and elem.value:
            return f"{elem.role}={elem.value}"

        # 5. Fallback: role + sequential index
        idx = index_counters.get(elem.role, 0)
        index_counters[elem.role] = idx + 1
        return f"{elem.role}[{idx}]"

    def _find_definition_ref(self, elem: AutosarElement) -> str:
        """Find DEFINITION-REF value in an element (for ECUC alignment)."""
        for child in elem.children:
            if child.tag == "DEFINITION-REF" and child.value:
                return child.value
        return ""

    def _check_minor(self, item: ComparisonItem) -> None:
        """Check if a difference is a minor difference."""
        if self.minor_diffs is None:
            return
        if item.result == ComparisonResult.EQUAL:
            return

        # Check if the property itself is minor
        prop = item.left_property or item.right_property
        if self.minor_diffs.is_minor(prop):
            item.is_minor_difference = True
            return

        # For items with children, check if ALL children are minor
        if item.children:
            diff_children = [c for c in item.children if c.has_difference]
            if diff_children and all(c.is_minor_difference for c in diff_children):
                item.is_minor_difference = True


class CustomAlignment:
    """Tracks custom alignments created by MatchRules."""

    def __init__(self):
        self.alignments: list[tuple[str, str, str]] = []  # (source_rule, left_path, right_path)
        self.matches: list[tuple[str, str, str]] = []  # (source_rule, left_path, right_path)

    def add_alignment(self, source: str, left_path: str, right_path: str) -> None:
        self.alignments.append((source, left_path, right_path))

    def add_match(self, source: str, left_path: str, right_path: str) -> None:
        self.matches.append((source, left_path, right_path))
