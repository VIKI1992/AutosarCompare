"""
AUTOSAR Object Model

Typed object model for ARXML elements, supporting:
- 5 item kinds: Object, Reference, ObjectCollection, Value, ValueCollection
- AUTOSAR type hierarchy with inheritance
- Reference resolution (path-based AUTOSAR references)
- Element identity via shortName (split key)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ItemKind(Enum):
    """Classification of comparison tree items (from DiffReport_1-0-0.xsd)."""
    OBJECT = "Object"
    REFERENCE = "Reference"
    OBJECT_COLLECTION = "ObjectCollection"
    VALUE = "Value"
    VALUE_COLLECTION = "ValueCollection"


# AUTOSAR metamodel type inheritance hierarchy (subset relevant for WithType checks).
# Maps each type to its parent types (transitive).
# Based on AUTOSAR 4.x metamodel.
AUTOSAR_TYPE_HIERARCHY: dict[str, list[str]] = {
    # Base types
    "Referrable": [],
    "MultilanguageReferrable": ["Referrable"],
    "Identifiable": ["MultilanguageReferrable", "Referrable"],
    "CollectableElement": ["Identifiable", "MultilanguageReferrable", "Referrable"],
    "PackageableElement": ["CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ARElement": ["PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Software component types
    "SwComponentType": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "AtomicSwComponentType": ["SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationSwComponentType": ["AtomicSwComponentType", "SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "SensorActuatorSwComponentType": ["AtomicSwComponentType", "SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ComplexDeviceDriverSwComponentType": ["AtomicSwComponentType", "SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ServiceSwComponentType": ["AtomicSwComponentType", "SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "EcuAbstractionSwComponentType": ["AtomicSwComponentType", "SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "CompositionSwComponentType": ["SwComponentType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Implementation
    "Implementation": ["PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "SwcImplementation": ["Implementation", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Data types
    "AutosarDataType": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationDataType": ["AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationPrimitiveDataType": ["ApplicationDataType", "AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationCompositeDataType": ["ApplicationDataType", "AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationRecordDataType": ["ApplicationCompositeDataType", "ApplicationDataType", "AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ApplicationArrayDataType": ["ApplicationCompositeDataType", "ApplicationDataType", "AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ImplementationDataType": ["AutosarDataType", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Port interfaces
    "PortInterface": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "SenderReceiverInterface": ["PortInterface", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ClientServerInterface": ["PortInterface", "ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Ports
    "PortPrototype": ["Identifiable", "MultilanguageReferrable", "Referrable"],
    "AbstractProvidedPortPrototype": ["PortPrototype", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "PPortPrototype": ["AbstractProvidedPortPrototype", "PortPrototype", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "AbstractRequiredPortPrototype": ["PortPrototype", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "RPortPrototype": ["AbstractRequiredPortPrototype", "PortPrototype", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "PRPortPrototype": ["AbstractProvidedPortPrototype", "AbstractRequiredPortPrototype", "PortPrototype", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Access points
    "AbstractAccessPoint": ["Referrable"],
    "RunnableEntity": ["Identifiable", "MultilanguageReferrable", "Referrable"],

    # Constants
    "ConstantSpecification": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "ValueSpecification": ["Referrable"],
    "NumericalValueSpecification": ["ValueSpecification", "Referrable"],
    "TextValueSpecification": ["ValueSpecification", "Referrable"],
    "ApplicationValueSpecification": ["ValueSpecification", "Referrable"],
    "RecordValueSpecification": ["ValueSpecification", "Referrable"],
    "ArrayValueSpecification": ["ValueSpecification", "Referrable"],

    # Mappings
    "ConstantSpecificationMapping": ["Referrable"],
    "ConstantSpecificationMappingSet": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Computation methods
    "CompuMethod": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "DataConstr": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "Unit": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # Admin data
    "AdminData": ["Referrable"],
    "Sdg": ["Referrable"],

    # ECUC configuration
    "EcucModuleConfigurationValues": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "EcucContainerValue": ["Identifiable", "MultilanguageReferrable", "Referrable"],
    "EcucParameterValue": ["Referrable"],
    "EcucNumericalParamValue": ["EcucParameterValue", "Referrable"],
    "EcucTextualParamValue": ["EcucParameterValue", "Referrable"],
    "EcucAddInfoParamValue": ["EcucParameterValue", "Referrable"],
    "EcucReferenceValue": ["Referrable"],

    # BSW
    "BswModuleDescription": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "BswImplementation": ["Implementation", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],

    # System
    "System": ["ARElement", "PackageableElement", "CollectableElement", "Identifiable", "MultilanguageReferrable", "Referrable"],
    "SystemMapping": ["Identifiable", "MultilanguageReferrable", "Referrable"],

    # Included data type sets
    "IncludedDataTypeSet": ["Referrable"],
}


def is_type_or_subtype(element_type: str, check_type: str) -> bool:
    """Check if element_type is the same as or a subtype of check_type.

    Mirrors the dSPACE WithType condition which 'also checks inherited types
    based on the AUTOSAR metamodel'.
    """
    if element_type == check_type:
        return True
    parents = AUTOSAR_TYPE_HIERARCHY.get(element_type, [])
    return check_type in parents


@dataclass
class AutosarElement:
    """Represents a single AUTOSAR element in the parsed object tree."""

    tag: str  # XML tag name (without namespace)
    short_name: str  # AUTOSAR shortName (split key for alignment), empty if none
    autosar_type: str  # AUTOSAR metamodel type name
    role: str  # AUTOSAR role (the XML element name in parent context)
    value: str  # Text content for leaf values
    kind: ItemKind  # Item classification
    attributes: dict[str, str] = field(default_factory=dict)  # XML attributes
    children: list[AutosarElement] = field(default_factory=list)
    parent: Optional[AutosarElement] = field(default=None, repr=False)
    source_line: int = 0  # Line number in original file

    # Reference-specific
    is_reference: bool = False
    reference_path: str = ""  # Target path for references (e.g., /pkg/elem)

    # Metadata
    is_splittable: bool = False  # atpSplittable stereotype
    has_real_short_name: bool = False  # True if short_name came from <SHORT-NAME>, False if derived from DEFINITION-REF
    is_attribute_value: bool = False  # True for synthetic children derived from XML attributes (e.g., UUID)

    @property
    def path(self) -> str:
        """Full AUTOSAR path from root (e.g., /AUTOSAR/AR-PACKAGES/pkg1/elem1)."""
        parts = []
        elem = self
        while elem is not None:
            if elem.short_name:
                parts.append(elem.short_name)
            elif elem.tag != "AUTOSAR":
                parts.append(elem.tag)
            elem = elem.parent
        parts.reverse()
        return "/" + "/".join(parts) if parts else "/"

    @property
    def display_name(self) -> str:
        """Name for display in comparison tree.

        Priority (matches webapp getNodeDisplayName):
        1. short_name (includes DEFINITION-REF extracted names for ECUC params)
        2. value text for leaf values/references (truncated to 60 chars)
        3. role name (XML element name in parent context - more readable than type tag)
        """
        if self.short_name:
            return self.short_name
        if self.value:
            return self.value
        return self.role

    @property
    def display_value(self) -> str:
        """Value for display in comparison tree Value column.

        For leaf elements: the element's own text value.
        For ECUC params (Object with VALUE child): the VALUE child's text.
        For ECUC reference values (Object with VALUE-REF child): the reference path.
        For references: the reference path.
        """
        # Own value for leaf/reference elements
        if self.value:
            return self.value
        # For object elements, look for a VALUE / VALUE-REF / VALUE-IREF child
        # (covers ECUC numerical/textual params and ECUC reference values).
        for child in self.children:
            if child.tag in ("VALUE", "VALUE-REF", "VALUE-IREF") and child.value:
                return child.value
        return ""

    def find_children_by_type(self, type_name: str) -> list[AutosarElement]:
        """Find direct children matching a type (with inheritance)."""
        return [c for c in self.children if is_type_or_subtype(c.autosar_type, type_name)]

    def find_children_by_tag(self, tag: str) -> list[AutosarElement]:
        """Find direct children matching an XML tag."""
        return [c for c in self.children if c.tag == tag]

    def find_descendant_by_path(self, path: str) -> Optional[AutosarElement]:
        """Navigate to a descendant via a slash-separated property path."""
        parts = path.split("/")
        current = self
        for part in parts:
            found = None
            for child in current.children:
                if child.role == part or child.tag == part or child.short_name == part:
                    found = child
                    break
            if found is None:
                return None
            current = found
        return current

    def get_all_descendants(self) -> list[AutosarElement]:
        """Get all descendants recursively."""
        result = []
        for child in self.children:
            result.append(child)
            result.extend(child.get_all_descendants())
        return result

    def get_references(self) -> list[AutosarElement]:
        """Get all reference-type descendants."""
        return [d for d in self.get_all_descendants() if d.is_reference]


@dataclass
class AutosarFile:
    """Represents a parsed ARXML file."""

    file_path: str
    root: AutosarElement
    schema_version: str = ""
    root_comments: list[str] = field(default_factory=list)  # XML comments above <AUTOSAR>

    # Index for fast lookup
    _path_index: dict[str, AutosarElement] = field(default_factory=dict, repr=False)
    _ref_index: dict[str, list[AutosarElement]] = field(default_factory=dict, repr=False)

    def build_indices(self) -> None:
        """Build lookup indices after parsing."""
        self._path_index.clear()
        self._ref_index.clear()
        self._index_element(self.root)

    def _index_element(self, elem: AutosarElement) -> None:
        path = elem.path
        self._path_index[path] = elem
        if elem.is_reference and elem.reference_path:
            self._ref_index.setdefault(elem.reference_path, []).append(elem)
        for child in elem.children:
            self._index_element(child)

    def resolve_reference(self, ref_path: str) -> Optional[AutosarElement]:
        """Resolve an AUTOSAR reference path to the target element."""
        return self._path_index.get(ref_path)

    def get_element_by_path(self, path: str) -> Optional[AutosarElement]:
        """Get an element by its AUTOSAR path."""
        return self._path_index.get(path)

    def get_references_to(self, target_path: str) -> list[AutosarElement]:
        """Get all reference elements pointing to the given path."""
        return self._ref_index.get(target_path, [])
