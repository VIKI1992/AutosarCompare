"""
RuleSet Parser

Parses .xrs rule set files following RuleSet_1-0-0.xsd schema.
Produces structured rule objects used by the rule-based merge engine.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

XRS_NS = "http://www.dspace.com/XMLSchema/AutosarCompare/V1"
XRS_PREFIX = f"{{{XRS_NS}}}"


class ConditionSide(Enum):
    """Side semantics for conditions (ConditionSideEnum from schema)."""
    AT_LEAST_ONE = "AtLeastOne"
    AT_LEAST_LEFT = "AtLeastLeft"
    AT_LEAST_RIGHT = "AtLeastRight"
    AT_LEAST_SELECTED = "AtLeastSelected"
    AT_LEAST_OTHER = "AtLeastOther"
    EXCLUSIVE_ONE = "ExclusiveOne"
    EXCLUSIVE_LEFT = "ExclusiveLeft"
    EXCLUSIVE_RIGHT = "ExclusiveRight"
    EXCLUSIVE_SELECTED = "ExclusiveSelected"
    EXCLUSIVE_OTHER = "ExclusiveOther"
    BOTH_SIDES = "BothSides"
    NONE = "None"


class CopyKind(Enum):
    """How to apply copy operations (CopyKindEnum from schema)."""
    MINIMAL = "Minimal"
    DEEP = "Deep"
    DEEP_ONLY_ORPHANS = "DeepOnlyOrphans"
    DEEP_OVERWRITE = "DeepOverwrite"
    SINGLE_OBJECT = "SingleObject"
    SINGLE_OBJECT_ONLY_ORPHANS = "SingleObjectOnlyOrphans"
    SINGLE_OBJECT_OVERWRITE = "SingleObjectOverwrite"


class DependencyDirection(Enum):
    """Direction of dependency (DependencyDirectionEnum from schema)."""
    SOURCE_TO_DEST = "SourceToDest"
    DEST_TO_SOURCE = "DestToSource"


class ValueListKind(Enum):
    """Whether values are a whitelist or blacklist."""
    WHITELIST = "Whitelist"
    BLACKLIST = "Blacklist"


# --- Data classes for parsed rules ---

@dataclass
class PossibleValues:
    """List of valid or invalid values for conditions."""
    values: list[str] = field(default_factory=list)
    kind: ValueListKind = ValueListKind.WHITELIST
    is_regex: bool = False
    is_case_sensitive: bool = True

    def matches(self, test_value: str) -> bool:
        """Check if a value matches this specification."""
        matched = False
        for v in self.values:
            if self.is_regex:
                flags = 0 if self.is_case_sensitive else re.IGNORECASE
                if re.search(v, test_value, flags):
                    matched = True
                    break
            else:
                if self.is_case_sensitive:
                    if test_value == v:
                        matched = True
                        break
                else:
                    if test_value.lower() == v.lower():
                        matched = True
                        break

        if self.kind == ValueListKind.BLACKLIST:
            return not matched
        return matched


# --- Condition types ---

@dataclass
class Condition:
    """Base class for all conditions."""
    pass


@dataclass
class IsAnyDifference(Condition):
    pass


@dataclass
class IsCollection(Condition):
    pass


@dataclass
class IsCollectionElement(Condition):
    pass


@dataclass
class IsIndirectDifference(Condition):
    pass


@dataclass
class IsMinorDifference(Condition):
    pass


@dataclass
class IsOrderedCollection(Condition):
    pass


@dataclass
class IsOrderedCollectionElement(Condition):
    pass


@dataclass
class IsOrphan(Condition):
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class IsReferenceProperty(Condition):
    pass


@dataclass
class IsResolvedDifference(Condition):
    resolved_by: Optional[PossibleValues] = None
    resolved_with: Optional[PossibleValues] = None


@dataclass
class IsSplittable(Condition):
    pass


@dataclass
class IsSatisfyingGlobalQuery(Condition):
    name: str = ""
    inject_selected_side: bool = False
    inherit_selected_side: bool = False


@dataclass
class IsValueType(Condition):
    pass


@dataclass
class WithRootComment(Condition):
    possible_values: PossibleValues = field(default_factory=PossibleValues)
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class WithName(Condition):
    possible_values: PossibleValues = field(default_factory=PossibleValues)
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class WithRole(Condition):
    possible_values: PossibleValues = field(default_factory=PossibleValues)
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class WithType(Condition):
    possible_values: PossibleValues = field(default_factory=PossibleValues)
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class WithValue(Condition):
    possible_values: PossibleValues = field(default_factory=PossibleValues)
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasChild(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasSibling(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasParent(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasTarget(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasReferenceFromObject(Condition):
    where: Optional[Condition] = None
    by_property: Optional[PossibleValues] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasReferenceFromProperty(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasReferenceTo(Condition):
    where: Optional[Condition] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasDependencyTo(Condition):
    where: Optional[Condition] = None
    according_to: Optional[PossibleValues] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasDependencyFrom(Condition):
    where: Optional[Condition] = None
    according_to: Optional[PossibleValues] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class HasMatch(Condition):
    where: Optional[Condition] = None
    according_to: Optional[PossibleValues] = None
    depth: int = 1
    side: ConditionSide = ConditionSide.AT_LEAST_ONE


@dataclass
class AND(Condition):
    conditions: list[Condition] = field(default_factory=list)


@dataclass
class OR(Condition):
    conditions: list[Condition] = field(default_factory=list)


@dataclass
class NOT(Condition):
    condition: Optional[Condition] = None


# --- Action types ---

@dataclass
class Action:
    """Base class for all actions."""
    pass


@dataclass
class CopyLeft(Action):
    copy_kind: CopyKind = CopyKind.MINIMAL


@dataclass
class CopyRight(Action):
    copy_kind: CopyKind = CopyKind.MINIMAL


@dataclass
class CopyOrphan(Action):
    copy_kind: CopyKind = CopyKind.MINIMAL


@dataclass
class DeleteOrphan(Action):
    pass


@dataclass
class CopyToSelected(Action):
    copy_kind: CopyKind = CopyKind.MINIMAL


@dataclass
class CopyFromSelected(Action):
    copy_kind: CopyKind = CopyKind.MINIMAL


@dataclass
class Ignore(Action):
    pass


@dataclass
class RepeatPreviousAction(Action):
    pass


@dataclass
class ReportUnsolved(Action):
    pass


@dataclass
class ReportCritical(Action):
    return_value: Optional[int] = None
    message: str = ""


@dataclass
class MoveToLeft(Action):
    pass


@dataclass
class MoveToRight(Action):
    pass


@dataclass
class MoveToSelected(Action):
    pass


@dataclass
class MoveFromSelected(Action):
    pass


# --- Rule structures ---

@dataclass
class GlobalQuery:
    name: str
    description: str
    query: Condition


@dataclass
class DirectMatchRule:
    name: str
    description: str
    type_name: str
    properties: list[str]


@dataclass
class IndirectMatchRule:
    name: str
    description: str
    query: Condition


@dataclass
class DependencyDefinition:
    name: str
    description: str
    query: Condition
    direction: DependencyDirection = DependencyDirection.SOURCE_TO_DEST


@dataclass
class WorkItem:
    name: str
    description: str
    query: Condition
    action: Action
    repeat_while_changed: bool = False


@dataclass
class RuleSet:
    version: str
    global_queries: list[GlobalQuery]
    match_rules: list[Union[DirectMatchRule, IndirectMatchRule]]
    dependency_definitions: list[DependencyDefinition]
    work_items: list[WorkItem]


# --- Parser ---

def _strip_ns(tag: str) -> str:
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


def _find(elem: ET.Element, local_name: str) -> Optional[ET.Element]:
    """Find a child element by local name, ignoring namespace."""
    for child in elem:
        if _strip_ns(child.tag) == local_name:
            return child
    return None


def _findall(elem: ET.Element, local_name: str) -> list[ET.Element]:
    """Find all children by local name, ignoring namespace."""
    return [child for child in elem if _strip_ns(child.tag) == local_name]


def _parse_possible_values(elem: ET.Element) -> PossibleValues:
    pv = PossibleValues()
    pv.kind = ValueListKind(elem.get("Kind", "Whitelist"))
    pv.is_regex = elem.get("IsRegEx", "false").lower() == "true"
    pv.is_case_sensitive = elem.get("IsCaseSensitive", "true").lower() == "true"
    for val_elem in _findall(elem, "Value"):
        if val_elem.text:
            pv.values.append(val_elem.text.strip())
    return pv


def _parse_condition_side(elem: ET.Element) -> ConditionSide:
    side_str = elem.get("Side", "AtLeastOne")
    return ConditionSide(side_str)


def _parse_depth(elem: ET.Element) -> int:
    return int(elem.get("Depth", "1"))


def _parse_where(elem: ET.Element) -> Optional[Condition]:
    where_elem = _find(elem, "Where")
    if where_elem is not None:
        children = list(where_elem)
        if children:
            return _parse_condition(children[0])
    return None


def _parse_condition(elem: ET.Element) -> Condition:
    """Parse a condition element from the rule set XML."""
    tag = _strip_ns(elem.tag)

    if tag == "IsAnyDifference":
        return IsAnyDifference()
    elif tag == "IsCollection":
        return IsCollection()
    elif tag == "IsCollectionElement":
        return IsCollectionElement()
    elif tag == "IsIndirectDifference":
        return IsIndirectDifference()
    elif tag == "IsMinorDifference":
        return IsMinorDifference()
    elif tag == "IsOrderedCollection":
        return IsOrderedCollection()
    elif tag == "IsOrderedCollectionElement":
        return IsOrderedCollectionElement()
    elif tag == "IsOrphan":
        return IsOrphan(side=_parse_condition_side(elem))
    elif tag == "IsReferenceProperty":
        return IsReferenceProperty()
    elif tag == "IsResolvedDifference":
        resolved = IsResolvedDifference()
        rb = _find(elem, "ResolvedBy")
        if rb is not None:
            resolved.resolved_by = _parse_possible_values(rb)
        rw = _find(elem, "ResolvedWith")
        if rw is not None:
            resolved.resolved_with = _parse_possible_values(rw)
        return resolved
    elif tag == "IsSplittable":
        return IsSplittable()
    elif tag == "IsSatisfyingGlobalQuery":
        cond = IsSatisfyingGlobalQuery()
        name_elem = _find(elem, "Name")
        if name_elem is not None and name_elem.text:
            cond.name = name_elem.text.strip()
        cond.inject_selected_side = elem.get("InjectSelectedSide", "false").lower() == "true"
        cond.inherit_selected_side = elem.get("InheritSelectedSide", "false").lower() == "true"
        return cond
    elif tag == "IsValueType":
        return IsValueType()
    elif tag == "WithRootComment":
        pv_elem = _find(elem, "PossibleValues")
        pv = _parse_possible_values(pv_elem) if pv_elem is not None else PossibleValues()
        return WithRootComment(possible_values=pv, side=_parse_condition_side(elem))
    elif tag == "WithName":
        pv_elem = _find(elem, "PossibleValues")
        pv = _parse_possible_values(pv_elem) if pv_elem is not None else PossibleValues()
        return WithName(possible_values=pv, side=_parse_condition_side(elem))
    elif tag == "WithRole":
        pv_elem = _find(elem, "PossibleValues")
        pv = _parse_possible_values(pv_elem) if pv_elem is not None else PossibleValues()
        return WithRole(possible_values=pv, side=_parse_condition_side(elem))
    elif tag == "WithType":
        pv_elem = _find(elem, "PossibleValues")
        pv = _parse_possible_values(pv_elem) if pv_elem is not None else PossibleValues()
        return WithType(possible_values=pv, side=_parse_condition_side(elem))
    elif tag == "WithValue":
        pv_elem = _find(elem, "PossibleValues")
        pv = _parse_possible_values(pv_elem) if pv_elem is not None else PossibleValues()
        return WithValue(possible_values=pv, side=_parse_condition_side(elem))
    elif tag == "HasChild":
        return HasChild(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasSibling":
        return HasSibling(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasParent":
        return HasParent(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasTarget":
        return HasTarget(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasReferenceFromObject":
        bp_elem = _find(elem, "ByProperty")
        bp = _parse_possible_values(bp_elem) if bp_elem is not None else None
        return HasReferenceFromObject(where=_parse_where(elem), by_property=bp, depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasReferenceFromProperty":
        return HasReferenceFromProperty(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasReferenceTo":
        return HasReferenceTo(where=_parse_where(elem), depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasDependencyTo":
        at_elem = _find(elem, "AccordingTo")
        at = _parse_possible_values(at_elem) if at_elem is not None else None
        return HasDependencyTo(where=_parse_where(elem), according_to=at, depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasDependencyFrom":
        at_elem = _find(elem, "AccordingTo")
        at = _parse_possible_values(at_elem) if at_elem is not None else None
        return HasDependencyFrom(where=_parse_where(elem), according_to=at, depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "HasMatch":
        at_elem = _find(elem, "AccordingTo")
        at = _parse_possible_values(at_elem) if at_elem is not None else None
        return HasMatch(where=_parse_where(elem), according_to=at, depth=_parse_depth(elem), side=_parse_condition_side(elem))
    elif tag == "AND":
        return AND(conditions=[_parse_condition(c) for c in elem])
    elif tag == "OR":
        return OR(conditions=[_parse_condition(c) for c in elem])
    elif tag == "NOT":
        children = list(elem)
        return NOT(condition=_parse_condition(children[0]) if children else None)
    else:
        raise ValueError(f"Unknown condition type: {tag}")


def _parse_copy_kind(elem: ET.Element) -> CopyKind:
    return CopyKind(elem.get("CopyKind", "Minimal"))


def _parse_action(elem: ET.Element) -> Action:
    """Parse an action element from the rule set XML."""
    tag = _strip_ns(elem.tag)

    if tag == "CopyLeft":
        return CopyLeft(copy_kind=_parse_copy_kind(elem))
    elif tag == "CopyRight":
        return CopyRight(copy_kind=_parse_copy_kind(elem))
    elif tag == "CopyOrphan":
        return CopyOrphan(copy_kind=_parse_copy_kind(elem))
    elif tag == "DeleteOrphan":
        return DeleteOrphan()
    elif tag == "CopyToSelected":
        return CopyToSelected(copy_kind=_parse_copy_kind(elem))
    elif tag == "CopyFromSelected":
        return CopyFromSelected(copy_kind=_parse_copy_kind(elem))
    elif tag == "Ignore":
        return Ignore()
    elif tag == "RepeatPreviousAction":
        return RepeatPreviousAction()
    elif tag == "ReportUnsolved":
        return ReportUnsolved()
    elif tag == "ReportCritical":
        rc = ReportCritical()
        rv_elem = _find(elem, "ReturnValue")
        if rv_elem is not None and rv_elem.text:
            rc.return_value = int(rv_elem.text.strip())
        msg_elem = _find(elem, "Message")
        if msg_elem is not None and msg_elem.text:
            rc.message = msg_elem.text.strip()
        return rc
    elif tag == "MoveToLeft":
        return MoveToLeft()
    elif tag == "MoveToRight":
        return MoveToRight()
    elif tag == "MoveToSelected":
        return MoveToSelected()
    elif tag == "MoveFromSelected":
        return MoveFromSelected()
    else:
        raise ValueError(f"Unknown action type: {tag}")


def parse_ruleset(file_path: str) -> RuleSet:
    """Parse a .xrs rule set file.

    Args:
        file_path: Path to the .xrs file.

    Returns:
        Parsed RuleSet object.
    """
    tree = ET.parse(file_path)
    root = tree.getroot()

    version = root.get("Version", "1.0.0")

    # Parse GlobalQueries
    global_queries = []
    gq_section = _find(root, "GlobalQueries")
    if gq_section is not None:
        for gq_elem in _findall(gq_section, "GlobalQuery"):
            name = gq_elem.get("Name", "")
            desc_elem = _find(gq_elem, "Description")
            desc = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else ""
            query_elem = _find(gq_elem, "Query")
            if query_elem is not None:
                query_children = list(query_elem)
                if query_children:
                    query = _parse_condition(query_children[0])
                    global_queries.append(GlobalQuery(name=name, description=desc, query=query))

    # Parse MatchRules
    match_rules: list[Union[DirectMatchRule, IndirectMatchRule]] = []
    mr_section = _find(root, "MatchRules")
    if mr_section is not None:
        for mr_elem in mr_section:
            tag = _strip_ns(mr_elem.tag)
            name = mr_elem.get("Name", "")
            desc_elem = _find(mr_elem, "Description")
            desc = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else ""

            if tag == "DirectMatchRule":
                type_elem = _find(mr_elem, "Type")
                type_name = type_elem.text.strip() if type_elem is not None and type_elem.text else ""
                properties = []
                for prop_elem in _findall(mr_elem, "Property"):
                    if prop_elem.text:
                        properties.append(prop_elem.text.strip())
                match_rules.append(DirectMatchRule(
                    name=name, description=desc, type_name=type_name, properties=properties
                ))
            elif tag == "IndirectMatchRule":
                query_elem = _find(mr_elem, "Query")
                if query_elem is not None:
                    query_children = list(query_elem)
                    if query_children:
                        query = _parse_condition(query_children[0])
                        match_rules.append(IndirectMatchRule(
                            name=name, description=desc, query=query
                        ))

    # Parse DependencyDefinitions
    dep_defs = []
    dd_section = _find(root, "DependencyDefinitions")
    if dd_section is not None:
        for dd_elem in _findall(dd_section, "DependencyDefinition"):
            name = dd_elem.get("Name", "")
            desc_elem = _find(dd_elem, "Description")
            desc = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else ""
            direction = DependencyDirection(dd_elem.get("Direction", "SourceToDest"))
            query_elem = _find(dd_elem, "Query")
            if query_elem is not None:
                query_children = list(query_elem)
                if query_children:
                    query = _parse_condition(query_children[0])
                    dep_defs.append(DependencyDefinition(
                        name=name, description=desc, query=query, direction=direction
                    ))

    # Parse WorkItems
    work_items = []
    wi_section = _find(root, "WorkItems")
    if wi_section is not None:
        for wi_elem in _findall(wi_section, "WorkItem"):
            name = wi_elem.get("Name", "")
            desc_elem = _find(wi_elem, "Description")
            desc = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else ""
            repeat = wi_elem.get("RepeatWhileChanged", "false").lower() == "true"

            query_elem = _find(wi_elem, "Query")
            action_elem = _find(wi_elem, "Action")

            if query_elem is not None and action_elem is not None:
                query_children = list(query_elem)
                action_children = list(action_elem)
                if query_children and action_children:
                    query = _parse_condition(query_children[0])
                    action = _parse_action(action_children[0])
                    work_items.append(WorkItem(
                        name=name, description=desc, query=query,
                        action=action, repeat_while_changed=repeat,
                    ))

    return RuleSet(
        version=version,
        global_queries=global_queries,
        match_rules=match_rules,
        dependency_definitions=dep_defs,
        work_items=work_items,
    )
