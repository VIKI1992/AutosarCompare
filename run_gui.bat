@ECHO OFF
REM AUTOSAR Compare - Launch GUI
py "%~dp0run_gui.py" %*
IF %ERRORLEVEL% NEQ 0 (
    ECHO.
    ECHO Failed to launch. Make sure dependencies are installed (run install.bat first).
    PAUSE
)
