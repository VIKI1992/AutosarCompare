"""
PR Diff Document Generator.

Compares ARXML files between a git base branch and the current working tree,
filters out noise (UUIDs, ADMIN-DATA, element reordering), and generates a
self-contained HTML document summarizing all meaningful configuration changes.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path

from .arxml_parser import parse_arxml
from .comparator import Comparator, ComparisonItem, ComparisonResult

# Structural XML container segments that carry no semantic info for a reviewer.
# Mirrors KNOWN_COLLECTION_TAGS from arxml_parser.py — keep in sync.
_BOILERPLATE_SEGMENTS = {
    "AR-PACKAGES", "ELEMENTS", "INTERNAL-BEHAVIORS", "CONTAINERS",
    "SUB-CONTAINERS", "PARAMETER-VALUES", "REFERENCE-VALUES",
    "ECUC-VALUES", "ECUC-VALUE-COLLECTION", "PORTS", "EVENTS", "RUNNABLES",
    "CONNECTORS", "COMPONENTS", "DATA-TYPE-MAPS", "OPERATION-MAPPINGS",
    "DATA-MAPPINGS", "DATA-READ-ACCESSS", "DATA-WRITE-ACCESSS",
    "DATA-RECEIVE-POINT-BY-ARGUMENTS", "DATA-SEND-POINTS",
    "SERVER-CALL-POINTS", "MODE-ACCESS-POINTS",
    "CONSTANT-VALUE-MAPPING-REFS", "COMPU-INTERNAL-TO-PHYS",
    "INCLUDED-DATA-TYPE-SETS", "DATA-TYPE-REFS",
    "SW-DATA-DEF-PROPS-VARIANTS", "ANNOTATIONS",
    "SDGS", "SD", "SDG-CONTENTS",
    "VALUE-PAIRS", "COMPU-SCALES", "COMPU-RATIONAL-COEFFS",
    "COMPU-NUMERATOR", "COMPU-DENOMINATOR",
    "SW-CALPRM-ACCESSS", "PER-INSTANCE-MEMORYS",
    "EXCLUSIVE-AREAS", "CAN-ENTER-EXCLUSIVE-AREA-REFS",
    "INVALIDATION-POLICYS", "HANDLE-OUT-OF-RANGE-STATUS",
    "QUEUED-RECEIVER-COM-SPEC", "NONQUEUED-RECEIVER-COM-SPEC",
    "NONQUEUED-SENDER-COM-SPEC", "QUEUED-SENDER-COM-SPEC",
    "CLIENT-COM-SPEC", "SERVER-COM-SPEC",
    "PROVIDED-COM-SPECS", "REQUIRED-COM-SPECS",
    "RECORD-ELEMENTS", "ARRAY-SIZE",
    "ECUC-MODULE-CONFIGURATION-VALUES-REF-CONDITIONAL",
}

# Human-readable descriptions for common AUTOSAR element types and XML tags.
_TYPE_DESCRIPTIONS: dict[str, str] = {
    # SWC architecture
    "RunnableEntity": "Executable function within an SWC",
    "PPortPrototype": "Provided (output) port",
    "RPortPrototype": "Required (input) port",
    "PRPortPrototype": "Provided-required (bidirectional) port",
    "ApplicationSwComponentType": "Application software component",
    "ComplexDeviceDriverSwComponentType": "Complex device driver SWC",
    "SensorActuatorSwComponentType": "Sensor/actuator SWC",
    "ServiceSwComponentType": "Service software component",
    "EcuAbstractionSwComponentType": "ECU abstraction SWC",
    "CompositionSwComponentType": "Composition (container) SWC",
    "SwcImplementation": "SWC implementation mapping",
    "SenderReceiverInterface": "Sender-receiver port interface",
    "ClientServerInterface": "Client-server port interface",
    # Data types
    "ImplementationDataType": "Implementation-level data type",
    "ApplicationPrimitiveDataType": "Application primitive data type",
    "ApplicationRecordDataType": "Application record (struct) data type",
    "ApplicationArrayDataType": "Application array data type",
    # ECUC
    "EcucContainerValue": "ECUC configuration container",
    "EcucNumericalParamValue": "ECUC numerical parameter",
    "EcucTextualParamValue": "ECUC textual parameter",
    "EcucReferenceValue": "ECUC reference parameter",
    "EcucModuleConfigurationValues": "ECUC module configuration",
    # XML tags that appear as types (unmapped in TAG_TO_TYPE)
    "OPERATION-INVOKED-EVENT": "Event triggered by a client-server operation call",
    "TIMING-EVENT": "Periodic timing event (cyclic trigger)",
    "INIT-EVENT": "Event triggered at SWC initialization",
    "HANDLE-TERMINATION-AND-RESTART": "SWC termination/restart behavior policy",
    "ASSEMBLY-SW-CONNECTOR": "Connector between SWC ports in a composition",
    "DELEGATION-SW-CONNECTOR": "Connector delegating a composition port to an inner SWC port",
    "VALUE": "Leaf configuration value",
    "VALUE-REF": "Reference to another AUTOSAR element",
    "ECUC-MODULE-CONFIGURATION-VALUES-REF": "Reference to an ECUC module configuration",
    # Constants & computation
    "ConstantSpecification": "Constant value specification",
    "NumericalValueSpecification": "Numerical constant value",
    "TextValueSpecification": "Textual constant value",
    "CompuMethod": "Computation method (scaling/conversion)",
    "DataConstr": "Data constraint definition",
    "Unit": "Physical unit definition",
}


def _simplify_path(path: str) -> str:
    """Strip boilerplate AUTOSAR XML structure segments from an element path."""
    segments = path.strip("/").split("/")
    meaningful = [s for s in segments if s not in _BOILERPLATE_SEGMENTS]
    return " / ".join(meaningful) if meaningful else path


def _get_property_name(elem, name: str, value: str) -> str:
    """Derive a meaningful property name when display_name fell back to value."""
    if not elem or elem.short_name:
        return ""
    if not value or name != value:
        return ""
    # name == value means display_name returned the value text, not an identifier
    tag = elem.tag
    if tag in ("VALUE", "VALUE-REF") and elem.parent:
        return elem.parent.short_name or elem.parent.tag
    return tag


@dataclass
class DiffEntry:
    """A single meaningful difference in an ARXML file."""
    path: str           # AUTOSAR element path (full, original)
    name: str           # element display name
    kind: str           # "changed", "added", "removed"
    old_value: str = ""
    new_value: str = ""
    element_type: str = ""
    display_path: str = ""    # simplified path (boilerplate stripped)
    property_name: str = ""   # property context when name is just a value
    type_description: str = ""  # human-readable description of element_type


@dataclass
class FileDiff:
    """All meaningful diffs for one ARXML file."""
    rel_path: str
    entries: list[DiffEntry] = field(default_factory=list)


def _git_run(args: list[str], cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        capture_output=True, text=True, cwd=cwd, encoding="utf-8", errors="replace",
    )


def _is_noise(item: ComparisonItem) -> bool:
    """Check if this comparison item is noise that should be filtered out."""
    # UUID attributes
    if item.left_property == "Uuid" or item.right_property == "Uuid":
        return True
    # ADMIN-DATA subtree
    name = item.left_name or item.right_name
    prop = item.left_property or item.right_property
    if name == "ADMIN-DATA" or prop == "ADMIN-DATA":
        return True
    # Check ancestors for ADMIN-DATA
    parent = item.parent
    while parent is not None:
        pname = parent.left_name or parent.right_name
        pprop = parent.left_property or parent.right_property
        if pname == "ADMIN-DATA" or pprop == "ADMIN-DATA":
            return True
        parent = parent.parent
    return False


def _collect_meaningful_diffs(item: ComparisonItem, entries: list[DiffEntry]) -> None:
    """Walk the comparison tree and collect meaningful leaf diffs."""
    if _is_noise(item):
        return

    if item.result == ComparisonResult.DIFFERENT:
        # Only collect leaf-level value differences (not structural containers)
        if not item.children:
            path = ""
            if item.left_element:
                path = item.left_element.path
            elif item.right_element:
                path = item.right_element.path
            elem = item.left_element or item.right_element
            name = item.left_name or item.right_name
            etype = elem.autosar_type if elem else ""
            entries.append(DiffEntry(
                path=path,
                name=name,
                kind="changed",
                old_value=item.left_value,
                new_value=item.right_value,
                element_type=etype,
                display_path=_simplify_path(path),
                property_name=_get_property_name(elem, name, item.left_value or item.right_value),
                type_description=_TYPE_DESCRIPTIONS.get(etype, ""),
            ))

    elif item.result == ComparisonResult.LEFT_ORPHAN:
        elem = item.left_element
        path = elem.path if elem else ""
        name = item.left_name
        etype = elem.autosar_type if elem else ""
        entries.append(DiffEntry(
            path=path,
            name=name,
            kind="removed",
            old_value=item.left_value,
            element_type=etype,
            display_path=_simplify_path(path),
            property_name=_get_property_name(elem, name, item.left_value),
            type_description=_TYPE_DESCRIPTIONS.get(etype, ""),
        ))
        return  # don't recurse into orphan children

    elif item.result == ComparisonResult.RIGHT_ORPHAN:
        elem = item.right_element
        path = elem.path if elem else ""
        name = item.right_name
        etype = elem.autosar_type if elem else ""
        entries.append(DiffEntry(
            path=path,
            name=name,
            kind="added",
            new_value=item.right_value,
            element_type=etype,
            display_path=_simplify_path(path),
            property_name=_get_property_name(elem, name, item.right_value),
            type_description=_TYPE_DESCRIPTIONS.get(etype, ""),
        ))
        return

    for child in item.children:
        _collect_meaningful_diffs(child, entries)


def find_changed_arxml_files(project_root: str, base_branch: str) -> dict[str, list[str]]:
    """Use git to find added, modified, and deleted .arxml files."""
    result = {}
    for filter_code, key in [("A", "added"), ("M", "modified"), ("D", "deleted")]:
        r = _git_run(
            ["diff", "--name-only", f"--diff-filter={filter_code}", base_branch, "--", "*.arxml"],
            cwd=project_root,
        )
        files = [f.strip() for f in r.stdout.strip().split("\n") if f.strip()]
        result[key] = files
    return result


def compare_modified_file(project_root: str, base_branch: str, rel_path: str) -> FileDiff:
    """Compare a single modified file between base branch and working tree."""
    # Get base version from git
    r = _git_run(["show", f"{base_branch}:{rel_path}"], cwd=project_root)
    if r.returncode != 0:
        return FileDiff(rel_path=rel_path)

    base_content = r.stdout.encode("utf-8")

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".arxml", delete=False, mode="wb") as tmp_f:
            tmp_f.write(base_content)
            tmp = tmp_f.name

        old_file = parse_arxml(tmp)
        new_file = parse_arxml(os.path.join(project_root, rel_path))
        comparator = Comparator()
        root = comparator.compare(old_file, new_file)

        entries: list[DiffEntry] = []
        _collect_meaningful_diffs(root, entries)
        return FileDiff(rel_path=rel_path, entries=entries)
    except Exception as e:
        return FileDiff(
            rel_path=rel_path,
            entries=[DiffEntry(path="", name=f"ERROR: {e}", kind="changed")],
        )
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def generate_pr_diff(project_root: str, base_branch: str = "origin/develop",
                     output_path: str = "pr_diff.html",
                     progress_callback=None) -> str:
    """Generate an HTML diff document for all changed ARXML files.

    Returns the output file path.
    """
    project_root = str(Path(project_root).resolve())
    project_name = Path(project_root).name

    # Get current branch name
    r = _git_run(["rev-parse", "--abbrev-ref", "HEAD"], cwd=project_root)
    current_branch = r.stdout.strip() if r.returncode == 0 else "unknown"

    # Find changed files
    changes = find_changed_arxml_files(project_root, base_branch)
    added = changes["added"]
    modified = changes["modified"]
    deleted = changes["deleted"]

    total = len(modified)
    file_diffs: list[FileDiff] = []

    for i, rel_path in enumerate(sorted(modified)):
        if progress_callback:
            progress_callback(i + 1, total, rel_path)
        fd = compare_modified_file(project_root, base_branch, rel_path)
        if fd.entries:
            file_diffs.append(fd)

    # Count totals
    total_changed = sum(len(fd.entries) for fd in file_diffs)
    total_params_changed = sum(1 for fd in file_diffs for e in fd.entries if e.kind == "changed")
    total_params_added = sum(1 for fd in file_diffs for e in fd.entries if e.kind == "added")
    total_params_removed = sum(1 for fd in file_diffs for e in fd.entries if e.kind == "removed")

    # Generate HTML
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    html = _generate_html(
        project_name=project_name,
        current_branch=current_branch,
        base_branch=base_branch,
        generated_at=now,
        file_diffs=file_diffs,
        added_files=sorted(added),
        deleted_files=sorted(deleted),
        modified_count=len(modified),
        files_with_diffs=len(file_diffs),
        total_changed=total_changed,
        total_params_changed=total_params_changed,
        total_params_added=total_params_added,
        total_params_removed=total_params_removed,
    )

    Path(output_path).write_text(html, encoding="utf-8")
    return output_path


def _generate_html(**kwargs) -> str:
    e = escape  # shorthand

    parts = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>ARXML PR Diff &mdash; {e(kwargs['project_name'])} &mdash; {e(kwargs['current_branch'])}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif;
         max-width: 1300px; margin: 0 auto; padding: 20px; color: #24292e;
         background: #fff; line-height: 1.5; }}
  h1 {{ border-bottom: 2px solid #2563eb; padding-bottom: 8px; font-size: 22px; }}
  h2 {{ font-size: 17px; margin-top: 28px; color: #1f2937; }}
  .meta {{ color: #586069; font-size: 13px; margin-bottom: 16px; }}
  .summary-table {{ width: auto; border-collapse: collapse; margin-bottom: 20px; }}
  .summary-table td, .summary-table th {{ padding: 6px 16px; border: 1px solid #d1d5db;
    font-size: 13px; }}
  .summary-table th {{ background: #f6f8fa; text-align: left; }}
  .count {{ font-weight: bold; text-align: right; }}
  details {{ margin: 6px 0; border: 1px solid #d0d7de; border-radius: 6px; }}
  summary {{ cursor: pointer; padding: 8px 12px; background: #f6f8fa;
             border-radius: 6px; font-size: 13px; user-select: none; }}
  summary:hover {{ background: #eaeef2; }}
  details[open] > summary {{ border-bottom: 1px solid #d0d7de;
    border-radius: 6px 6px 0 0; }}
  .diff-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  .diff-table th {{ background: #f6f8fa; padding: 5px 8px; border: 1px solid #d1d5db;
    text-align: left; position: sticky; top: 0; }}
  .diff-table td {{ padding: 4px 8px; border: 1px solid #d1d5db;
    vertical-align: top; word-break: break-word; }}
  .diff-table tr.changed {{ background: #fff8e1; }}
  .diff-table tr.added {{ background: #e6ffed; }}
  .diff-table tr.removed {{ background: #ffeef0; }}
  .badge {{ display: inline-block; padding: 1px 6px; border-radius: 3px;
            font-size: 11px; font-weight: 600; }}
  .badge-changed {{ background: #fef3c7; color: #92400e; }}
  .badge-added {{ background: #d1fae5; color: #065f46; }}
  .badge-removed {{ background: #fee2e2; color: #991b1b; }}
  .file-list {{ font-size: 13px; }}
  .file-list li {{ padding: 2px 0; font-family: 'Consolas', 'Courier New', monospace; }}
  .no-diffs {{ color: #6b7280; font-style: italic; font-size: 13px; }}
  .val {{ font-family: 'Consolas', 'Courier New', monospace; font-size: 12px; }}
  .diff-table td[title], .diff-table span[title] {{
    cursor: help; text-decoration-line: underline;
    text-decoration-style: dotted; text-underline-offset: 2px; }}
</style>
</head>
<body>
<h1>ARXML Configuration Changes</h1>
<p class="meta">
  Project: <strong>{e(kwargs['project_name'])}</strong> &nbsp;|&nbsp;
  Branch: <strong>{e(kwargs['current_branch'])}</strong> &rarr; {e(kwargs['base_branch'])} &nbsp;|&nbsp;
  Generated: {e(kwargs['generated_at'])}
</p>

<h2>Summary</h2>
<table class="summary-table">
  <tr><th>Metric</th><th class="count">Count</th></tr>
  <tr><td>ARXML files modified (with meaningful changes)</td><td class="count">{kwargs['files_with_diffs']}</td></tr>
  <tr><td>ARXML files modified (total, including noise-only)</td><td class="count">{kwargs['modified_count']}</td></tr>
  <tr><td>New ARXML files</td><td class="count">{len(kwargs['added_files'])}</td></tr>
  <tr><td>Deleted ARXML files</td><td class="count">{len(kwargs['deleted_files'])}</td></tr>
  <tr><td>Parameter values changed</td><td class="count">{kwargs['total_params_changed']}</td></tr>
  <tr><td>Elements added</td><td class="count">{kwargs['total_params_added']}</td></tr>
  <tr><td>Elements removed</td><td class="count">{kwargs['total_params_removed']}</td></tr>
</table>
"""]

    # Modified files with diffs
    file_diffs = kwargs['file_diffs']
    if file_diffs:
        parts.append("<h2>Modified Files</h2>\n")
        for fd in file_diffs:
            n_changed = sum(1 for x in fd.entries if x.kind == "changed")
            n_added = sum(1 for x in fd.entries if x.kind == "added")
            n_removed = sum(1 for x in fd.entries if x.kind == "removed")
            badges = []
            if n_changed:
                badges.append(f'<span class="badge badge-changed">{n_changed} changed</span>')
            if n_added:
                badges.append(f'<span class="badge badge-added">{n_added} added</span>')
            if n_removed:
                badges.append(f'<span class="badge badge-removed">{n_removed} removed</span>')
            badge_html = " ".join(badges)

            parts.append(f'<details>\n<summary>{e(fd.rel_path)} &nbsp; {badge_html}</summary>\n')
            parts.append('<table class="diff-table">\n')
            parts.append("<tr><th>Context</th><th>Property</th><th>Type</th><th>Old Value</th><th>New Value</th></tr>\n")
            for entry in fd.entries:
                cls = entry.kind
                old_val = f'<span class="val">{e(entry.old_value)}</span>' if entry.old_value else "&mdash;"
                new_val = f'<span class="val">{e(entry.new_value)}</span>' if entry.new_value else "&mdash;"
                # Simplified path with full path in tooltip
                path_display = e(entry.display_path) if entry.display_path else e(entry.path)
                path_title = f' title="{e(entry.path)}"' if entry.display_path else ""
                # Use property_name when display_name was just the value
                name_display = e(entry.property_name) if entry.property_name else e(entry.name)
                # Type with human-readable description tooltip
                if entry.type_description:
                    type_html = f'<span title="{e(entry.type_description)}">{e(entry.element_type)}</span>'
                else:
                    type_html = e(entry.element_type)
                parts.append(
                    f'<tr class="{cls}">'
                    f'<td{path_title}>{path_display}</td>'
                    f'<td><strong>{name_display}</strong></td>'
                    f'<td>{type_html}</td>'
                    f'<td>{old_val}</td>'
                    f'<td>{new_val}</td>'
                    f'</tr>\n'
                )
            parts.append("</table>\n</details>\n")
    else:
        parts.append('<p class="no-diffs">No meaningful parameter changes detected in modified files.</p>\n')

    # New files
    added_files = kwargs['added_files']
    if added_files:
        parts.append(f"<h2>New Files ({len(added_files)})</h2>\n<ul class='file-list'>\n")
        for f in added_files:
            parts.append(f"  <li>{e(f)}</li>\n")
        parts.append("</ul>\n")

    # Deleted files
    deleted_files = kwargs['deleted_files']
    if deleted_files:
        parts.append(f"<h2>Deleted Files ({len(deleted_files)})</h2>\n<ul class='file-list'>\n")
        for f in deleted_files:
            parts.append(f"  <li>{e(f)}</li>\n")
        parts.append("</ul>\n")

    parts.append("</body>\n</html>\n")
    return "".join(parts)
