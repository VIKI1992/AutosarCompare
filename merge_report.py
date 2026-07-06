"""
RuleBasedMergeReport XML Generator

Generates merge reports following the RuleBasedMergeReport_1-0-0.xsd schema.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.dom import minidom

from .rule_engine import RuleMergeResult


def generate_merge_report(
    result: RuleMergeResult,
    left_path: str,
    right_path: str,
    rule_set_path: str,
    program_version: str = "1.0.0",
) -> str:
    """Generate a RuleBasedMergeReport XML string.

    Args:
        result: The merge execution result.
        left_path: Path of the left-hand side file.
        right_path: Path of the right-hand side file.
        rule_set_path: Path of the rule set file used.
        program_version: Version string.

    Returns:
        XML string following RuleBasedMergeReport_1-0-0.xsd.
    """
    report = ET.Element("RuleBasedMergeReport")

    # Environment
    env = ET.SubElement(report, "Environment")
    env.set("Left", left_path)
    env.set("Right", right_path)
    env.set("RuleSet", rule_set_path)
    env.set("ProgramVersion", program_version)

    # AppliedItems
    applied = ET.SubElement(report, "AppliedItems")
    for item in result.applied_items:
        ai = ET.SubElement(applied, "AppliedItem")
        ai.set("Name", item.name)
        ai.set("Kind", item.kind)
        ai.set("Duration", item.duration)
        ai.set("Description", item.description)

    # Alignments
    alignments = ET.SubElement(report, "Alignments")
    for source, left, right in result.alignments:
        a = ET.SubElement(alignments, "Alignment")
        a.set("Source", source)
        a.set("LeftPath", left)
        a.set("RightPath", right)

    # Matches
    matches = ET.SubElement(report, "Matches")
    for source, left, right in result.matches:
        m = ET.SubElement(matches, "Match")
        m.set("Source", source)
        m.set("LeftPath", left)
        m.set("RightPath", right)

    # Dependencies
    deps = ET.SubElement(report, "Dependencies")
    for source, side, src_obj, tgt_obj in result.dependencies:
        d = ET.SubElement(deps, "Dependency")
        d.set("Source", source)
        d.set("Side", side)
        d.set("SourceObject", src_obj)
        d.set("TargetObject", tgt_obj)

    # Actions
    actions = ET.SubElement(report, "Actions")
    for action in result.actions:
        a = ET.SubElement(actions, "Action")
        a.set("Source", action.source)
        a.set("Kind", action.kind)
        a.set("LeftPath", action.left_path)
        a.set("RightPath", action.right_path)
        if action.comparison_id:
            a.set("ComparisonId", str(action.comparison_id))

    # ConditionTraces
    traces = ET.SubElement(report, "ConditionTraces")
    for cond_name, hits in sorted(result.condition_traces.items()):
        t = ET.SubElement(traces, "Trace")
        t.set("Condition", cond_name)
        t.set("Hits", str(hits))

    # Pretty print
    rough = ET.tostring(report, encoding="unicode", xml_declaration=False)
    dom = minidom.parseString(rough)
    return dom.toprettyxml(indent="  ", encoding=None)


def save_merge_report(
    result: RuleMergeResult,
    left_path: str,
    right_path: str,
    rule_set_path: str,
    output_path: str,
    program_version: str = "1.0.0",
) -> None:
    """Generate and save a RuleBasedMergeReport XML file."""
    xml_str = generate_merge_report(
        result, left_path, right_path, rule_set_path, program_version
    )
    with open(output_path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        lines = xml_str.split("\n")
        start = 1 if lines[0].startswith("<?xml") else 0
        f.write("\n".join(lines[start:]))
