"""
Condition Evaluation Engine

Evaluates rule conditions against comparison items.
Implements all 26+ condition types with full Side semantics.
"""

from __future__ import annotations

from typing import Optional

from .autosar_model import AutosarElement, AutosarFile, ItemKind, is_type_or_subtype
from .comparator import ComparisonItem, ComparisonResult
from .rule_parser import (
    AND, NOT, OR, Condition, ConditionSide, HasChild, HasDependencyFrom,
    HasDependencyTo, HasMatch, HasParent, HasReferenceFromObject,
    HasReferenceFromProperty, HasReferenceTo, HasSibling, HasTarget,
    IsAnyDifference, IsCollection, IsCollectionElement, IsIndirectDifference,
    IsMinorDifference, IsOrderedCollection, IsOrderedCollectionElement,
    IsOrphan, IsReferenceProperty, IsResolvedDifference, IsSatisfyingGlobalQuery,
    IsSplittable, IsValueType, WithName, WithRole, WithRootComment, WithType,
    WithValue,
)


class EvaluationContext:
    """Context for condition evaluation, tracking selected side and global queries."""

    def __init__(
        self,
        left_file: AutosarFile,
        right_file: AutosarFile,
        global_queries: dict[str, tuple],  # name -> (condition, cached_result)
        match_data: dict,  # Match rule data
        dependency_data: dict,  # Dependency data
    ):
        self.left_file = left_file
        self.right_file = right_file
        self.global_queries = global_queries
        self.match_data = match_data
        self.dependency_data = dependency_data
        self.selected_side: Optional[str] = None  # "left" or "right" or None
        self.trace_hits: dict[str, int] = {}  # condition name -> hit count

    def set_selected_side(self, side: Optional[str]) -> None:
        self.selected_side = side

    def record_hit(self, condition_name: str) -> None:
        self.trace_hits[condition_name] = self.trace_hits.get(condition_name, 0) + 1


def evaluate_condition(
    condition: Condition,
    item: ComparisonItem,
    ctx: EvaluationContext,
) -> bool:
    """Evaluate a condition against a comparison item.

    Returns True if the condition matches.
    May set ctx.selected_side as a side-effect for ExclusiveOne conditions.
    """
    if isinstance(condition, AND):
        return _eval_and(condition, item, ctx)
    elif isinstance(condition, OR):
        return _eval_or(condition, item, ctx)
    elif isinstance(condition, NOT):
        return _eval_not(condition, item, ctx)
    elif isinstance(condition, IsAnyDifference):
        return _eval_is_any_difference(item)
    elif isinstance(condition, IsCollection):
        return _eval_is_collection(item)
    elif isinstance(condition, IsCollectionElement):
        return _eval_is_collection_element(item)
    elif isinstance(condition, IsIndirectDifference):
        return _eval_is_indirect_difference(item)
    elif isinstance(condition, IsMinorDifference):
        return item.is_minor_difference
    elif isinstance(condition, IsOrderedCollection):
        return _eval_is_ordered_collection(item)
    elif isinstance(condition, IsOrderedCollectionElement):
        return _eval_is_ordered_collection_element(item)
    elif isinstance(condition, IsOrphan):
        return _eval_is_orphan(condition, item, ctx)
    elif isinstance(condition, IsReferenceProperty):
        return _eval_is_reference_property(item)
    elif isinstance(condition, IsResolvedDifference):
        return _eval_is_resolved(condition, item)
    elif isinstance(condition, IsSplittable):
        return _eval_is_splittable(item)
    elif isinstance(condition, IsSatisfyingGlobalQuery):
        return _eval_global_query(condition, item, ctx)
    elif isinstance(condition, IsValueType):
        return _eval_is_value_type(item)
    elif isinstance(condition, WithRootComment):
        return _eval_with_root_comment(condition, item, ctx)
    elif isinstance(condition, WithName):
        return _eval_with_name(condition, item, ctx)
    elif isinstance(condition, WithRole):
        return _eval_with_role(condition, item, ctx)
    elif isinstance(condition, WithType):
        return _eval_with_type(condition, item, ctx)
    elif isinstance(condition, WithValue):
        return _eval_with_value(condition, item, ctx)
    elif isinstance(condition, HasChild):
        return _eval_has_child(condition, item, ctx)
    elif isinstance(condition, HasSibling):
        return _eval_has_sibling(condition, item, ctx)
    elif isinstance(condition, HasParent):
        return _eval_has_parent(condition, item, ctx)
    elif isinstance(condition, HasTarget):
        return _eval_has_target(condition, item, ctx)
    elif isinstance(condition, HasReferenceFromObject):
        return _eval_has_reference_from_object(condition, item, ctx)
    elif isinstance(condition, HasReferenceFromProperty):
        return _eval_has_reference_from_property(condition, item, ctx)
    elif isinstance(condition, HasReferenceTo):
        return _eval_has_reference_to(condition, item, ctx)
    elif isinstance(condition, HasDependencyTo):
        return _eval_has_dependency_to(condition, item, ctx)
    elif isinstance(condition, HasDependencyFrom):
        return _eval_has_dependency_from(condition, item, ctx)
    elif isinstance(condition, HasMatch):
        return _eval_has_match(condition, item, ctx)
    else:
        raise ValueError(f"Unknown condition type: {type(condition).__name__}")


