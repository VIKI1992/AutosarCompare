# Add --log Flag with dSPACE Validation on Save

## Context
After saving ARXML files, users want automatic validation using the dSPACE AUTOSAR Compare console tool, with results written to a log file. This should only activate when the GUI is launched with `--log`.

Validation approach: run `dSPACEAutosarCompare.Console.exe <file> <file>` (file against itself). Exit 0 = valid, exit 300 = invalid XML, exit 301 = schema error. All stdout/stderr output captured to log.

## Files to Modify

### 1. `gui/app.py` — Parse `--log` flag
- Check for `--log` in `sys.argv`, remove it before passing to `QApplication` (Qt rejects unknown flags)
- Pass `log_enabled=True/False` to `MainWindow`

```python
def main():
    log_enabled = "--log" in sys.argv
    argv = [a for a in sys.argv if a != "--log"]
    ...
    app = QApplication(argv)
    ...
    window = MainWindow(log_enabled=log_enabled)
```

### 2. `gui/main_window.py` — Run validation after save
- Add `log_enabled` parameter to `MainWindow.__init__`
- After each `write_arxml()` call in `_on_save()`, if `log_enabled`, call `_validate_and_log(path)`
- `_validate_and_log(path)`:
  - Ensure `AutosarCompare/log/` directory exists
  - Run `subprocess.run(["C:\Program Files\dSPACE AUTOSAR Compare 2025-B\Bin\dSPACEAutosarCompare.Console.exe", path, path], capture_output=True, text=True, timeout=30)`
  - Write timestamped log entry to `log/validation_YYYY-MM-DD_HH-MM-SS_<filename>.log`
  - Log contains: timestamp, file path, exit code, full stdout, full stderr
  - Show brief status bar message with result

### 3. No changes needed
- `run_gui.py` — already calls `main()` which reads `sys.argv`
- `run_gui.bat` — already forwards all args via `%*`

## Log File Format
```
AUTOSAR Compare Validation Log
===============================
Timestamp: 2026-04-01 19:30:00
File:      C:\path\to\file.arxml
Validator: dSPACE AUTOSAR Compare 2025-B Console
Exit Code: 0

--- Output ---
<full stdout/stderr from dSPACE console>
```

Log directory: `C:\veh_ctrl_tools\AutosarCompare\log\`
Log filename: `validation_YYYYMMDD_HHMMSS_<arxml_filename>.log`

## Verification
1. Launch without `--log`: save should work as before, no log folder created
2. Launch with `--log`: `run_gui.bat --log`, save a file, check `AutosarCompare/log/` for the validation log
3. Save an intentionally broken ARXML: log should show exit code 300 with error details
