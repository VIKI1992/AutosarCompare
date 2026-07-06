@ECHO OFF
REM AUTOSAR Compare - Install Dependencies
REM Run this script once before using the tool.

ECHO Installing AUTOSAR Compare dependencies...
pip install -r "%~dp0requirements.txt"
IF %ERRORLEVEL% NEQ 0 (
    ECHO.
    ECHO Installation failed. Make sure Python and pip are on your PATH.
    PAUSE
    EXIT /B 1
)
ECHO.
ECHO Done. Run the tool with:
ECHO   python "%~dp0run_gui.py"
PAUSE
