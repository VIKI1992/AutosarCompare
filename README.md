# AUTOSAR Compare and Merge Tool

Structural comparison and merge tool for AUTOSAR ARXML files. Provides both a desktop GUI and a command-line interface for comparing, merging, and reporting differences between ARXML configurations.

## Quick Start

### GUI

```bash
python Scripts/AutosarCompare/run_gui.py

# With validation logging (writes per-file validation logs to AutosarCompare/log/)
python Scripts/AutosarCompare/run_gui.py --log
```

### CLI

```bash
# Compare two files
python -m Scripts.AutosarCompare.cli compare left.arxml right.arxml --diff-report report.xml

# Rule-based merge
python -m Scripts.AutosarCompare.cli merge left.arxml right.arxml --rules rules.xrs --save-right

# Sort a file for consistent VCS representation
python -m Scripts.AutosarCompare.cli sort file.arxml
```

### Requirements

- Python 3.10+
- PySide6 (for GUI only)
- lxml (for ARXML XSD schema validation)

```bash
pip install -r requirements.txt
```

---

## GUI

### Layout

The GUI has three views, accessible from the toolbar and File menu:

1. **Welcome Screen** -- initial state, prompts to open a session or directory comparison
2. **Folder Diff View** -- two-column directory comparison with per-file diff counts
3. **File Diff View** -- side-by-side tree comparison of two ARXML files

### File Diff View

Two synchronized tree panes (left and right) each showing the Name and Value columns for their respective file. Full file paths are displayed above each pane.

**Row colors:**