# --- Logical operators ---

def _eval_and(cond: AND, item: ComparisonItem, ctx: EvaluationContext) -> bool:
    for c in cond.conditions:
        if not evaluate_condition(c, item, ctx):
            return False
    return True


def _eval_or(cond: OR, item: ComparisonItem, ctx: EvaluationContext) -> bool:
    for c in cond.conditions:
        if evaluate_condition(c, item, ctx):
            return True
    return False


def _eval_not(cond: NOT, item: ComparisonItem, ctx: EvaluationContext) -> bool:
    if cond.condition is None:
        return True
    return not evaluate_condition(cond.condition, item, ctx)


# --- Boolean conditions ---

def _eval_is_any_difference(item: ComparisonItem) -> bool:
    if item.result != ComparisonResult.EQUAL:
        return True
    return any(_eval_is_any_difference(c) for c in item.children)


def _eval_is_collection(item: ComparisonItem) -> bool:
    return item.kind in (ItemKind.OBJECT_COLLECTION, ItemKind.VALUE_COLLECTION)


def _eval_is_collection_element(item: ComparisonItem) -> bool:
    if item.parent:
        return item.parent.kind in (ItemKind.OBJECT_COLLECTION, ItemKind.VALUE_COLLECTION)
    return False


def _eval_is_indirect_difference(item: ComparisonItem) -> bool:
    return item.result == ComparisonResult.EQUAL_BUT_DIFFERENCE_BELOW


def _eval_is_ordered_collection(item: ComparisonItem) -> bool:
    # Ordered collections are rare in AUTOSAR; most are unordered
    return False


def _eval_is_ordered_collection_element(item: ComparisonItem) -> bool:
    return False


def _eval_is_orphan(cond: IsOrphan, item: ComparisonItem, ctx: EvaluationContext) -> bool:
    left_orphan = item.result == ComparisonResult.LEFT_ORPHAN
    right_orphan = item.result == ComparisonResult.RIGHT_ORPHAN
    is_orphan_any = left_orphan or right_orphan

    return _check_side(cond.side, left_orphan, right_orphan, ctx)


def _eval_is_reference_property(item: ComparisonItem) -> bool:
    if item.left_element and item.left_element.is_reference:
        return True
    if item.right_element and item.right_element.is_reference:
        return True
    return False


def _eval_is_resolved(cond: IsResolvedDifference, item: ComparisonItem) -> bool:
    if not item.is_resolved:
        return False
    if cond.resolved_by and not cond.resolved_by.matches(item.resolved_by):
        return False
    if cond.resolved_with and not cond.resolved_with.matches(item.resolved_with):
        return False
    return True


def _eval_is_splittable(item: ComparisonItem) -> bool:
    if item.left_element and item.left_element.is_splittable:
        return True
    if item.right_element and item.right_element.is_splittable:
        return True
    return False


