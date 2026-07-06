# AUTOSAR Compare - Claude Context

## What This Project Is

A Python tool that replicates the functionality of dSPACE AUTOSAR Compare 2025-B. It provides semantic comparison and merge of AUTOSAR ARXML files via both a PySide6 desktop GUI and a CLI.

## Source of Truth

**Do not infer information. Do not form opinions. The only source of truth is:**
- `C:\Program Files\dSPACE AUTOSAR Compare 2025-B` — the dSPACE installation (schemas, rule sets, UI config, keyboard shortcuts, message resources, VCS scripts)
- `C:\Program Files\dSPACEHelp` / `C:\Program Files\Common Files\dSPACE\Help 2025-B` — dSPACE help documentation

All functionality and workflow decisions must be verified against the dSPACE tool, not assumed.

## Architecture

### Backend (pure Python, no dependencies)

| File | Purpose |
|------|---------|
| `autosar_model.py` | `AutosarElement`, `AutosarFile`, AUTOSAR type hierarchy, `ItemKind` enum |
| `arxml_parser.py` | Parses ARXML → `AutosarFile`. Extracts SHORT-NAME, DEFINITION-REF (for ECUC display names), root comments, schema version. Preserves `\r\n` in text via `&#13;` entities |
| `arxml_writer.py` | Writes `AutosarFile` → ARXML. Preserves original line endings (CRLF/LF detection), enforces ADMIN-DATA before AR-PACKAGES at root, escapes `\r` as `&#13;` |
| `comparator.py` | Two-way semantic comparison. Aligns by SHORT-NAME / DEFINITION-REF / role+index. Produces `ComparisonItem` tree with results: Equal, Different, LeftOrphan, RightOrphan, EqualButDifferenceBelow |
| `merge_engine.py` | Modifies **both** `ComparisonItem` metadata **and** the actual `AutosarFile.root` element tree in-place. 14 actions, 7 CopyKinds. `_apply_to_file_tree()` inserts/replaces elements in the target tree |
| `conditions.py` | Evaluates 26+ rule conditions with 12 side semantics |
| `rule_parser.py` | Parses `.xrs` rule set files (GlobalQueries, MatchRules, DependencyDefinitions, WorkItems) |
| `rule_engine.py` | Executes rule-based merge pipeline |
| `diff_report.py` | Generates DiffReport XML per `DiffReport_1-0-0.xsd` |
| `merge_report.py` | Generates MergeReport XML per `RuleBasedMergeReport_1-0-0.xsd` |
| `cli.py` | CLI with compare/merge/sort commands. Exit codes match dSPACE (0, 100, 101, 201, 300, 700, 701) |

### GUI (PySide6)

| File | Purpose |
|------|---------|
| `gui/main_window.py` | Main window. Toolbar, menus, keyboard shortcuts, file watcher, save logic. `_on_save()` writes `self._left_file`/`self._right_file` directly (merge engine modifies these in-place) |
| `gui/comparison_model.py` | `SideComparisonModel` — 2-column Qt model (Name, Value) per side. Each tree gets its own model so column 0 always has tree decoration. `index_for_item()` for O(depth) sync |
| `gui/comparison_tree.py` | `ComparisonTreeView` + `ComparisonDelegate`. Custom `drawBranches()` paints black triangles. Inline copy arrows on diff rows. Ctrl+scroll zoom |
| `gui/folder_diff_view.py` | Two-column directory comparison. Per-file diff counts. Double-click opens file diff. `stats_changed` signal updates status bar |
| `gui/dialogs/new_session.py` | File picker for left/right ARXML |
| `gui/dialogs/search.py` | Ctrl+F search with F3/Shift+F3 navigation |
| `gui/dialogs/dir_compare.py` | Batch directory comparison dialog |
| `gui/app.py` | QApplication setup, global stylesheet |

## Critical Implementation Details

### Save behavior
The merge engine modifies the target `AutosarFile.root` tree in-place via `_apply_to_file_tree()`. Save writes the target file directly — no reconstruction needed. This preserves original element order (critical for AUTOSAR schema compliance). Only copied elements are added/replaced; the rest of the file is unchanged.

### ADMIN-DATA ordering
The AUTOSAR schema requires ADMIN-DATA before AR-PACKAGES at the root level. `arxml_writer.py` has `_enforce_autosar_root_order()` that moves ADMIN-DATA before AR-PACKAGES if needed. This is the ONLY element reordering applied — all other elements preserve their original file order.

### ECUC display names
ECUC parameter elements (ECUC-NUMERICAL-PARAM-VALUE etc.) lack SHORT-NAME. The parser extracts the last segment of their DEFINITION-REF as `short_name` (e.g., `AdcHwUnitId`). The `has_real_short_name` flag prevents the writer from emitting fake `<SHORT-NAME>` elements for these.

### display_value
`AutosarElement.display_value` looks for a `<VALUE>` child when the element itself has no text. This shows `5` for `BTN9970_ADCRefVolt` instead of blank.

### Text content preservation
- Parser preserves multiline text exactly (no `.strip()` on multiline values)
- Writer escapes `\r` as `&#13;` to prevent XML parser normalization on re-parse
- Writer detects original file line endings (CRLF vs LF) and matches them

### Performance
- `_refresh_after_merge()` uses `layoutChanged` signal (not model reset) to avoid losing expand state
- `_sync_expand/collapse` uses `index_for_item()` which is O(depth) via parent chain walk, not O(n) tree search

## Validation

All changes to the writer or merge engine must be validated by:
1. Roundtrip test: parse → write → re-parse → compare (should be 0 diffs)
2. dSPACE Console validation: `dSPACEAutosarCompare.Console.exe left.arxml output.arxml` (exit 0 = identical, 100 = diffs, 301 = schema error)
3. Test on all 78 files in `C:\br1_front_ecu\BSw\DaVinciWorkSpace\Config\ECUC\`

## How to Run

```bash
# Install
pip install -r requirements.txt

# GUI
python run_gui.py

# CLI
python -m AutosarCompare.cli compare left.arxml right.arxml
python -m AutosarCompare.cli merge left.arxml right.arxml --rules rules.xrs
python -m AutosarCompare.cli sort file.arxml
```

## Known Limitations

- Partial merge save writes the target file directly but new orphan elements are appended at the end of the parent's children list (not inserted at the schema-correct position within siblings). This is valid AUTOSAR but may differ from the source file's element order for those specific new elements.
- The AUTOSAR type hierarchy in `autosar_model.py` covers common types but is not exhaustive. Unknown types fall back to the XML tag name.
- `_enforce_autosar_root_order` only handles ADMIN-DATA vs AR-PACKAGES at the AUTOSAR root. Other schema ordering violations (if they exist in the source file) are not corrected.
