"""
Rule-Based Merge Engine

Executes rule sets against comparison results to perform automatic merges.
Implements the full dSPACE workflow:
1. Apply MatchRules to create custom alignments
2. Build dependency graph from DependencyDefinitions
3. Execute WorkItems sequentially, with RepeatWhileChanged support
4. Generate RuleBasedMergeReport
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional, Union

from .autosar_model import AutosarFile, is_type_or_subtype
from .comparator import ComparisonItem, ComparisonResult, CustomAlignment
from .conditions import EvaluationContext, evaluate_condition
from .merge_engine import MergeAction, MergeEngine
from .rule_parser import (
    CopyFromSelected, CopyKind, CopyLeft, CopyOrphan, CopyRight,
    CopyToSelected, DeleteOrphan, DependencyDefinition, DirectMatchRule,
    GlobalQuery, Ignore, IndirectMatchRule, MoveFromSelected, MoveToLeft,
    MoveToRight, MoveToSelected, RepeatPreviousAction, ReportCritical,
    ReportUnsolved, RuleSet, WorkItem,
)

logger = logging.getLogger(__name__)


@dataclass
class AppliedItem:
    """Record of a WorkItem that was applied."""
    name: str
    kind: str
    duration: str
    description: str


@dataclass
class RuleMergeResult:
    """Complete result of a rule-based merge."""
    applied_items: list[AppliedItem] = field(default_factory=list)
    alignments: list[tuple[str, str, str]] = field(default_factory=list)
    matches: list[tuple[str, str, str]] = field(default_factory=list)
    dependencies: list[tuple[str, str, str, str]] = field(default_factory=list)
    actions: list[MergeAction] = field(default_factory=list)
    condition_traces: dict[str, int] = field(default_factory=dict)
    critical_message: Optional[str] = None
    critical_return_value: Optional[int] = None
    unsolved_messages: list[str] = field(default_factory=list)


class RuleBasedMergeEngine:
    """Executes a RuleSet against a comparison result."""

    def __init__(
        self,
        left_file: AutosarFile,
        right_file: AutosarFile,
        rule_set: RuleSet,
    ):
        self.left_file = left_file
        self.right_file = right_file
        self.rule_set = rule_set
        self.merge_engine = MergeEngine(left_file, right_file)
        self.custom_alignment = CustomAlignment()
        self.result = RuleMergeResult()

        # Build context
        gq_dict: dict[str, tuple] = {}
        for gq in rule_set.global_queries:
            gq_dict[gq.name] = (gq.query, None)

        self.context = EvaluationContext(
            left_file=left_file,
            right_file=right_file,
            global_queries=gq_dict,
            match_data={},
            dependency_data={"to": {}, "from": {}},
        )

    def execute(self, comparison_root: ComparisonItem) -> RuleMergeResult:
        """Execute the full rule-based merge pipeline.

        Args:
            comparison_root: Root of the comparison tree from Comparator.

        Returns:
            RuleMergeResult with all applied items, actions, and reports.
        """
        logger.info("Starting rule-based merge with %d work items",
                     len(self.rule_set.work_items))

        # Phase 1: Apply MatchRules
        self._apply_match_rules(comparison_root)

        # Phase 2: Build dependency graph
        self._build_dependencies(comparison_root)

        # Phase 3: Execute WorkItems
        for work_item in self.rule_set.work_items:
            if self.merge_engine.critical_message:
                break
            self._execute_work_item(work_item, comparison_root)

        # Collect results
        self.result.actions = self.merge_engine.actions
        self.result.condition_traces = self.context.trace_hits
        self.result.unsolved_messages = self.merge_engine.unsolved_messages
        self.result.critical_message = self.merge_engine.critical_message
        self.result.critical_return_value = self.merge_engine.critical_return_value
        self.result.alignments = self.custom_alignment.alignments
        self.result.matches = self.custom_alignment.matches

        return self.result

    def _apply_match_rules(self, root: ComparisonItem) -> None:
        """Apply MatchRules to create custom alignments."""
        for rule in self.rule_set.match_rules:
            if isinstance(rule, DirectMatchRule):
                self._apply_direct_match_rule(rule, root)
            elif isinstance(rule, IndirectMatchRule):
                self._apply_indirect_match_rule(rule, root)

    def _apply_direct_match_rule(self, rule: DirectMatchRule,
                                 root: ComparisonItem) -> None:
        """Apply a DirectMatchRule to align objects by type and property.

        DirectMatchRule matches objects of the same type based on shared
        property values, even if they have different parents.
        """
        all_items = root.get_all_descendants()

        # Find orphan pairs that could be matched
        left_orphans = [
            i for i in all_items
            if i.result == ComparisonResult.LEFT_ORPHAN
            and i.left_element
            and is_type_or_subtype(i.left_element.autosar_type, rule.type_name)
        ]
        right_orphans = [
            i for i in all_items
            if i.result == ComparisonResult.RIGHT_ORPHAN
            and i.right_element
            and is_type_or_subtype(i.right_element.autosar_type, rule.type_name)
        ]

        for left_item in left_orphans:
            for right_item in right_orphans:
                if self._properties_match(
                    left_item.left_element, right_item.right_element, rule.properties
                ):
                    # Record alignment
                    self.custom_alignment.add_alignment(
                        rule.name,
                        left_item.left_path,
                        right_item.right_path,
                    )
                    # Store match data for HasMatch condition
                    self.context.match_data.setdefault(
                        left_item.left_path, []
                    ).append({"rule": rule.name, "other_path": right_item.right_path})
                    self.context.match_data.setdefault(
                        right_item.right_path, []
                    ).append({"rule": rule.name, "other_path": left_item.left_path})
                    break

    def _properties_match(
        self,
        left: Optional[AutosarFile],
        right: Optional[AutosarFile],
        properties: list[str],
    ) -> bool:
        """Check if two elements match on the specified properties."""
        if left is None or right is None:
            return False
        for prop_path in properties:
            left_val = self._get_property_value(left, prop_path)
            right_val = self._get_property_value(right, prop_path)
            if left_val != right_val or not left_val:
                return False
        return True

    def _get_property_value(self, elem, prop_path: str) -> str:
        """Get a property value by navigating a slash-separated path."""
        target = elem.find_descendant_by_path(prop_path) if elem else None
        if target:
            return target.value or target.short_name
        return ""

    def _apply_indirect_match_rule(self, rule: IndirectMatchRule,
                                   root: ComparisonItem) -> None:
        """Apply an IndirectMatchRule using query-based matching."""
        all_items = root.get_all_descendants()
        for item in all_items:
            if evaluate_condition(rule.query, item, self.context):
                # The query identifies reference properties whose targets should be matched
                if item.left_element and item.right_element:
                    if item.left_element.is_reference and item.right_element.is_reference:
                        left_target = item.left_element.reference_path
                        right_target = item.right_element.reference_path
                        if left_target and right_target and left_target != right_target:
                            self.custom_alignment.add_match(
                                rule.name, left_target, right_target,
                            )
                            self.context.match_data.setdefault(
                                left_target, []
                            ).append({"rule": rule.name, "other_path": right_target})
                            self.context.match_data.setdefault(
                                right_target, []
                            ).append({"rule": rule.name, "other_path": left_target})

    def _build_dependencies(self, root: ComparisonItem) -> None:
        """Build dependency graph from DependencyDefinitions."""
        all_items = root.get_all_descendants()
        for dep_def in self.rule_set.dependency_definitions:
            for item in all_items:
                if not item.is_orphan:
                    continue
                if evaluate_condition(dep_def.query, item, self.context):
                    elem = item.left_element or item.right_element
                    if elem and elem.is_reference:
                        source_path = elem.path
                        target_path = elem.reference_path
                        side = "left" if item.result == ComparisonResult.LEFT_ORPHAN else "right"

                        dep_record = {
                            "name": dep_def.name,
                            "side": side,
                            "source": source_path,
                            "target": target_path,
                        }

                        if dep_def.direction.value == "SourceToDest":
                            self.context.dependency_data["to"].setdefault(
                                source_path, []
                            ).append(dep_record)
                            self.context.dependency_data["from"].setdefault(
                                target_path, []
                            ).append(dep_record)
                        else:
                            self.context.dependency_data["to"].setdefault(
                                target_path, []
                            ).append(dep_record)
                            self.context.dependency_data["from"].setdefault(
                                source_path, []
                            ).append(dep_record)

                        self.result.dependencies.append(
                            (dep_def.name, side, source_path, target_path)
                        )

    def _execute_work_item(self, work_item: WorkItem,
                           root: ComparisonItem) -> None:
        """Execute a single WorkItem against all comparison items."""
        start_time = time.time()
        changed = True
        iteration = 0

        while changed:
            changed = False
            iteration += 1
            all_items = root.get_all_descendants()

            for item in all_items:
                if self.merge_engine.critical_message:
                    return

                # Skip already resolved items
                if item.is_resolved:
                    continue
                # Skip equal items
                if item.result == ComparisonResult.EQUAL:
                    continue

                # Evaluate query
                self.context.selected_side = None
                if evaluate_condition(work_item.query, item, self.context):
                    self._apply_action(work_item, item)
                    changed = True

            if not work_item.repeat_while_changed:
                break

            if iteration > 100:
                logger.warning("WorkItem %s exceeded 100 iterations, stopping",
                             work_item.name)
                break

        duration = time.time() - start_time
        action_name = type(work_item.action).__name__
        self.result.applied_items.append(AppliedItem(
            name=work_item.name,
            kind=action_name,
            duration=f"{duration:.3f}s",
            description=work_item.description,
        ))

    def _apply_action(self, work_item: WorkItem, item: ComparisonItem) -> None:
        """Apply a WorkItem's action to a matching comparison item."""
        action = work_item.action
        selected = self.context.selected_side
        name = work_item.name

        if isinstance(action, CopyLeft):
            self.merge_engine.copy_left(item, action.copy_kind, name)
        elif isinstance(action, CopyRight):
            self.merge_engine.copy_right(item, action.copy_kind, name)
        elif isinstance(action, CopyOrphan):
            self.merge_engine.copy_orphan(item, action.copy_kind, name)
        elif isinstance(action, DeleteOrphan):
            self.merge_engine.delete_orphan(item, name)
        elif isinstance(action, CopyToSelected):
            if selected:
                self.merge_engine.copy_to_selected(item, selected, action.copy_kind, name)
        elif isinstance(action, CopyFromSelected):
            if selected:
                self.merge_engine.copy_from_selected(item, selected, action.copy_kind, name)
        elif isinstance(action, Ignore):
            self.merge_engine.ignore(item, name)
        elif isinstance(action, RepeatPreviousAction):
            # Re-apply the action that was previously used
            if item.resolved_with:
                logger.debug("RepeatPreviousAction: %s", item.resolved_with)
        elif isinstance(action, ReportUnsolved):
            self.merge_engine.report_unsolved(item, name)
        elif isinstance(action, ReportCritical):
            self.merge_engine.report_critical(
                action.message, action.return_value, name
            )
        elif isinstance(action, MoveToLeft):
            self.merge_engine.move_to_left(item, name)
        elif isinstance(action, MoveToRight):
            self.merge_engine.move_to_right(item, name)
        elif isinstance(action, MoveToSelected):
            if selected:
                self.merge_engine.move_to_selected(item, selected, name)
        elif isinstance(action, MoveFromSelected):
            if selected:
                self.merge_engine.move_from_selected(item, selected, name)
