"""
ARXML Validator

Self-contained AUTOSAR ARXML schema validation using lxml.
Validates files against the official AUTOSAR XSD schemas (extracted from
dSPACE DomainClasses.Autosar.V4xx.dll embedded resources).

Replicates the validation behavior of dSPACEAutosarCompare.Console.exe
when comparing a file against itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree


SCHEMA_DIR = Path(__file__).resolve().parent / "schemas" / "autosar"

AR_NAMESPACE = "http://autosar.org/schema/r4.0"

# Map schemaLocation references to XSD filenames.
# ARXML files declare e.g. "AUTOSAR_00049.xsd" in xsi:schemaLocation.
_SCHEMA_FILE_RE = re.compile(r"(AUTOSAR[_\-][\w\-.]+\.xsd)")

# Cache compiled schemas to avoid re-parsing on every validation.
_schema_cache: dict[str, etree.XMLSchema] = {}


@dataclass
class ValidationResult:
    valid: bool
    exit_code: int
    messages: list[str] = field(default_factory=list)
    schema_version: str = ""


def _load_schema(schema_filename: str) -> etree.XMLSchema | None:
    """Load and cache an AUTOSAR XSD schema."""
    if schema_filename in _schema_cache:
        return _schema_cache[schema_filename]

    schema_path = SCHEMA_DIR / schema_filename
    if not schema_path.exists():
        return None

    with open(schema_path, "rb") as f:
        schema_doc = etree.parse(f)
    schema = etree.XMLSchema(schema_doc)
    _schema_cache[schema_filename] = schema
    return schema


def _detect_schema_version(root: etree._Element) -> str | None:
    """Extract the AUTOSAR schema filename from xsi:schemaLocation."""
    schema_loc = root.get(
        "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation", ""
    )
    match = _SCHEMA_FILE_RE.search(schema_loc)
    return match.group(1) if match else None


def validate_arxml(file_path: str) -> ValidationResult:
    """Validate an ARXML file against its declared AUTOSAR XSD schema.

    Exit codes (matching dSPACE conventions):
        0   - Valid ARXML
        300 - File error (not found, malformed XML, wrong namespace)
        301 - Schema validation error
    """
    path = Path(file_path)

    # 1. File existence
    if not path.exists():
        return ValidationResult(
            valid=False, exit_code=300,
            messages=[f"File not found: {file_path}"],
        )

    # 2. XML well-formedness
    try:
        doc = etree.parse(str(path))
    except etree.XMLSyntaxError as exc:
        return ValidationResult(
            valid=False, exit_code=300,
            messages=[f"Not a valid XML file: {file_path}", str(exc)],
        )

    root = doc.getroot()

    # 3. AUTOSAR namespace check
    tag_ns = etree.QName(root.tag).namespace if root.tag.startswith("{") else None
    if tag_ns != AR_NAMESPACE:
        return ValidationResult(
            valid=False, exit_code=300,
            messages=[f"Namespace not supported: {tag_ns or '(none)'}. "
                      f"Expected: {AR_NAMESPACE}"],
        )

    # 4. Schema version detection
    schema_filename = _detect_schema_version(root)
    if not schema_filename:
        return ValidationResult(
            valid=False, exit_code=301,
            messages=["No schema version found in xsi:schemaLocation attribute."],
        )

    # 5. Load XSD schema
    schema = _load_schema(schema_filename)
    if schema is None:
        return ValidationResult(
            valid=False, exit_code=301,
            messages=[f"Schema file not available: {schema_filename}. "
                      f"Supported: {', '.join(sorted(p.name for p in SCHEMA_DIR.glob('AUTOSAR_*.xsd')))}"],
        )

    # 6. XSD validation
    is_valid = schema.validate(doc)
    schema_version = schema_filename.replace(".xsd", "")

    if is_valid:
        return ValidationResult(
            valid=True, exit_code=0,
            messages=[f"File is valid according to the {schema_version} schema: {file_path}"],
            schema_version=schema_version,
        )
    else:
        errors = [str(err) for err in schema.error_log]
        return ValidationResult(
            valid=False, exit_code=301,
            messages=[f"File is not valid according to the {schema_version} schema: {file_path}"]
                     + errors,
            schema_version=schema_version,
        )
