@ECHO OFF
REM AUTOSAR Compare - VCS Diff Integration
REM Usage: diff.cmd <LOCAL> <REMOTE>
REM Matches dSPACE DARC.VCSDiff.cmd behavior

SET SCRIPT_DIR=%~dp0..
SET LOCAL=%~f1
SET REMOTE=%~f2

python -m Scripts.AutosarCompare.cli compare "%LOCAL%" "%REMOTE%" --diff-report "%LOCAL%.diff.xml"

EXIT /B %ERRORLEVEL%
