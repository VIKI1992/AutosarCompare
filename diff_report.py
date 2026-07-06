"""
DiffReport XML Generator

Generates comparison reports following the DiffReport_1-0-0.xsd schema.
Output format matches dSPACE AUTOSAR Compare.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.dom import minidom
from typing import Optional

from .comparator import ComparisonItem, ComparisonResult, MinorDifferencesSet


def generate_diff_report(
    root_item: ComparisonItem,
    left_path: str,
    right_path: str,
    program_version: str = "1.0.0",
    minor_diffs: Optional[MinorDifferencesSet] = None,
) -> str:
    """Generate a DiffReport XML string from comparison results.

    Args:
        root_item: Root of the comparison tree.
        left_path: Path of the left-hand side file.
        right_path: Path of the right-hand side file.
        program_version: Version string for the report.
        minor_diffs: Minor differences set configuration (if any).

    Returns:
        XML string following DiffReport_1-0-0.xsd.
    """
    report = ET.Element("DiffReport")

    # Environment
    env = ET.SubElement(report, "Environment")
    env.set("Left", left_path)
    env.set("Right", right_path)
    env.set("ProgramVersion", program_version)

    if minor_diffs:
        minor_elem = ET.SubElement(env, "MinorDifferencesSet")
        minor_elem.set("Name", minor_diffs.name)
        if minor_diffs.source_file:
            minor_elem.set("SourceFile", minor_diffs.source_file)

    # Root item
    _write_item(report, root_item)

    # Pretty print
    rough = ET.tostring(report, encoding="unicode", xml_declaration=False)
    dom = minidom.parseString(rough)
    return dom.toprettyxml(indent="  ", encoding=None)


def _write_item(parent_xml: ET.Element, item: ComparisonItem) -> None:
    """Write a ComparisonItem to XML recursively."""
    elem = ET.SubElement(parent_xml, "RootItem" if parent_xml.tag == "DiffReport" else "Item")

    elem.set("Kind", item.kind.value)
    elem.set("Result", item.result.value)

    if item.is_minor_difference:
        elem.set("IsMinorDifference", "true")

    if item.left_property:
        elem.set("LeftProperty", item.left_property)
    if item.right_property:
        elem.set("RightProperty", item.right_property)
    if item.left_index is not None:
        elem.set("LeftIndex", str(item.left_index))
    if item.right_index is not None:
        elem.set("RightIndex", str(item.right_index))

    if item.left_name:
        ln = ET.SubElement(elem, "LeftName")
        ln.text = item.left_name
    if item.left_value:
        lv = ET.SubElement(elem, "LeftValue")
        lv.text = item.left_value
    if item.right_name:
        rn = ET.SubElement(elem, "RightName")
        rn.text = item.right_name
    if item.right_value:
        rv = ET.SubElement(elem, "RightValue")
        rv.text = item.right_value

    for child in item.children:
        _write_item(elem, child)


def save_diff_report(
    root_item: ComparisonItem,
    left_path: str,
    right_path: str,
    output_path: str,
    program_version: str = "1.0.0",
    minor_diffs: Optional[MinorDifferencesSet] = None,
) -> None:
    """Generate and save a DiffReport XML file."""
    xml_str = generate_diff_report(
        root_item, left_path, right_path, program_version, minor_diffs
    )
    with open(output_path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        # Skip the xml declaration from minidom (first line)
        lines = xml_str.split("\n")
        start = 1 if lines[0].startswith("<?xml") else 0
        f.write("\n".join(lines[start:]))
