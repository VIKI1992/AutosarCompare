"""
ARXML Parser

Parses AUTOSAR ARXML files into the typed AutosarElement tree model.
Uses the AUTOSAR metamodel for type classification and reference detection.

Key behaviors matching dSPACE:
- Elements are classified by ItemKind (Object, Reference, ObjectCollection, Value, ValueCollection)
- shortName is extracted as the split key for alignment
- References (elements ending in -REF or containing REF in tag) are identified
- XML comments above <AUTOSAR> root are captured for WithRootComment conditions
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from .autosar_model import AutosarElement, AutosarFile, ItemKind

# AUTOSAR 4.x namespace
AR_NS = "http://autosar.org/schema/r4.0"
AR_NS_PREFIX = f"{{{AR_NS}}}"

# Tags that indicate reference properties
REFERENCE_TAG_PATTERNS = [
    re.compile(r".*-REF$"),
    re.compile(r".*-TREF$"),
    re.compile(r".*REF$"),
]

# Tags that indicate collections (pluralized container elements)
COLLECTION_TAG_PATTERNS = [
    re.compile(r".*S$"),  # e.g., AR-PACKAGES, ELEMENTS, PORTS, etc.
]

# Tags that are known collection containers in AUTOSAR
KNOWN_COLLECTION_TAGS = {
    "AR-PACKAGES", "ELEMENTS", "PORTS", "CONNECTORS", "COMPONENTS",
    "DATA-TYPE-MAPS", "OPERATION-MAPPINGS", "DATA-MAPPINGS",
    "PORTS", "CONNECTORS", "COMPONENTS", "PORTS",
    "SUB-CONTAINERS", "PARAMETER-VALUES", "REFERENCE-VALUES",
    "CONTAINERS", "ECUC-VALUES", "ECUC-VALUE-COLLECTION",
    "INTERNAL-BEHAVIORS", "RUNNABLES", "EVENTS",
    "DATA-READ-ACCESSS", "DATA-WRITE-ACCESSS", "DATA-RECEIVE-POINT-BY-ARGUMENTS",
    "DATA-SEND-POINTS", "SERVER-CALL-POINTS", "MODE-ACCESS-POINTS",
    "CONSTANT-VALUE-MAPPING-REFS", "COMPU-INTERNAL-TO-PHYS",
    "INCLUDED-DATA-TYPE-SETS", "DATA-TYPE-REFS",
    "SW-DATA-DEF-PROPS-VARIANTS", "ANNOTATIONS", "ADMIN-DATA",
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
}

# Known AUTOSAR element types (XML tag to metamodel type mapping)
TAG_TO_TYPE: dict[str, str] = {
    "AUTOSAR": "AUTOSAR",
    "AR-PACKAGE": "ARPackage",
    "AR-PACKAGES": "ARPackage_Collection",

    # SWC types
    "APPLICATION-SW-COMPONENT-TYPE": "ApplicationSwComponentType",
    "SENSOR-ACTUATOR-SW-COMPONENT-TYPE": "SensorActuatorSwComponentType",
    "COMPLEX-DEVICE-DRIVER-SW-COMPONENT-TYPE": "ComplexDeviceDriverSwComponentType",
    "SERVICE-SW-COMPONENT-TYPE": "ServiceSwComponentType",
    "ECU-ABSTRACTION-SW-COMPONENT-TYPE": "EcuAbstractionSwComponentType",
    "COMPOSITION-SW-COMPONENT-TYPE": "CompositionSwComponentType",
    "SWC-IMPLEMENTATION": "SwcImplementation",

    # Port interfaces
    "SENDER-RECEIVER-INTERFACE": "SenderReceiverInterface",
    "CLIENT-SERVER-INTERFACE": "ClientServerInterface",

    # Ports
    "P-PORT-PROTOTYPE": "PPortPrototype",
    "R-PORT-PROTOTYPE": "RPortPrototype",
    "PR-PORT-PROTOTYPE": "PRPortPrototype",

    # Data types
    "APPLICATION-PRIMITIVE-DATA-TYPE": "ApplicationPrimitiveDataType",
    "APPLICATION-RECORD-DATA-TYPE": "ApplicationRecordDataType",
    "APPLICATION-ARRAY-DATA-TYPE": "ApplicationArrayDataType",
    "IMPLEMENTATION-DATA-TYPE": "ImplementationDataType",

    # Constants
    "CONSTANT-SPECIFICATION": "ConstantSpecification",
    "NUMERICAL-VALUE-SPECIFICATION": "NumericalValueSpecification",
    "TEXT-VALUE-SPECIFICATION": "TextValueSpecification",
    "APPLICATION-VALUE-SPECIFICATION": "ApplicationValueSpecification",
    "RECORD-VALUE-SPECIFICATION": "RecordValueSpecification",
    "ARRAY-VALUE-SPECIFICATION": "ArrayValueSpecification",
    "CONSTANT-SPECIFICATION-MAPPING": "ConstantSpecificationMapping",
    "CONSTANT-SPECIFICATION-MAPPING-SET": "ConstantSpecificationMappingSet",

    # Computation
    "COMPU-METHOD": "CompuMethod",
    "DATA-CONSTR": "DataConstr",
    "UNIT": "Unit",

    # BSW / ECUC
    "ECUC-MODULE-CONFIGURATION-VALUES": "EcucModuleConfigurationValues",
    "ECUC-CONTAINER-VALUE": "EcucContainerValue",
    "ECUC-NUMERICAL-PARAM-VALUE": "EcucNumericalParamValue",
    "ECUC-TEXTUAL-PARAM-VALUE": "EcucTextualParamValue",
    "ECUC-ADD-INFO-PARAM-VALUE": "EcucAddInfoParamValue",
    "ECUC-REFERENCE-VALUE": "EcucReferenceValue",
    "BSW-MODULE-DESCRIPTION": "BswModuleDescription",
    "BSW-IMPLEMENTATION": "BswImplementation",

    # Admin
    "ADMIN-DATA": "AdminData",
    "SDG": "Sdg",

    # Included data type sets
    "INCLUDED-DATA-TYPE-SET": "IncludedDataTypeSet",

    # Behaviors
    "SWC-INTERNAL-BEHAVIOR": "SwcInternalBehavior",
    "RUNNABLE-ENTITY": "RunnableEntity",

    # System
    "SYSTEM": "System",
    "SYSTEM-MAPPING": "SystemMapping",
}


def _strip_ns(tag: str) -> str:
    """Remove namespace prefix from XML tag."""
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


def _is_reference_tag(tag: str) -> bool:
    """Check if an XML tag represents a reference property."""
    stripped = _strip_ns(tag)
    return any(p.match(stripped) for p in REFERENCE_TAG_PATTERNS)


def _is_collection_tag(tag: str) -> bool:
    """Check if an XML tag represents a collection."""
    stripped = _strip_ns(tag)
    return stripped in KNOWN_COLLECTION_TAGS


def _determine_item_kind(tag: str, element: ET.Element, has_short_name: bool) -> ItemKind:
    """Determine the ItemKind for an ARXML element."""
    stripped = _strip_ns(tag)

    if _is_reference_tag(tag):
        return ItemKind.REFERENCE

    if _is_collection_tag(tag):
        # Check if children are objects or values
        children = list(element)
        if children:
            first_child_tag = _strip_ns(children[0].tag)
            if first_child_tag == "SHORT-NAME" or TAG_TO_TYPE.get(first_child_tag):
                return ItemKind.OBJECT_COLLECTION
        return ItemKind.VALUE_COLLECTION if not has_short_name and not children else ItemKind.OBJECT_COLLECTION

    if has_short_name or stripped in TAG_TO_TYPE:
        return ItemKind.OBJECT

    # Leaf elements with only text are values
    if len(list(element)) == 0 and element.text and element.text.strip():
        return ItemKind.VALUE

    # Elements with children but no short name - check if they're typed
    if len(list(element)) > 0:
        return ItemKind.OBJECT

    return ItemKind.VALUE


def _determine_autosar_type(tag: str, element: ET.Element) -> str:
    """Determine the AUTOSAR metamodel type from XML tag."""
    stripped = _strip_ns(tag)
    return TAG_TO_TYPE.get(stripped, stripped)


def _extract_root_comments(file_path: str) -> list[str]:
    """Extract XML comments that appear before the <AUTOSAR> root element."""
    comments = []
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("<!--") and stripped.endswith("-->"):
                    comments.append(stripped[4:-3].strip())
                elif stripped.startswith("<!--"):
                    # Multi-line comment start
                    comment = stripped[4:]
                    for inner_line in f:
                        inner_stripped = inner_line.strip()
                        if inner_stripped.endswith("-->"):
                            comment += " " + inner_stripped[:-3].strip()
                            break
                        comment += " " + inner_stripped
                    comments.append(comment.strip())
                elif "<AUTOSAR" in stripped or f"<{AR_NS_PREFIX}AUTOSAR" in stripped:
                    break
    except (OSError, UnicodeDecodeError):
        pass
    return comments


def _parse_element(xml_elem: ET.Element, parent: Optional[AutosarElement] = None) -> AutosarElement:
    """Recursively parse an XML element into an AutosarElement."""
    tag = _strip_ns(xml_elem.tag)

    # Extract shortName
    short_name = ""
    short_name_elem = xml_elem.find(f"{AR_NS_PREFIX}SHORT-NAME")
    if short_name_elem is None:
        short_name_elem = xml_elem.find("SHORT-NAME")
    if short_name_elem is not None and short_name_elem.text:
        short_name = short_name_elem.text.strip()

    has_short_name = bool(short_name)
    item_kind = _determine_item_kind(xml_elem.tag, xml_elem, has_short_name)
    autosar_type = _determine_autosar_type(xml_elem.tag, xml_elem)

    # Extract text value - preserve for ALL elements that have text content.
    # For multiline values (embedded code), preserve internal whitespace exactly.
    # Only strip outer whitespace for simple single-line values.
    value = ""
    if xml_elem.text and xml_elem.text.strip():
        raw = xml_elem.text
        if "\n" in raw:
            # Multiline: preserve exactly as-is (the XML parser already handled entities)
            value = raw
        else:
            value = raw.strip()

    # Determine role (the element's tag name in parent context)
    role = tag

    # Build element
    elem = AutosarElement(
        tag=tag,
        short_name=short_name,
        autosar_type=autosar_type,
        role=role,
        value=value,
        kind=item_kind,
        attributes={k: v for k, v in xml_elem.attrib.items() if not k.startswith("{")},
        parent=parent,
        is_reference=item_kind == ItemKind.REFERENCE,
        reference_path=value if item_kind == ItemKind.REFERENCE else "",
        has_real_short_name=has_short_name,
    )

    # Parse children (skip SHORT-NAME as it's already extracted)
    for child_xml in xml_elem:
        child_tag = _strip_ns(child_xml.tag)
        if child_tag == "SHORT-NAME":
            continue
        child_elem = _parse_element(child_xml, parent=elem)
        elem.children.append(child_elem)

    # Create synthetic Uuid child for display in comparison tree
    uuid_value = elem.attributes.get("UUID", "")
    if uuid_value:
        uuid_child = AutosarElement(
            tag="Uuid",
            short_name="Uuid",
            autosar_type="Uuid",
            role="Uuid",
            value=uuid_value,
            kind=ItemKind.VALUE,
            parent=elem,
            is_attribute_value=True,
            has_real_short_name=False,
        )
        elem.children.insert(0, uuid_child)

    # For ECUC params without SHORT-NAME, extract display name from DEFINITION-REF
    # Matches webapp behavior: use last path segment of DEFINITION-REF as the name
    if not elem.short_name:
        def_ref_elem = xml_elem.find(f"{AR_NS_PREFIX}DEFINITION-REF")
        if def_ref_elem is None:
            def_ref_elem = xml_elem.find("DEFINITION-REF")
        if def_ref_elem is not None and def_ref_elem.text:
            ref_path = def_ref_elem.text.strip()
            if "/" in ref_path:
                elem.short_name = ref_path.rsplit("/", 1)[-1]

    return elem


def parse_arxml(file_path: str) -> AutosarFile:
    """Parse an ARXML file into the typed AutosarFile model.

    Args:
        file_path: Path to the .arxml file.

    Returns:
        AutosarFile with parsed root element and indices built.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"ARXML file not found: {file_path}")

    # Extract root comments before parsing (for WithRootComment condition)
    root_comments = _extract_root_comments(file_path)

    # Parse XML
    tree = ET.parse(file_path)
    xml_root = tree.getroot()

    # Extract schema version from AUTOSAR root attributes
    schema_version = ""
    for attr_name, attr_val in xml_root.attrib.items():
        if "schemalocation" in attr_name.lower():
            schema_version = attr_val
            break

    # Parse into typed model
    root_elem = _parse_element(xml_root)

    arxml_file = AutosarFile(
        file_path=str(path.resolve()),
        root=root_elem,
        schema_version=schema_version,
        root_comments=root_comments,
    )

    # Build indices for fast lookup
    arxml_file.build_indices()

    return arxml_file
