# AUTOSAR Compare — Feature Documentation

## Table of Contents

1. [Getting Started](#1-getting-started)
2. [File Diff View](#2-file-diff-view)
3. [Folder Diff View](#3-folder-diff-view)
4. [Tabbed Interface](#4-tabbed-interface)
5. [Inline Copy (Per-Row Arrow Buttons)](#5-inline-copy-per-row-arrow-buttons)
6. [Bulk Copy Operations](#6-bulk-copy-operations)
7. [Skip UUIDs](#7-skip-uuids)
8. [UUID-Only Detection](#8-uuid-only-detection)
9. [Rule-Based Merge](#9-rule-based-merge)
10. [Search](#10-search)
11. [Filters](#11-filters)
12. [Zoom](#12-zoom)
13. [Tree Guide Lines](#13-tree-guide-lines)
14. [Guide Line Highlighting](#14-guide-line-highlighting)
15. [Expand/Collapse Flash Animation](#15-expandcollapse-flash-animation)
16. [Diff Scrollbar Minimap](#16-diff-scrollbar-minimap)
17. [Prefix-Stripping Folder Matching](#17-prefix-stripping-folder-matching)
18. [Folder Diff Inline File Copy](#18-folder-diff-inline-file-copy)
19. [Threaded Folder Comparison](#19-threaded-folder-comparison)
20. [Swap Sides](#20-swap-sides)
21. [Save and File Watcher](#21-save-and-file-watcher)
22. [Diff Report and Merge Report](#22-diff-report-and-merge-report)
23. [Inline Value Editing](#23-inline-value-editing)
24. [ARXML Validation](#24-arxml-validation)
25. [ARXML Sorting](#25-arxml-sorting)
26. [CLI Interface](#26-cli-interface)
27. [JSON-RPC Server](#27-json-rpc-server)
28. [Keyboard Shortcuts Reference](#28-keyboard-shortcuts-reference)

---

## 1. Getting Started

### What it is
AUTOSAR Compare is a tool for semantic comparison and merge of AUTOSAR ARXML configuration files. It provides both a desktop GUI (PySide6) and a command-line interface.

### How to launch

**GUI:**
```bash
python run_gui.py
```
Optionally add `--log` to enable validation logging after each save.

**CLI:**
```bash
python -m AutosarCompare.cli compare left.arxml right.arxml
python -m AutosarCompare.cli merge left.arxml right.arxml --rules rules.xrs
python -m AutosarCompare.cli sort file.arxml
```

### First comparison
1. Launch the GUI. The welcome screen appears.
2. Click **File Diff** in the toolbar (or press Ctrl+Shift+N).
3. In the dialog, browse and select a left ARXML file and a right ARXML file.
4. Click **Compare**. A new tab opens showing the side-by-side comparison tree.

---

## 2. File Diff View

### What it is
The core comparison view. It shows two ARXML files side-by-side as synchronized tree views. Each row represents an AUTOSAR element (package, container, parameter, reference, etc.). Rows are color-coded by comparison result.

### Color coding
| Color | Meaning |
|-------|---------|
| White | Elements are identical on both sides |
| Light red (#FEF2F2) | Elements differ in value or structure |
| Light green (#F0FDF4) | Element exists only on the left side (left orphan) |
| Light blue (#EFF6FF) | Element exists only on the right side (right orphan) |
| Light yellow (#FEFCE8) | Element is identical but has differences in its children |

### Row icons (in the Name column)
| Icon | Meaning |
|------|---------|
| `!=` | Different value |
| `<-` | Left orphan |
| `->` | Right orphan |
| `.` | Equal but difference below |

### Columns
- **Column 0 (Name)**: Tree-decorated column with expand/collapse arrows, result icon, and the element's display name (SHORT-NAME, DEFINITION-REF last segment, or XML tag).
- **Column 1 (Value)**: The element's value. For ECUC parameters this shows the `<VALUE>` child's text (e.g., `65535`, `ACTIVE`). For references it shows the reference path (e.g., `/ActiveEcuC/Pwm/PwmChannelConfigSet/...`).

### Synchronized scrolling
Both trees scroll together vertically. When you scroll one side, the other side scrolls to the same position. Expand and collapse actions are also synchronized: expanding a node on the left automatically expands the corresponding node on the right.

### How to use
1. Open a file diff (File Diff button or Ctrl+Shift+N).
2. Browse the tree to find differences (red/green/blue highlighted rows).
3. Click the expand arrows to drill into nested elements.
4. Use the filter buttons to show only differences, orphans, or equal items.

**Example:** Compare `Front_ECU_Adc_Adc_ecuc.arxml` vs `Rear_ECU_Adc_Adc_ecuc.arxml`. The tree shows all ADC configuration parameters. Red rows indicate parameters with different values between the two ECUs. Green rows show parameters present only in the front ECU configuration; blue rows show parameters only in the rear ECU.

---

## 3. Folder Diff View

### What it is
A directory-level comparison that scans two folders for `.arxml` files, matches them by filename, and shows a summary of which files are different, identical, or unique to one side.

### How to open
Click **Folder Diff** in the toolbar. A new tab labeled "Folder Diff" opens. Browse and select the left and right directories, then click **Compare Directories**.

### File status categories
| Color | Status | Meaning |
|-------|--------|---------|
| Red (bold) | Different | Files have non-UUID semantic differences |
| Yellow | UUID only | Files differ only in UUID attributes |
| Green | Left only | File exists only in the left directory |
| Blue | Right only | File exists only in the right directory |
| Gray | Identical | Files are semantically identical |

### Status details
Each file row shows a count suffix, for example:
```
Front_ECU_Adc_Adc_ecuc.arxml  (3 diffs, 12 UUID diffs, 1 L-orphans)
```
This tells you at a glance how many differences, UUID-only differences, and orphan elements exist inside each file.

### Opening a file comparison
Double-click any non-identical file row to open a detailed file diff in a new tab.

**Example:** Compare `C:\project_A\Config\ECUC` vs `C:\project_B\Config\ECUC`. The folder diff shows 89 files: 72 identical, 12 different, 5 left-only. Double-click a red "Different" file to see the exact element-level differences.

---

## 4. Tabbed Interface

### What it is
The application uses a tabbed layout. Each file comparison opens in its own tab. The folder diff view is also a tab. Multiple comparisons can be open simultaneously.

### Tab behavior
- **Closable**: Each tab has an X button. Closing a tab with unsaved changes prompts to save.
- **Movable**: Tabs can be reordered by dragging.
- **Deduplication**: Double-clicking the same file pair in folder diff focuses the existing tab instead of opening a duplicate.
- **Dirty indicator**: Tabs with unsaved modifications show an asterisk prefix (e.g., `* Adc_ecuc.arxml`).
- **Welcome screen**: When all tabs are closed, the welcome screen appears.

### Context-sensitive toolbar
Toolbar buttons change based on the active tab:
- **Folder diff tab active**: Only File Diff, Folder Diff, and Save buttons are visible.
- **File diff tab active**: All buttons are visible (filters, copy dropdowns, Skip UUIDs, merge, reports, swap, expand/collapse).

### How to use
1. Open a folder diff.
2. Double-click multiple files — each opens in a separate tab.
3. Click tab headers to switch between comparisons.
4. Close tabs when done (X button or close-all on exit).

---

## 5. Inline Copy (Per-Row Arrow Buttons)

### What it is
Small blue arrow buttons on each row that has a difference or orphan. Clicking the arrow copies the element from one side to the other.

### Where the arrows appear
- **Left tree, right edge of Value column**: A blue `>` arrow. Clicking it copies this element's value from right to left (overwrite left with right).
- **Right tree, left edge (against the separator)**: A blue `<` arrow. Clicking it copies from left to right.

### Hover behavior
Only the specific arrow under the cursor highlights (blue background). Moving the mouse away removes the highlight.

### What happens when you click
1. The element value (and all its children if it's an OBJECT) is deep-copied from the source side to the target side.
2. The row's background changes to white (EQUAL) since both sides now match.
3. The dirty flag is set on the target side.
4. The merge counter increments (shown in the toolbar dirty label).

### How to use
1. Find a red (DIFFERENT) row.
2. Hover over the blue arrow on either side.
3. Click the arrow to copy the value in that direction.
4. Press Ctrl+S to save.

**Example:** The parameter `BTN9970_ADCRefVolt` shows value `5` on the left and `3.3` on the right. Click the `>` arrow on the left tree to overwrite the left value with `3.3`. Both sides now show `3.3` and the row turns white.

---

## 6. Bulk Copy Operations

### What it is
Toolbar dropdown buttons that copy multiple elements at once across the entire comparison tree.

### Available operations
| Button | Action |
|--------|--------|
| Copy Left <- All Diffs + Orphans | Copy everything from right to left |
| Copy Left <- All Diffs | Copy only value differences (not orphans) |
| Copy Left <- All Orphans | Copy only orphan elements |
| Copy Right -> All Diffs + Orphans | Copy everything from left to right |
| Copy Right -> All Diffs | Copy only value differences |
| Copy Right -> All Orphans | Copy only orphan elements |

### How it works
1. The tool walks the entire comparison tree.
2. It collects all "leaf" differences (items where no child also matches the filter — to avoid double-copying).
3. Each collected item is deep-copied to the target side.
4. The dirty flag is set and the merge counter incremented.

### How to use
1. Click the dropdown arrow next to "Copy Right ->" to see the submenu.
2. Select "-> All Diffs" to copy only the value differences from left to right.
3. The status bar shows "Copied N items."
4. Press Ctrl+S to save.

---

## 7. Skip UUIDs

### What it is
A checkbox in the toolbar labeled "Skip UUIDs". When checked, bulk copy operations exclude UUID-only differences.

### Why it exists
AUTOSAR elements have UUID attributes that differ between projects but are not functionally significant. When merging configurations, you typically want to copy parameter values but keep UUIDs unchanged.

### How it works
When "Skip UUIDs" is checked and you perform a bulk copy (e.g., "Copy Right -> All Diffs + Orphans"), any item whose `left_property` or `right_property` is `"Uuid"` is filtered out from the copy targets.

### How to use
1. Check the "Skip UUIDs" checkbox in the toolbar.
2. Click "Copy Right -> All Diffs + Orphans".
3. All differences except UUID differences are copied.

---

## 8. UUID-Only Detection

### What it is
In the folder diff view, files that differ only in UUID attributes are categorized separately as "UUID only" (yellow) instead of "Different" (red). This helps you quickly identify files with real configuration differences vs. files that only have harmless UUID changes.

### How it works
After comparing each file pair, the tool counts:
- **Real diffs**: non-UUID DIFFERENT nodes
- **UUID diffs**: DIFFERENT or orphan nodes where the property is "Uuid"
- **Left/right orphans**: non-UUID orphans

If `real_diffs == 0` and `left_orphans == 0` and `right_orphans == 0` but `uuid_diffs > 0`, the file is classified as "UUID only" and shown in yellow.

### How to use
1. Open a folder diff and compare two directories.
2. Yellow rows are "UUID only" — safe to ignore or copy UUIDs if needed.
3. Red rows have real differences that need attention.

---

## 9. Rule-Based Merge

### What it is
An automated merge system that applies predefined rules from `.xrs` rule set files. Rules define conditions (which items to match) and actions (what to do with them: copy, delete, ignore).

### How to use
1. Open a file diff.
2. Click the "Rule-Based Merge" dropdown in the toolbar.
3. Select a ruleset from the list (populated from `AutosarCompare/rulesets/*.xrs`), or click "Load Rule Set..." to browse for a custom file.
4. The merge executes and shows a summary: "Rule-based merge complete. N actions applied. M unsolved differences."
5. Both files are marked as dirty. Press Ctrl+S to save.

### Rule set structure
A rule set (`.xrs` file) contains:
- **GlobalQueries**: Reusable named conditions.
- **MatchRules**: Custom alignment rules for orphan elements.
- **DependencyDefinitions**: Reference dependency patterns.
- **WorkItems**: Queries (conditions to match) + Actions (what to do). Executed sequentially.

### Example
A ruleset might say: "For all orphan elements of type `EcucContainerValue` with role `BswMActionList`, copy them from selected side using Deep copy kind." This automates a merge that would otherwise require manual item-by-item copying.

---

## 10. Search

### What it is
A text search dialog that finds elements in the comparison tree by searching their name and value text.

### How to open
Press **Ctrl+F** or use the keyboard shortcut. A search dialog appears.

### How to use
1. Type the search text (e.g., `ADCRefVolt`).
2. Optionally check "Case sensitive".
3. Click **Find Next** (or press Enter) to jump to the first match.
4. Press **F3** to find the next occurrence, **Shift+F3** for the previous.
5. The search wraps around at the end of the tree.

### What is searched
The search checks all visible (filtered) rows in the left tree. It searches both the Name column and the Value column. The first column/row combination containing the search text is selected and scrolled into view.

---

## 11. Filters

### What it is
Four mutually exclusive toolbar buttons that control which rows are visible in the file diff tree.

### Filter modes
| Button | What's shown | What's hidden |
|--------|-------------|---------------|
| **All** (default) | Everything | Nothing |
| **Diffs** | DIFFERENT, LEFT_ORPHAN, RIGHT_ORPHAN, EQUAL_BUT_DIFFERENCE_BELOW | EQUAL |
| **Orphans** | LEFT_ORPHAN, RIGHT_ORPHAN, EQUAL_BUT_DIFFERENCE_BELOW | EQUAL, DIFFERENT |
| **Same** | EQUAL, EQUAL_BUT_DIFFERENCE_BELOW | DIFFERENT, LEFT_ORPHAN, RIGHT_ORPHAN |

### How it works
A proxy filter model sits between the comparison model and the tree view. Changing the filter mode updates the proxy's accept criteria. Parent rows are shown if any descendant matches the filter (recursive filtering).

### How to use
1. Click **Diffs** to see only the differences.
2. Click **All** to return to the full view.
3. The status bar shows the current filter mode (e.g., "Filter: Diffs only").

---

## 12. Zoom

### What it is
Ctrl+scroll wheel changes the font size in both the file diff view and the folder diff view.

### How to use
1. Hold **Ctrl** and scroll the mouse wheel **up** to increase font size.
2. Hold **Ctrl** and scroll **down** to decrease font size.
3. Range: 8px (minimum) to 28px (maximum).
4. The current zoom level is shown in the status bar (e.g., "Zoom: 13px").

### How it works
The font size change is debounced (50ms timer) and applied via stylesheet. Row heights adjust proportionally (`font_size + 11px`). Both trees in a file diff are synchronized to the same zoom level.

---

## 13. Tree Guide Lines

### What it is
Thin gray vertical and horizontal connector lines in the branch/indent area of the tree. They make the parent-child hierarchy visually clear, especially when many elements are expanded.

### Visual pattern
```
|   AR-PACKAGES
|-- ActiveEcuC
|   |-- ELEMENTS
|   |   |-- Adc
|   |   |   |-- ADMIN-DATA
|   |   |   |   \-- SDGS
|   |   |   \-- CONTAINERS
|   |   |       |-- AdcConfigSet
|   |   |       \-- AdcGeneral
```

- Vertical lines run from parent to last child at each depth level.
- T-junctions (`|-`) at non-last children.
- L-corners (`\-`) at the last child of each group.
- Horizontal ticks connect the vertical line to the expand/collapse triangle.

### Where they appear
- **File diff view**: Both left and right trees.
- **Folder diff view**: The file list tree.

---

## 14. Guide Line Highlighting

### What it is
Clicking on a tree guide line highlights it and its entire subtree, making it easy to see which elements belong to a particular parent.

### How to use
1. Click on a vertical guide line in the branch area. The line turns blue (2px thick) and all rows in that subtree get a subtle blue tint.
2. **Ctrl+click** on another guide line to highlight multiple subtrees simultaneously.
3. Click the same guide line again to deselect it.

### Visual feedback
- Highlighted guide line: blue (#6464F0), 2px width (vs. gray (#C8C8C8), 1px for normal).
- Rows in highlighted subtree: slight blue tint (red-20, green-20, blue+30) over their normal background color.

---

## 15. Expand/Collapse Flash Animation

### What it is
When you expand or collapse a tree node, the affected rows briefly darken and then fade back to their original color over 800ms. This provides clear visual feedback showing exactly which rows were just revealed or hidden.

### How it works
- **Expand**: The expanded node and all its newly visible descendants flash.
- **Collapse**: Only the collapsed node itself flashes (children are now hidden).
- The darkening starts at 60 RGB units below normal and fades linearly to zero over 800ms (20 ticks at 40ms each).

### Where it appears
File diff view only (both left and right trees).

---

## 16. Diff Scrollbar Minimap

### What it is
The vertical scrollbar in both the file diff view and folder diff view shows colored tick marks at positions corresponding to differences and orphans. This provides a bird's-eye overview of where issues are located in the entire file.

### Marker colors
| Color | File diff meaning | Folder diff meaning |
|-------|-------------------|---------------------|
| Red | DIFFERENT element | Different file |
| Green | Left orphan element | Left-only file |
| Blue | Right orphan element | Right-only file |
| Yellow | Equal but difference below | UUID-only file |

### How to use
1. Look at the scrollbar — colored ticks show where differences are.
2. Click on a red tick area to jump to that section of the tree.
3. A cluster of red ticks indicates a region with many differences.

### Scrollbar styling
- Track background: light gray (#E8EAED).
- Handle: dark gray (#5F6368), darkens on hover (#3C4043).
- Width: 18px (wider than standard for better visibility).

---

## 17. Prefix-Stripping Folder Matching

### What it is
When comparing folders from different AUTOSAR projects, config files for the same modules often have different project-specific prefixes (e.g., `Front_ECU_Adc_Adc_ecuc.arxml` vs `Rear_ECU_Adc_Adc_ecuc.arxml`). Without prefix stripping, these would appear as orphans. With prefix stripping, they are correctly matched and compared.

### How to use
1. Open a folder diff.
2. Select left and right directories.
3. Check **"Strip filename prefixes"** in the prefix row.
4. Enter the left prefix (e.g., `Front_ECU_`) and right prefix (e.g., `Rear_ECU_`).
5. Or click **Auto-Detect** to automatically find the common prefix for each directory.
6. Click **Compare Directories**.

### How Auto-Detect works
Scans all `.arxml` filenames in the directory, finds the longest common prefix shared by all files, and truncates to the last underscore boundary. For example, if all files start with `Front_ECU_`, the detected prefix is `Front_ECU_`.

### Display
When prefix stripping is active and filenames differ, the left column shows the left filename and the right column shows the right filename:
```
Left: Front_ECU_Adc_Adc_ecuc.arxml    Right: Rear_ECU_Adc_Adc_ecuc.arxml
```

---

## 18. Folder Diff Inline File Copy

### What it is
In the folder diff view, each file row has inline arrow buttons for copying the file to the other directory. A right-click context menu provides the same options.

### Arrow buttons
- **Left column, right edge**: Blue `>` arrow — copies the left file to the right directory.
- **Right column, left edge**: Blue `<` arrow — copies the right file to the left directory.

### Copy naming dialog
When copying a file and the filenames differ (due to prefix stripping), a dialog appears with three options:
1. **Keep original name**: Copy the file with its source filename as-is.
2. **Adjust to target prefix**: Strip the source prefix and prepend the target prefix (e.g., `Front_ECU_Adc.arxml` becomes `Rear_ECU_Adc.arxml`).
3. **Custom name**: Type any filename.

### Single-row update
After copying, only the affected file row is re-diffed and updated. The entire folder comparison is NOT re-run, so the operation is fast.

### How to use
1. In the folder diff, find a left-only file (green).
2. Click the `>` arrow to copy it to the right directory.
3. If names differ, choose a naming option in the dialog.
4. The row updates to show the new status (e.g., "Identical" if the copy was exact).

---

## 19. Threaded Folder Comparison

### What it is
When comparing large directories (many ARXML files), the comparison runs in a background thread with a progress bar. The UI remains responsive during the comparison.

### How it works
1. Click **Compare Directories**.
2. File matching (pairing files by name or stripped name) happens instantly on the main thread.
3. The actual parsing and comparison of each file pair runs in a background `QThread`.
4. A progress bar shows "Comparing 23/89..." with a **Cancel** button.
5. When the worker finishes, the tree is populated on the main thread.

### Cancel
Click **Cancel** to stop the comparison mid-way. Partial results (files already compared) are displayed.

---

## 20. Swap Sides

### What it is
Swaps the left and right files in a file diff view. What was on the left is now on the right, and vice versa.

### How to use
Press **Ctrl+Shift+S** or click **Swap** in the toolbar. The trees swap, headers update, and the expand state is preserved.

### What it does
- Swaps `left_path <-> right_path` and `left_file <-> right_file`.
- Re-runs the comparison (fast — no re-parsing needed).
- Preserves the expanded/collapsed state by tracking item paths before swap and re-expanding after.
- Swaps dirty flags (`left_dirty <-> right_dirty`).

---

## 21. Save and File Watcher

### Save
Press **Ctrl+S** or click **Save** in the toolbar. Both files are saved if they have unsaved changes (dirty flag set).

### Save As
Use **File > Save As** to save the left file to a new path.

### Validation logging
If the application was started with `--log`, each save triggers ARXML schema validation. Results are written to `AutosarCompare/log/validation_YYYYMMDD_HHMMSS_filename.log`.

### File watcher
The application monitors both open files for external changes. If another program modifies a file while it's open:
1. A dialog appears: "The following file was modified externally: [path]. Do you want to reload?"
2. Click **Yes** to reload both files (warning: unsaved merge changes are lost).
3. Click **No** to keep the current in-memory version.

---

## 22. Diff Report and Merge Report

### Diff Report
Click **Save DiffReport** in the toolbar. Choose an output path. Generates an XML file per `DiffReport_1-0-0.xsd` containing the full comparison tree with all results, element paths, and values.

### Merge Report
Click **Save MergeReport** in the toolbar. Choose an output path. Generates an XML file per `RuleBasedMergeReport_1-0-0.xsd` containing all applied merge actions, alignments, dependencies, and condition traces.

### How to use
1. Perform a comparison (and optionally a merge).
2. Click the respective button.
3. Choose a save location.
4. The XML report is written.

---

## 23. Inline Value Editing

### What it is
Leaf elements (VALUE, REFERENCE, and OBJECT elements with a VALUE child) can be edited by double-clicking their Value column in the file diff tree.

### Status
Currently disabled by default (`_edit_mode = False`). The code is fully implemented and can be enabled by setting `_edit_mode = True` in `SideComparisonModel.__init__`.

### When enabled
- Editable values appear in blue with underline.
- Double-click a value cell to open an inline editor pre-populated with the current value.
- Type a new value and press Enter to confirm, or Escape to cancel.
- **Validation**: For `EcucNumericalParamValue` parents, only numbers (int/float) and booleans (`true`/`false`) are accepted. Other types accept any non-empty string.
- After editing, the row's result updates (EQUAL if both sides now match, DIFFERENT otherwise).
- The dirty flag is set and the merge counter incremented.

---

## 24. ARXML Validation

### What it is
Schema validation of ARXML files against the AUTOSAR XSD schema.

### How it works
1. The validator detects the schema version from `xsi:schemaLocation` in the ARXML root element.
2. Loads the corresponding XSD from the embedded `schemas/autosar/` directory.
3. Validates the entire XML document against the schema.

### When it runs
- Automatically after parsing each file (warnings shown in status bar).
- After saving (if `--log` enabled), results written to log file.

### Exit codes
| Code | Meaning |
|------|---------|
| 0 | Valid |
| 300 | File error (not found, malformed XML, wrong namespace) |
| 301 | Schema validation error |

---

## 25. ARXML Sorting

### What it is
Sorts ARXML elements in a consistent order based on the AUTOSAR schema definition.

### CLI usage
```bash
python -m AutosarCompare.cli sort file.arxml
python -m AutosarCompare.cli sort file.arxml --output sorted.arxml
```

### How it works
- Parses the ARXML file into an element tree.
- Reorders elements according to schema-defined element ordering.
- SHORT-NAME is always written first (per AUTOSAR schema).
- ADMIN-DATA is enforced before AR-PACKAGES at root level.
- Writes the sorted tree back to the file (or to `--output` path).

---

## 26. CLI Interface

### Commands

#### compare
```bash
python -m AutosarCompare.cli compare LEFT.arxml RIGHT.arxml [OPTIONS]
```
Two-way semantic comparison of two ARXML files.

**Options:**
- `--diff-report PATH` — Save a DiffReport XML file.
- `--verbose` — Print detailed comparison info to stdout.

**Exit codes:** 0 (identical), 100 (differences found), 101 (minor differences only), 300 (file not found), 1 (error).

#### merge
```bash
python -m AutosarCompare.cli merge LEFT.arxml RIGHT.arxml --rules RULESET.xrs [OPTIONS]
```
Rule-based merge of two ARXML files.

**Options:**
- `--rules PATH` (required) — Path to `.xrs` rule set file.
- `--save-left` / `--save-right` — Save the respective file after merge.
- `--save-left-as PATH` / `--save-right-as PATH` — Save to custom paths.
- `--diff-report PATH` — Save pre-merge DiffReport.
- `--merge-report PATH` — Save MergeReport.
- `--diff-report-after-merge PATH` — Save post-merge DiffReport.
- `--default-selected-side [left|right]` — Set selected side for rule conditions.

**Exit codes:** 0 (success), 201 (merge failed), 700 (rule file not found), 701 (rule parse error).

#### sort
```bash
python -m AutosarCompare.cli sort FILE.arxml [--output OUTPUT.arxml]
```
Sort ARXML elements by schema order.

**Exit codes:** 0 (success), 300 (file not found), 1 (error).

#### serve
```bash
python -m AutosarCompare.cli serve
```
Start the JSON-RPC 2.0 server on stdin/stdout (used by VS Code extension).

---

## 27. JSON-RPC Server

### What it is
A JSON-RPC 2.0 server that exposes all comparison and merge functionality over stdin/stdout. Used by the VS Code extension for remote operation.

### Available methods
| Method | Description |
|--------|-------------|
| `initialize` | Get version and capabilities |
| `session/create` | Parse two files, run comparison, return tree |
| `session/destroy` | Close a session |
| `session/getTree` | Get subtree for pagination |
| `session/getStats` | Get comparison statistics |
| `session/save` | Save files |
| `session/saveAs` | Save file to custom path |
| `session/swap` | Swap left/right sides |
| `session/reload` | Reload files from disk |
| `element/copy` | Copy single element |
| `element/bulkCopy` | Bulk copy with filter |
| `merge/ruleSet` | Execute rule-based merge |
| `merge/listRuleSets` | List available rulesets |
| `validate` | Validate ARXML file |
| `sort` | Sort ARXML file |
| `folder/compare` | Compare two directories (with prefix stripping) |
| `search` | Search in comparison tree |
| `diffReport/save` | Save DiffReport XML |
| `mergeReport/save` | Save MergeReport XML |

### Capabilities
```json
{
  "compare": true,
  "merge": true,
  "validate": true,
  "sort": true,
  "folderCompare": true,
  "folderComparePrefixStrip": true,
  "ruleBasedMerge": true
}
```

---

## 28. Keyboard Shortcuts Reference

| Shortcut | Action | Context |
|----------|--------|---------|
| Ctrl+Shift+N | New file diff | Global |
| Ctrl+S | Save | File diff tab |
| Ctrl+Shift+S | Swap sides | File diff tab |
| F5 | Reload files | File diff tab |
| Ctrl+F | Open search | File diff tab |
| F3 | Find next | File diff tab |
| Shift+F3 | Find previous | File diff tab |
| Ctrl+N | Navigate to next difference | File diff tab |
| Ctrl+P | Navigate to previous difference | File diff tab |
| Ctrl+Scroll Up | Zoom in (larger font) | Any tree view |
| Ctrl+Scroll Down | Zoom out (smaller font) | Any tree view |
| Alt+F4 | Exit application | Global |
