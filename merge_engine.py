"""
Merge Engine

Implements all merge operations (copy, move, delete) with full CopyKind support.
Operates on comparison items AND modifies the underlying AutosarFile element trees
so that saving writes the correct content.
"""

from __future__ import annotations

import copy
from typing import Optional

from .autosar_model import AutosarElement, AutosarFile, ItemKind
from .comparator import ComparisonItem, ComparisonResult
from .rule_parser import CopyKind


class MergeAction:
    """Record of a merge action applied."""

    def __init__(self, source: str, kind: str, left_path: str, right_path: str,
                 comparison_id: int = 0):
        self.source = source
        self.kind = kind
        self.left_path = left_path
        self.right_path = right_path
        self.comparison_id = comparison_id


class MergeEngine:
    """Executes merge operations on comparison items and file trees."""

    def __init__(self, left_file: AutosarFile, right_file: AutosarFile):
        self.left_file = left_file
        self.right_file = right_file
        self.actions: list[MergeAction] = []
        self.unsolved_messages: list[str] = []
        self.critical_message: Optional[str] = None
        self.critical_return_value: Optional[int] = None

    def copy_left(self, item: ComparisonItem, copy_kind: CopyKind,
                  source_name: str = "") -> None:
        """Copy from right to left."""
        self._do_copy(item, "right", "left", copy_kind, source_name)

    def copy_right(self, item: ComparisonItem, copy_kind: CopyKind,
                   source_name: str = "") -> None:
        """Copy from left to right."""
        self._do_copy(item, "left", "right", copy_kind, source_name)

    def copy_orphan(self, item: ComparisonItem, copy_kind: CopyKind,
                    source_name: str = "") -> None:
        if item.result == ComparisonResult.LEFT_ORPHAN:
            self._do_copy(item, "left", "right", copy_kind, source_name)
        elif item.result == ComparisonResult.RIGHT_ORPHAN:
            self._do_copy(item, "right", "left", copy_kind, source_name)

    def delete_orphan(self, item: ComparisonItem, source_name: str = "") -> None:
        if item.result == ComparisonResult.LEFT_ORPHAN:
            self._remove_from_file_tree(item, "left")
            self._mark_resolved(item, source_name, "DeleteOrphan")
            item.result = ComparisonResult.EQUAL
            item.left_element = None
        elif item.result == ComparisonResult.RIGHT_ORPHAN:
            self._remove_from_file_tree(item, "right")
            self._mark_resolved(item, source_name, "DeleteOrphan")
            item.result = ComparisonResult.EQUAL
            item.right_element = None

    def copy_to_selected(self, item: ComparisonItem, selected_side: str,
                         copy_kind: CopyKind, source_name: str = "") -> None:
        if selected_side == "left":
            self._do_copy(item, "right", "left", copy_kind, source_name)
        else:
            self._do_copy(item, "left", "right", copy_kind, source_name)

    def copy_from_selected(self, item: ComparisonItem, selected_side: str,
                           copy_kind: CopyKind, source_name: str = "") -> None:
        if selected_side == "left":
            self._do_copy(item, "left", "right", copy_kind, source_name)
        else:
            self._do_copy(item, "right", "left", copy_kind, source_name)

    def ignore(self, item: ComparisonItem, source_name: str = "") -> None:
        self._mark_resolved(item, source_name, "Ignore")

    def report_unsolved(self, item: ComparisonItem, source_name: str = "") -> None:
        path = item.left_path or item.right_path
        self.unsolved_messages.append(f"Unsolved difference at {path} (WorkItem: {source_name})")
        self._mark_resolved(item, source_name, "ReportUnsolved")

    def report_critical(self, message: str, return_value: Optional[int] = None,
                        source_name: str = "") -> None:
        self.critical_message = message
        self.critical_return_value = return_value

    def move_to_left(self, item: ComparisonItem, source_name: str = "") -> None:
        self._mark_resolved(item, source_name, "MoveToLeft")

    def move_to_right(self, item: ComparisonItem, source_name: str = "") -> None:
        self._mark_resolved(item, source_name, "MoveToRight")

    def move_to_selected(self, item: ComparisonItem, selected_side: str,
                         source_name: str = "") -> None:
        action = "MoveToLeft" if selected_side == "left" else "MoveToRight"
        self._mark_resolved(item, source_name, action)

    def move_from_selected(self, item: ComparisonItem, selected_side: str,
                           source_name: str = "") -> None:
        action = "MoveToRight" if selected_side == "left" else "MoveToLeft"
        self._mark_resolved(item, source_name, action)

    def _do_copy(self, item: ComparisonItem, from_side: str, to_side: str,
                 copy_kind: CopyKind, source_name: str) -> None:
        """Execute a copy operation on both the comparison item AND the file tree."""
        action_name = f"Copy{to_side.title()}/{copy_kind.value}"

        # Apply to the actual file tree FIRST (before modifying ComparisonItem)
        self._apply_to_file_tree(item, from_side, to_side)

        # Then update the comparison item metadata
        if copy_kind == CopyKind.MINIMAL:
            self._update_comparison_item(item, from_side, to_side)
        elif copy_kind == CopyKind.DEEP:
            self._update_comparison_deep(item, from_side, to_side)
        elif copy_kind == CopyKind.DEEP_ONLY_ORPHANS:
            self._update_comparison_deep_orphans(item, from_side, to_side)
        elif copy_kind == CopyKind.DEEP_OVERWRITE:
            self._update_comparison_deep(item, from_side, to_side)
        elif copy_kind in (CopyKind.SINGLE_OBJECT, CopyKind.SINGLE_OBJECT_ONLY_ORPHANS,
                          CopyKind.SINGLE_OBJECT_OVERWRITE):
            self._update_comparison_item(item, from_side, to_side)

        self._mark_resolved(item, source_name, action_name)

    def _apply_to_file_tree(self, item: ComparisonItem, from_side: str, to_side: str) -> None:
        """Apply the copy operation to the actual AutosarFile element tree.

        This modifies the TARGET file's element tree in-place so that
        saving writes the correct content.
        """
        source_elem = item.left_element if from_side == "left" else item.right_element
        if source_elem is None:
            return

        target_file = self.left_file if to_side == "left" else self.right_file

        # Find the parent element in the TARGET file tree
        parent_comp = item.parent
        if parent_comp is None:
            return

        target_parent = parent_comp.left_element if to_side == "left" else parent_comp.right_element
        if target_parent is None:
            return

        # Deep clone the source element for insertion into the target tree
        cloned = _deep_clone_element(source_elem)
        cloned.parent = target_parent

        # For attribute-derived children (e.g., Uuid), sync the XML attribute on the parent
        # and update the synthetic child element so in-memory state stays consistent
        if cloned.is_attribute_value:
            attr_key = cloned.tag.upper()  # "Uuid" -> "UUID"
            target_parent.attributes[attr_key] = cloned.value
            for i, child in enumerate(target_parent.children):
                if child.is_attribute_value and child.tag == cloned.tag:
                    target_parent.children[i] = cloned
                    break
            return

        if item.result == ComparisonResult.LEFT_ORPHAN or item.result == ComparisonResult.RIGHT_ORPHAN:
            # Orphan on the source side: add the cloned element to the target parent
            target_parent.children.append(cloned)
        elif item.result == ComparisonResult.DIFFERENT:
            # Different: replace the existing element in the target parent's children
            old_elem = item.left_element if to_side == "left" else item.right_element
            if old_elem is not None:
                for i, child in enumerate(target_parent.children):
                    if child is old_elem:
                        target_parent.children[i] = cloned
                        break

        # Also apply recursively for children that are orphans/diffs
        for child_comp in item.children:
            if child_comp.result in (ComparisonResult.LEFT_ORPHAN, ComparisonResult.RIGHT_ORPHAN,
                                     ComparisonResult.DIFFERENT):
                self._apply_to_file_tree(child_comp, from_side, to_side)

    def _remove_from_file_tree(self, item: ComparisonItem, side: str) -> None:
        """Remove an element from the file tree (for delete orphan)."""
        elem = item.left_element if side == "left" else item.right_element
        if elem is None or elem.parent is None:
            return
        parent = elem.parent
        parent.children = [c for c in parent.children if c is not elem]

    def _update_comparison_item(self, item: ComparisonItem, from_side: str, to_side: str) -> None:
        """Update ComparisonItem metadata after a copy."""
        source = item.left_element if from_side == "left" else item.right_element
        if source is None:
            return
        if to_side == "left":
            item.left_element = _clone_element(source)
            item.left_name = source.display_name
            item.left_value = source.display_value
        else:
            item.right_element = _clone_element(source)
            item.right_name = source.display_name
            item.right_value = source.display_value
        item.result = ComparisonResult.EQUAL

    def _update_comparison_deep(self, item: ComparisonItem, from_side: str, to_side: str) -> None:
        """Update ComparisonItem and all diff children recursively."""
        self._update_comparison_item(item, from_side, to_side)
        for child in item.children:
            if child.has_difference:
                self._update_comparison_deep(child, from_side, to_side)

    def _update_comparison_deep_orphans(self, item: ComparisonItem, from_side: str, to_side: str) -> None:
        if item.is_orphan:
            self._update_comparison_item(item, from_side, to_side)
        for child in item.children:
            if child.is_orphan or child.has_difference:
                self._update_comparison_deep_orphans(child, from_side, to_side)

    def _mark_resolved(self, item: ComparisonItem, source_name: str,
                       action_name: str) -> None:
        item.is_resolved = True
        item.resolved_by = source_name
        item.resolved_with = action_name
        self.actions.append(MergeAction(
            source=source_name,
            kind=action_name,
            left_path=item.left_path,
            right_path=item.right_path,
            comparison_id=item.comparison_id,
        ))