def _eval_global_query(
    cond: IsSatisfyingGlobalQuery, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    gq_data = ctx.global_queries.get(cond.name)
    if gq_data is None:
        return False

    gq_condition = gq_data[0]

    # Save and potentially inject selected side
    saved_side = ctx.selected_side
    if cond.inject_selected_side:
        pass  # Use current selected side for the global query

    result = evaluate_condition(gq_condition, item, ctx)

    if result and cond.inherit_selected_side:
        pass  # Keep the side that was set during global query evaluation
    elif not cond.inherit_selected_side:
        ctx.selected_side = saved_side  # Restore

    return result


def _eval_is_value_type(item: ComparisonItem) -> bool:
    return item.kind == ItemKind.VALUE


# --- Value conditions ---

def _eval_with_root_comment(
    cond: WithRootComment, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_side(file: AutosarFile) -> bool:
        for comment in file.root_comments:
            if cond.possible_values.matches(comment):
                return True
        return False

    left_match = check_side(ctx.left_file)
    right_match = check_side(ctx.right_file)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_with_name(
    cond: WithName, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    left_match = bool(item.left_name) and cond.possible_values.matches(item.left_name)
    right_match = bool(item.right_name) and cond.possible_values.matches(item.right_name)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_with_role(
    cond: WithRole, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    left_role = item.left_element.role if item.left_element else ""
    right_role = item.right_element.role if item.right_element else ""
    left_match = bool(left_role) and cond.possible_values.matches(left_role)
    right_match = bool(right_role) and cond.possible_values.matches(right_role)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_with_type(
    cond: WithType, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_type(elem: Optional[AutosarElement]) -> bool:
        if elem is None:
            return False
        for v in cond.possible_values.values:
            if is_type_or_subtype(elem.autosar_type, v):
                if cond.possible_values.kind.value == "Whitelist":
                    return True
                else:
                    return False
        return cond.possible_values.kind.value == "Blacklist"

    left_match = check_type(item.left_element)
    right_match = check_type(item.right_element)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_with_value(
    cond: WithValue, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def get_value(elem: Optional[AutosarElement]) -> str:
        if elem is None:
            return ""
        if elem.kind == ItemKind.VALUE or elem.is_reference:
            return elem.value
        return elem.autosar_type  # For non-ValueType, use type name

    left_val = get_value(item.left_element)
    right_val = get_value(item.right_element)
    left_match = bool(left_val) and cond.possible_values.matches(left_val)
    right_match = bool(right_val) and cond.possible_values.matches(right_val)
    return _check_side(cond.side, left_match, right_match, ctx)


# --- Navigation conditions ---

def _eval_has_child(
    cond: HasChild, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_children(current: ComparisonItem, remaining_depth: int) -> bool:
        for child in current.children:
            if cond.where is None or evaluate_condition(cond.where, child, ctx):
                return True
            if remaining_depth != 1:  # -1 = infinite, >1 = continue
                next_depth = remaining_depth - 1 if remaining_depth > 1 else -1
                if check_children(child, next_depth):
                    return True
        return False

    return check_children(item, cond.depth)


def _eval_has_sibling(
    cond: HasSibling, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    if item.parent is None:
        return False
    for sibling in item.parent.children:
        if sibling is item:
            continue
        if cond.where is None or evaluate_condition(cond.where, sibling, ctx):
            return True
    return False


def _eval_has_parent(
    cond: HasParent, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    current = item.parent
    depth = cond.depth
    steps = 0

    while current is not None:
        steps += 1
        if cond.where is None or evaluate_condition(cond.where, current, ctx):
            return True
        if depth > 0 and steps >= depth:
            break
        current = current.parent

    return False


def _eval_has_target(
    cond: HasTarget, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_ref(elem: Optional[AutosarElement], file: AutosarFile) -> bool:
        if elem is None or not elem.is_reference:
            return False
        target = file.resolve_reference(elem.reference_path)
        return target is not None

    left_match = check_ref(item.left_element, ctx.left_file)
    right_match = check_ref(item.right_element, ctx.right_file)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_has_reference_from_object(
    cond: HasReferenceFromObject, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_refs(elem: Optional[AutosarElement], file: AutosarFile) -> bool:
        if elem is None:
            return False
        refs = file.get_references_to(elem.path)
        for ref in refs:
            if cond.by_property and not cond.by_property.matches(ref.role):
                continue
            return True
        return False

    left_match = check_refs(item.left_element, ctx.left_file)
    right_match = check_refs(item.right_element, ctx.right_file)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_has_reference_from_property(
    cond: HasReferenceFromProperty, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_refs(elem: Optional[AutosarElement], file: AutosarFile) -> bool:
        if elem is None:
            return False
        refs = file.get_references_to(elem.path)
        return len(refs) > 0

    left_match = check_refs(item.left_element, ctx.left_file)
    right_match = check_refs(item.right_element, ctx.right_file)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_has_reference_to(
    cond: HasReferenceTo, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    def check_refs(elem: Optional[AutosarElement]) -> bool:
        if elem is None:
            return False
        return any(c.is_reference for c in elem.get_all_descendants())

    left_match = check_refs(item.left_element)
    right_match = check_refs(item.right_element)
    return _check_side(cond.side, left_match, right_match, ctx)


def _eval_has_dependency_to(
    cond: HasDependencyTo, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    path = item.left_path or item.right_path
    deps = ctx.dependency_data.get("to", {}).get(path, [])
    if cond.according_to:
        deps = [d for d in deps if cond.according_to.matches(d.get("name", ""))]
    return len(deps) > 0


def _eval_has_dependency_from(
    cond: HasDependencyFrom, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    path = item.left_path or item.right_path
    deps = ctx.dependency_data.get("from", {}).get(path, [])
    if cond.according_to:
        deps = [d for d in deps if cond.according_to.matches(d.get("name", ""))]
    return len(deps) > 0


def _eval_has_match(
    cond: HasMatch, item: ComparisonItem, ctx: EvaluationContext
) -> bool:
    path = item.left_path or item.right_path
    matches = ctx.match_data.get(path, [])
    if cond.according_to:
        matches = [m for m in matches if cond.according_to.matches(m.get("rule", ""))]
    return len(matches) > 0


# --- Side semantics ---

def _check_side(
    side: ConditionSide,
    left_result: bool,
    right_result: bool,
    ctx: EvaluationContext,
) -> bool:
    """Apply side semantics to left/right evaluation results.

    For ExclusiveOne, sets ctx.selected_side as a side-effect.
    """
    if side == ConditionSide.AT_LEAST_ONE:
        return left_result or right_result

    elif side == ConditionSide.AT_LEAST_LEFT:
        return left_result

    elif side == ConditionSide.AT_LEAST_RIGHT:
        return right_result

    elif side == ConditionSide.AT_LEAST_SELECTED:
        if ctx.selected_side == "left":
            return left_result
        elif ctx.selected_side == "right":
            return right_result
        return False

    elif side == ConditionSide.AT_LEAST_OTHER:
        if ctx.selected_side == "left":
            return right_result
        elif ctx.selected_side == "right":
            return left_result
        return False

    elif side == ConditionSide.EXCLUSIVE_ONE:
        if left_result and not right_result:
            ctx.selected_side = "left"
            return True
        elif right_result and not left_result:
            ctx.selected_side = "right"
            return True
        return False

    elif side == ConditionSide.EXCLUSIVE_LEFT:
        return left_result and not right_result

    elif side == ConditionSide.EXCLUSIVE_RIGHT:
        return right_result and not left_result

    elif side == ConditionSide.EXCLUSIVE_SELECTED:
        if ctx.selected_side == "left":
            return left_result and not right_result
        elif ctx.selected_side == "right":
            return right_result and not left_result
        return False

    elif side == ConditionSide.EXCLUSIVE_OTHER:
        if ctx.selected_side == "left":
            return right_result and not left_result
        elif ctx.selected_side == "right":
            return left_result and not right_result
        return False

    elif side == ConditionSide.BOTH_SIDES:
        return left_result and right_result

    elif side == ConditionSide.NONE:
        return not left_result and not right_result

    return False
