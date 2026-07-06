@ECHO OFF
REM AUTOSAR Compare - VCS Merge Integration
REM Usage: merge.cmd <LOCAL> <REMOTE> <BASE> <MERGED> [RULESET]
REM Matches dSPACE DARC.VCSMerge.cmd behavior
REM
REM For git mergetool configuration:
REM   git config merge.arxml.driver "Scripts/AutosarCompare/vcs/merge.cmd %%A %%B %%O %%P"

SET SCRIPT_DIR=%~dp0..
SET LOCAL=%~f1
SET REMOTE=%~f2
SET BASE=%~f3
SET MERGED=%~f4
SET RULESET=%5

IF ["%BASE%"]==[""] (
    ECHO [AUTOSAR Compare] Two-way merge: LOCAL vs REMOTE
    python -m Scripts.AutosarCompare.cli compare "%LOCAL%" "%REMOTE%" --diff-report "%MERGED%.diff.xml"
) ELSE (
    ECHO [AUTOSAR Compare] Three-way merge via LOCAL/BASE and REMOTE/BASE comparison

    ECHO [AUTOSAR Compare] Comparing LOCAL vs BASE...
    python -m Scripts.AutosarCompare.cli compare "%LOCAL%" "%BASE%" --diff-report "%MERGED%.local-base.xml"

    ECHO [AUTOSAR Compare] Comparing REMOTE vs BASE...
    python -m Scripts.AutosarCompare.cli compare "%REMOTE%" "%BASE%" --diff-report "%MERGED%.remote-base.xml"

    IF NOT ["%RULESET%"]==[""] (
        ECHO [AUTOSAR Compare] Applying rule-based merge...
        python -m Scripts.AutosarCompare.cli merge "%LOCAL%" "%REMOTE%" --rules "%RULESET%" --merge-report "%MERGED%.merge.xml" --save-left-as "%MERGED%"
    ) ELSE (
        ECHO [AUTOSAR Compare] No rule set specified. Manual merge required.
        ECHO [AUTOSAR Compare] Use: merge.cmd LOCAL REMOTE BASE MERGED ruleset.xrs
    )
)

EXIT /B %ERRORLEVEL%
