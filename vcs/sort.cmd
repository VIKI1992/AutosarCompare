@ECHO OFF
REM AUTOSAR Compare - Sort ARXML File
REM Usage: sort.cmd <FILE> [OUTPUT]
REM Matches dSPACE DARC.Sort.cmd behavior

SET FILE=%~f1
SET OUTPUT=%2

IF ["%OUTPUT%"]==[""] (
    python -m Scripts.AutosarCompare.cli sort "%FILE%"
) ELSE (
    python -m Scripts.AutosarCompare.cli sort "%FILE%" --output "%OUTPUT%"
)

EXIT /B %ERRORLEVEL%
