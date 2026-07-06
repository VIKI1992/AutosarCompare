"""
AUTOSAR XSD Schema Element Ordering

Parses AUTOSAR XSD schemas to extract child element ordering rules per
complex type. Used by arxml_writer.py to ensure merged/written ARXML files
have schema-compliant element ordering.
"""

from __future__ import annotations

import re
from pathlib import Path

from lxml import etree


SCHEMA_DIR = Path(__file__).resolve().parent / "schemas" / "autosar"

XS = "http://www.w3.org/2001/XMLSchema"

_SCHEMA_FILE_RE = re.compile(r"(AUTOSAR[_\-][\w\-.]+\.xsd)")

# Cache: schema_filename -> {parent_tag -> [ordered_child_tags]}
_order_cache: dict[str, dict[str, list[str]]] = {}


def _resolve_group_order(
    group: etree._Element,
    group_map: dict[str, etree._Element],
) -> list[str]:
    """Recursively resolve element names from a group definition."""
    result: list[str] = []
    seq = group.find(f"{{{XS}}}sequence")
    if seq is None:
        return result
    for child in seq:
        if child.tag == f"{{{XS}}}element":
            name = child.get("name")
            if name:
                result.append(name)
        elif child.tag == f"{{{XS}}}group":
            ref = child.get("ref", "").split(":")[-1]
            if ref in group_map:
                result.extend(_resolve_group_order(group_map[ref], group_map))
        elif child.tag == f"{{{XS}}}choice":
            for choice_child in child:
                if choice_child.tag == f"{{{XS}}}element":
                    name = choice_child.get("name")
                    if name:
                        result.append(name)
                elif choice_child.tag == f"{{{XS}}}group":
                    ref = choice_child.get("ref", "").split(":")[-1]
                    if ref in group_map:
                        result.extend(_resolve_group_order(group_map[ref], group_map))
    return result


def build_element_order(schema_filename: str) -> dict[str, list[str]]:
    """Build element ordering map from an AUTOSAR XSD schema.

    Returns a dict mapping parent element tag to an ordered list of
    allowed child element tags (in schema-defined sequence order).
    """
    if schema_filename in _order_cache:
        return _order_cache[schema_filename]

    schema_path = SCHEMA_DIR / schema_filename
    if not schema_path.exists():
        _order_cache[schema_filename] = {}
        return {}

    tree = etree.parse(str(schema_path))
    root = tree.getroot()

    # Index all named groups
    group_map: dict[str, etree._Element] = {}
    for g in root.iter(f"{{{XS}}}group"):
        name = g.get("name")
        if name:
            group_map[name] = g

    # For each named complexType, resolve full child element order
    order_map: dict[str, list[str]] = {}
    for ct in root.iter(f"{{{XS}}}complexType"):
        type_name = ct.get("name")
        if not type_name:
            continue
        seq = ct.find(f"{{{XS}}}sequence")
        if seq is None:
            continue
        children: list[str] = []
        for child in seq:
            if child.tag == f"{{{XS}}}element":
                name = child.get("name")
                if name:
                    children.append(name)
            elif child.tag == f"{{{XS}}}group":
                ref = child.get("ref", "").split(":")[-1]
                if ref in group_map:
                    children.extend(_resolve_group_order(group_map[ref], group_map))
        if children:
            order_map[type_name] = children

    _order_cache[schema_filename] = order_map
    return order_map


def extract_schema_filename(schema_version: str) -> str | None:
    """Extract the XSD filename from a schemaLocation attribute value.

    E.g. 'http://autosar.org/schema/r4.0 AUTOSAR_00049.xsd' -> 'AUTOSAR_00049.xsd'
    """
    match = _SCHEMA_FILE_RE.search(schema_version)
    return match.group(1) if match else None


def get_child_sort_key(
    parent_tag: str,
    child_tag: str,
    order_map: dict[str, list[str]],
) -> int:
    """Return the schema-defined position index for a child element.

    Unknown tags get a high index to preserve them at the end.
    """
    if parent_tag in order_map:
        order = order_map[parent_tag]
        try:
            return order.index(child_tag)
        except ValueError:
            return len(order)
    return 0
