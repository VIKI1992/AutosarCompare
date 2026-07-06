# AutosarCompare Regression Harness Coverage

This matrix maps `FEATURES.md` items to the merge-gate harness implemented under `AutosarCompare/tests`.

## Covered In Merge Gate

| Feature | Coverage |
|---|---|
| File Diff View | `tests/core/test_core_behaviors.py` |
| Folder Diff View | `tests/core/test_folder_matching.py`, `tests/rpc/test_rpc_server.py` |
| Bulk Copy Operations | `tests/core/test_core_behaviors.py`, `tests/rpc/test_rpc_server.py` |
| UUID-Only Detection | `tests/core/test_folder_matching.py`, `tests/rpc/test_rpc_server.py` |
| Rule-Based Merge | `tests/core/test_rule_merge.py`, `tests/cli/test_cli_commands.py`, `tests/rpc/test_rpc_server.py` |
| Search | `tests/core/test_core_behaviors.py`, `tests/rpc/test_rpc_server.py` |
| Prefix-Stripping Folder Matching | `tests/core/test_folder_matching.py`, `tests/rpc/test_rpc_server.py` |
| Swap Sides | `tests/core/test_core_behaviors.py`, `tests/rpc/test_rpc_server.py` |
| Save and File Watcher: Save path only | `tests/core/test_core_behaviors.py`, `tests/rpc/test_rpc_server.py` |
| Diff Report and Merge Report | `tests/core/test_validation_and_reports.py`, `tests/cli/test_cli_commands.py`, `tests/rpc/test_rpc_server.py` |
| ARXML Validation | `tests/core/test_validation_and_reports.py`, `tests/rpc/test_rpc_server.py` |
| ARXML Sorting | `tests/core/test_sorting.py`, `tests/cli/test_cli_commands.py`, `tests/rpc/test_rpc_server.py` |
| CLI Interface | `tests/cli/test_cli_commands.py` |
| JSON-RPC Server | `tests/rpc/test_rpc_server.py` |

## Explicitly Excluded From Merge Gate

| Feature | Reason |
|---|---|
| Tabbed Interface | GUI-only behavior |
| Inline Copy (Per-Row Arrow Buttons) | GUI-only behavior |
| Skip UUIDs | Only documented on the GUI bulk-copy path |
| Filters | GUI-only behavior |
| Zoom | GUI-only behavior |
| Tree Guide Lines | GUI-only behavior |
| Guide Line Highlighting | GUI-only behavior |
| Expand/Collapse Flash Animation | GUI-only behavior |
| Diff Scrollbar Minimap | GUI-only behavior |
| Folder Diff Inline File Copy | GUI-only behavior |
| Threaded Folder Comparison | GUI-only behavior |
| Save and File Watcher: external change prompt | GUI-only behavior |
| Keyboard Shortcuts Reference | GUI-only behavior |
| Inline Value Editing | `FEATURES.md` marks it disabled by default |

## Documented But Not Enforced As Blocking

| Feature | Reason |
|---|---|
| CLI `compare` exit code `101` | `cli.py` exposes `--minor-diffs-name`, but the current CLI path does not populate minor-difference properties, so a blocking end-to-end `101` test would be artificial. Core minor-difference propagation is covered directly in `tests/core/test_core_behaviors.py`. |