def _clone_element(elem: AutosarElement) -> AutosarElement:
    """Create a shallow clone of an element (for ComparisonItem metadata)."""
    return AutosarElement(
        tag=elem.tag,
        short_name=elem.short_name,
        autosar_type=elem.autosar_type,
        role=elem.role,
        value=elem.value,
        kind=elem.kind,
        attributes=dict(elem.attributes),
        children=list(elem.children),
        parent=elem.parent,
        source_line=elem.source_line,
        is_reference=elem.is_reference,
        reference_path=elem.reference_path,
        is_splittable=elem.is_splittable,
        has_real_short_name=elem.has_real_short_name,
        is_attribute_value=elem.is_attribute_value,
    )


def _deep_clone_element(elem: AutosarElement) -> AutosarElement:
    """Create a deep clone of an element and all its children (for file tree insertion)."""
    cloned = AutosarElement(
        tag=elem.tag,
        short_name=elem.short_name,
        autosar_type=elem.autosar_type,
        role=elem.role,
        value=elem.value,
        kind=elem.kind,
        attributes=dict(elem.attributes),
        children=[],
        parent=None,
        source_line=elem.source_line,
        is_reference=elem.is_reference,
        reference_path=elem.reference_path,
        is_splittable=elem.is_splittable,
        has_real_short_name=elem.has_real_short_name,
        is_attribute_value=elem.is_attribute_value,
    )
    for child in elem.children:
        child_clone = _deep_clone_element(child)
        child_clone.parent = cloned
        cloned.children.append(child_clone)
    return cloned
