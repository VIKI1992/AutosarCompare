"""
ARXML Writer

Writes AutosarElement trees back to ARXML files.
Produces clean AUTOSAR-standard XML output with proper indentation.
"""

from __future__ import annotations

from typing import Optional

from .autosar_model import AutosarElement, AutosarFile, ItemKind
from .schema_order import build_element_order, extract_schema_filename, get_child_sort_key

AR_NS = "http://autosar.org/schema/r4.0"


def write_arxml(
    arxml_file: AutosarFile,
    output_path: str,
    sorted_output: bool = False,
    preserve_comments: bool = True,
) -> None:
    """Write an AutosarFile back to an ARXML file."""
    lines: list[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8" standalone="no"?>')

    if preserve_comments:
        for comment in arxml_file.root_comments:
            lines.append(f"<!-- {comment} -->")

    # Load schema element ordering map
    order_map: dict[str, list[str]] = {}
    schema_file = extract_schema_filename(arxml_file.schema_version)
    if schema_file:
        order_map = build_element_order(schema_file)

    # Build the AUTOSAR root with namespace attributes
    root = arxml_file.root
    ns_attrs = (
        f' xmlns="{AR_NS}"'
        f' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    )
    if arxml_file.schema_version:
        ns_attrs += f' xsi:schemaLocation="{arxml_file.schema_version}"'

    lines.append(f"<AUTOSAR{ns_attrs}>")

    children = root.children
    if sorted_output:
        children = _sort_children(children)
    elif order_map:
        children = _schema_order_children("AUTOSAR", children, order_map)
    else:
        children = _enforce_autosar_root_order(children)
    for child in children:
        _write_element(child, lines, indent=1, sorted_output=sorted_output,
                       order_map=order_map)

    lines.append("</AUTOSAR>")
    lines.append("")  # trailing newline

    # Match original file's line endings
    line_ending = _detect_line_ending(arxml_file.file_path)
    content = line_ending.join(lines)
    # If CRLF, also normalize any \n inside text values to \r\n
    if line_ending == "\r\n":
        # First normalize everything to \n, then convert all to \r\n
        content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    with open(output_path, "wb") as f:
        f.write(content.encode("utf-8"))


def _detect_line_ending(file_path: str) -> str:
    """Detect the line ending used in the original file."""
    try:
        with open(file_path, "rb") as f:
            chunk = f.read(4096)
            if b"\r\n" in chunk:
                return "\r\n"
    except (OSError, TypeError):
        pass
    return "\n"


def _xml_escape(text: str) -> str:
    """Escape XML special characters.

    Also escapes \\r as &#13; to match AUTOSAR file conventions
    (prevents XML parsers from normalizing \\r\\n to \\n on re-parse).
    """
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("\r", "&#13;"))


def _write_element(elem: AutosarElement, lines: list[str], indent: int,
                   sorted_output: bool,
                   order_map: dict[str, list[str]] | None = None) -> None:
    """Write a single element and its children."""
    prefix = "  " * indent
    tag = elem.tag

    # Build attribute string
    attrs = ""
    for k, v in elem.attributes.items():
        attrs += f' {k}="{_xml_escape(v)}"'

    # Leaf element with text value and no children
    if elem.value and not elem.children and not (elem.short_name and elem.has_real_short_name):
        lines.append(f"{prefix}<{tag}{attrs}>{_xml_escape(elem.value)}</{tag}>")
        return

    # Check if element has any content
    has_short_name = elem.short_name and elem.has_real_short_name
    has_children = bool(elem.children)
    has_value = bool(elem.value)

    if not has_short_name and not has_children and not has_value:
        # Empty element
        lines.append(f"{prefix}<{tag}{attrs}/>")
        return

    # Open tag
    lines.append(f"{prefix}<{tag}{attrs}>")

    # SHORT-NAME (must be first child per AUTOSAR schema)
    if has_short_name:
        lines.append(f"{prefix}  <SHORT-NAME>{_xml_escape(elem.short_name)}</SHORT-NAME>")

    # Text value for mixed content (rare but possible)
    if has_value and has_children:
        pass  # value is in text, handled differently

    # Children — apply schema ordering if available
    children = elem.children
    if sorted_output:
        children = _sort_children(children)
    elif order_map:
        children = _schema_order_children(tag, children, order_map)
    for child in children:
        if child.is_attribute_value:
            continue
        _write_element(child, lines, indent + 1, sorted_output, order_map)

    # Close tag
    lines.append(f"{prefix}</{tag}>")


def _schema_order_children(
    parent_tag: str,
    children: list[AutosarElement],
    order_map: dict[str, list[str]],
) -> list[AutosarElement]:
    """Sort children by their schema-defined position. Stable sort preserves
    relative order of elements with the same tag or unknown tags."""
    return sorted(
        children,
        key=lambda c: get_child_sort_key(parent_tag, c.tag, order_map),
    )


def _enforce_autosar_root_order(children: list[AutosarElement]) -> list[AutosarElement]:
    """Enforce AUTOSAR schema order ONLY for the AUTOSAR root element.

    Per AUTOSAR_00049.xsd, ADMIN-DATA must come before AR-PACKAGES.
    All other elements keep their original order.
    """
    # Only reorder if ADMIN-DATA is after AR-PACKAGES
    admin_idx = -1
    packages_idx = -1
    for i, child in enumerate(children):
        if child.tag == "ADMIN-DATA" and admin_idx < 0:
            admin_idx = i
        elif child.tag == "AR-PACKAGES" and packages_idx < 0:
            packages_idx = i

    if admin_idx >= 0 and packages_idx >= 0 and admin_idx > packages_idx:
        # Move ADMIN-DATA before AR-PACKAGES
        result = list(children)
        admin = result.pop(admin_idx)
        # Find the new position of AR-PACKAGES after removal
        new_pkg_idx = next(i for i, c in enumerate(result) if c.tag == "AR-PACKAGES")
        result.insert(new_pkg_idx, admin)
        return result

    return children


def _sort_children(children: list[AutosarElement]) -> list[AutosarElement]:
    """Sort children for consistent output."""
    def sort_key(elem: AutosarElement) -> str:
        if elem.short_name and elem.has_real_short_name:
            return elem.short_name
        for child in elem.children:
            if child.tag == "DEFINITION-REF" and child.value:
                return child.value
        return elem.tag

    return sorted(children, key=sort_key)