| Color | Meaning |
|-------|---------|
| Red (#fef2f2) | Element differs between left and right |
| Green (#f0fdf4) | Element exists only in the left file |
| Blue (#eff6ff) | Element exists only in the right file |
| Yellow (#fefce8) | Element is equal but has differences in children |
| White | Element is identical on both sides |

**Inline copy arrows:** Each diff/orphan row has a clickable arrow button on the right edge of the Name column. In the left pane the arrow points right (copy this element to the right file), in the right pane it points left.

**Expand/collapse triangles** are drawn in the indentation area on both trees. Both trees expand and collapse in sync.

### Folder Diff View

Two-column layout: left column shows files from the left directory, right column from the right. Files are grouped by subdirectory in a tree structure.

Each file shows inline diff statistics (e.g., `Front_ECU_BTN9970.arxml  (42 diffs, 3 L-orphans, 5 R-orphans)`). Double-click a differing file to open it in the File Diff View. Use the "Back to Folder Diff" toolbar button to return.

The folder view refreshes automatically when you save changes from the file view.

### Toolbar

| Group | Buttons |
|-------|---------|
| File | New Session, Folder Diff, Back to Folder Diff, Save |
| Filters | All, Diffs, Orphans, Same |
| Navigation | Prev, Next |
| Merge | Copy Left (dropdown), Copy Right (dropdown) |
| Rule-Based | Merge menu with .xrs files from `rulesets/` |
| Reports | Save DiffReport, Save MergeReport |
| View | Swap, Expand Diffs, Collapse |

Copy Left/Right dropdowns offer:
- All Diffs + Orphans
- All Diffs only
- All Orphans only

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+Shift+N | New Session |
| Ctrl+S | Save |
| Ctrl+N | Next difference |
| Ctrl+P | Previous difference |
| Ctrl+F | Search |
| F3 / Shift+F3 | Find next / Find previous |
| Ctrl+Shift+S | Swap sides |
| F5 | Reload |
| Ctrl+Z / Ctrl+Y | Undo / Redo |
| Ctrl+Scroll | Zoom in/out |

### External File Change Detection

When a file being compared is modified by an external tool, a popup warns the user and offers to reload or keep the current state.

---

## CLI Reference

### compare

```
autosar-compare compare <left> <right> [options]
```

Compare two ARXML files and output a summary. Optionally generate a DiffReport XML.

| Option | Description |
|--------|-------------|
| `--diff-report PATH` | Save DiffReport XML to file |
| `--minor-diffs-name NAME` | Select a minor differences set by name |
| `--diff-config PATH` | Minor differences configuration file |
| `--left-title TITLE` | Display title for left file |
| `--right-title TITLE` | Display title for right file |
| `--binary-comparison` | Use binary comparison mode |
| `-v, --verbose` | Enable verbose logging |

**Exit codes:**

| Code | Meaning |
|------|---------|
| 0 | Files are identical |
| 100 | Differences found |
| 101 | Only minor differences found |
| 300 | File not found |

### merge

```
autosar-compare merge <left> <right> --rules <ruleset.xrs> [options]
```

Compare two files and apply a rule-based automatic merge.

| Option | Description |
|--------|-------------|
| `--rules PATH` | Rule set file (.xrs) -- required |
| `--diff-report PATH` | Save DiffReport XML (before merge) |
| `--merge-report PATH` | Save MergeReport XML |
| `--diff-report-after-merge PATH` | Save DiffReport XML (after merge) |
| `--save-left` | Save left file after merge |
| `--save-right` | Save right file after merge |
| `--save-left-as PATH` | Save left file to new path |
| `--save-right-as PATH` | Save right file to new path |
| `--default-selected-side left\|right` | Default side for merge |

**Exit codes:**

| Code | Meaning |
|------|---------|
| 0 | Merge successful |
| 201 | Merge failed (critical error in rule set) |
| 300 | File not found |
| 700 | Rule file not found |
| 701 | Rule file parse error |

### sort

```
autosar-compare sort <file> [--output PATH]
```

Sort an ARXML file for consistent representation. Elements are sorted by SHORT-NAME, then by DEFINITION-REF, then by tag name. Writes to the input file by default; use `--output` to write to a different path.

---

## Comparison Algorithm

The comparison engine performs a semantic, structural comparison of two ARXML files:

1. **Parse** both files into typed `AutosarElement` trees
2. **Align** elements by split key (SHORT-NAME for Referrable objects, DEFINITION-REF for ECUC parameters, role+index as fallback)
3. **Compare** aligned elements recursively, classifying each as Equal, Different, LeftOrphan, RightOrphan, or EqualButDifferenceBelow
4. **Propagate** results upward (parent is EqualButDifferenceBelow if any child differs)

### Element Display Names

The display name shown in the comparison tree follows this priority:

1. SHORT-NAME (e.g., `Adc`, `ADC_Interrupt_ADC_0_EOC`)
2. Last segment of DEFINITION-REF for ECUC parameters without SHORT-NAME (e.g., `AdcHwUnitId` instead of `ECUC-NUMERICAL-PARAM-VALUE`)
3. Element value text (truncated to 60 characters)
4. Role name (XML element name in parent context)

### Value Display

The Value column shows:

- The element's own text content for leaf elements
- The text of a `<VALUE>` child element for ECUC parameter containers (e.g., `5` for `BTN9970_ADCRefVolt`)
- Empty for structural containers

---

## Merge Operations

### Manual Merge (GUI)

Copy individual elements between sides using inline arrow buttons or toolbar Copy Left/Right. Each copy modifies the target file's element tree in-place. Save writes the modified tree to disk.

### Bulk Merge (GUI)

Use the Copy Left/Right dropdown menus to copy all differences, all diffs only, or all orphans only in one operation.

### Rule-Based Merge (CLI and GUI)

Rule sets are XML files (`.xrs`) following the `RuleSet_1-0-0.xsd` schema. A rule set contains:

- **GlobalQueries** -- reusable named conditions
- **MatchRules** -- custom element alignment rules
  - `DirectMatchRule`: match by type and property values
  - `IndirectMatchRule`: match by reference relationships
- **DependencyDefinitions** -- referential integrity constraints
- **WorkItems** -- sequential merge steps, each with a query (condition) and an action

WorkItems execute in order. Each scans for matching differences and applies its action. `RepeatWhileChanged` WorkItems re-execute until no new matches are found.

### Copy Kinds

| Kind | Behavior |
|------|----------|
| Minimal | Copy only the element itself |
| Deep | Copy element and all descendants |
| DeepOnlyOrphans | Copy element and only orphan descendants |
| DeepOverwrite | Deep copy + delete orphans in target |
| SingleObject | Copy element and non-Referrable descendants |
| SingleObjectOnlyOrphans | SingleObject but only orphans |
| SingleObjectOverwrite | SingleObject + delete orphans in target |

### Condition System

26+ condition types for matching elements in rule queries:

**Boolean:** IsAnyDifference, IsCollection, IsCollectionElement, IsOrphan, IsReferenceProperty, IsResolvedDifference, IsSplittable, IsValueType, IsMinorDifference, IsIndirectDifference, IsOrderedCollection, IsOrderedCollectionElement

**Value:** WithName, WithRole, WithType, WithValue, WithRootComment

**Navigation:** HasChild, HasParent, HasSibling, HasTarget, HasReferenceFromObject, HasReferenceFromProperty, HasReferenceTo, HasDependencyTo, HasDependencyFrom, HasMatch

**Logic:** AND, OR, NOT

**Side semantics:** Each condition can be evaluated on AtLeastOne, AtLeastLeft, AtLeastRight, ExclusiveOne, BothSides, None, and selected/other variants.

---

## Report Formats

### DiffReport XML

Follows `DiffReport_1-0-0.xsd`. Contains the Environment section (file paths, program version) and a hierarchical tree of `Item` elements, each with Kind, Result, and optional LeftName/LeftValue/RightName/RightValue.

### RuleBasedMergeReport XML

Follows `RuleBasedMergeReport_1-0-0.xsd`. Contains:

- **Environment**: file paths, rule set path, program version
- **AppliedItems**: WorkItems that executed, with timing
- **Alignments**: custom alignments from MatchRules
- **Matches**: reference-based matches
- **Dependencies**: dependency relationships
- **Actions**: all merge operations with source, kind, and paths
- **ConditionTraces**: hit counts for each condition (for diagnostics)

---

## VCS Integration

Three scripts in `vcs/` for integration with Git or other version control systems:

### Git External Diff Driver

```bash
# .gitattributes
*.arxml diff=arxml

# .git/config
[diff "arxml"]
    command = Scripts/AutosarCompare/vcs/diff.cmd
```

### Git Merge Driver

```bash
# .gitattributes
*.arxml merge=arxml

# .git/config
[merge "arxml"]
    driver = Scripts/AutosarCompare/vcs/merge.cmd %A %B %O %P
```

### Sort for Consistent Diffs

```bash
# Pre-commit hook: sort ARXML files before committing
Scripts/AutosarCompare/vcs/sort.cmd path/to/file.arxml
```

---

## Schema Validation

All ARXML files are validated against their declared AUTOSAR XSD schema on load (both GUI and CLI). The tool bundles official AUTOSAR XSD schemas for versions 4.0.2 through 00053, extracted from the dSPACE AUTOSAR Compare domain class library.

Validation checks:
- XML well-formedness
- AUTOSAR namespace (`http://autosar.org/schema/r4.0`)
- XSD schema conformance (element structure, ordering, required fields)

Validation warnings are non-blocking -- files with schema issues can still be loaded for comparison and inspection.

### `--log` flag

When the GUI is launched with `--log`, each save operation writes a validation log to `AutosarCompare/log/`:

```
AUTOSAR Compare Validation Log
===============================
Timestamp: 2026-04-02 13:00:00
File:      C:\path\to\file.arxml
Validator: AUTOSAR XSD Schema Validator (AUTOSAR_00049)
Exit Code: 0

--- Output ---
File is valid according to the AUTOSAR_00049 schema: C:\path\to\file.arxml
```

Exit codes: `0` = valid, `300` = file/XML error, `301` = schema validation error.

---

## File Writing

The ARXML writer produces schema-valid output:

- **Schema-guided element ordering** -- child elements are sorted according to the AUTOSAR XSD schema sequence definitions (1,678 complex types supported). This ensures merged/copied elements appear in the correct schema position, not just appended at the end.
- Preserves original line endings (auto-detects CRLF vs LF)
- Escapes carriage returns as `&#13;` in text content to prevent XML parser normalization
- Preserves XML comments above the AUTOSAR root element
- Maintains `standalone="no"` and `xsi:schemaLocation` attributes
- Only elements that were explicitly copied are added; the rest of the file remains unchanged

---

## AUTOSAR Type System

The tool includes a metamodel type hierarchy covering common AUTOSAR 4.x types:

- Base types: Referrable, Identifiable, CollectableElement, PackageableElement, ARElement
- Software components: ApplicationSwComponentType, SensorActuatorSwComponentType, CompositionSwComponentType, etc.
- Data types: ApplicationPrimitiveDataType, ImplementationDataType, RecordDataType, ArrayDataType
- Port interfaces: SenderReceiverInterface, ClientServerInterface
- Ports: PPortPrototype, RPortPrototype, PRPortPrototype
- Constants: ConstantSpecification, ValueSpecification subtypes
- ECUC: EcucModuleConfigurationValues, EcucContainerValue, EcucParameterValue subtypes
- BSW: BswModuleDescription, BswImplementation

The `WithType` condition uses this hierarchy for inheritance-aware type checking.

---

## Included Files

```
Scripts/AutosarCompare/
  __init__.py              # Package init, version
  __main__.py              # python -m entry point
  cli.py                   # CLI with compare/merge/sort commands
  run_gui.py               # GUI launcher script
  autosar_model.py         # AutosarElement, AutosarFile, type hierarchy
  arxml_parser.py          # ARXML file parser
  arxml_writer.py          # ARXML file writer (schema-guided ordering)
  comparator.py            # Two-way comparison engine
  conditions.py            # Condition evaluation (26+ types)
  merge_engine.py          # Merge operations (14 actions, 7 copy kinds)
  rule_parser.py           # .xrs rule set parser
  rule_engine.py           # Rule-based merge execution
  diff_report.py           # DiffReport XML generation
  merge_report.py          # MergeReport XML generation
  validator.py             # ARXML XSD schema validation
  schema_order.py          # XSD child-element ordering extraction
  gui/
    __init__.py
    app.py                 # QApplication entry point
    main_window.py         # Main window, toolbar, menus, shortcuts
    comparison_model.py    # Qt tree model for comparison items
    comparison_tree.py     # Custom tree view with colors and inline copy
    folder_diff_view.py    # Directory comparison view
    dialogs/
      __init__.py
      new_session.py       # File picker dialog
      search.py            # Search dialog
      dir_compare.py       # Directory compare dialog
  vcs/
    diff.cmd               # Git external diff driver
    merge.cmd              # Git merge driver (three-way)
    sort.cmd               # ARXML sort script
  schemas/
    DiffReport_1-0-0.xsd
    RuleBasedMergeReport_1-0-0.xsd
    RuleSet_1-0-0.xsd
    autosar/                 # AUTOSAR XSD schemas (4.0.2 through 00053)
      AUTOSAR_00044.xsd .. AUTOSAR_00053.xsd
      AUTOSAR_4-0-2.xsd .. AUTOSAR_4-3-0.xsd
      xml.xsd
  rulesets/
    MergeFromTargetLink.xrs  # Example rule set
```
