@echo off
setlocal DisableDelayedExpansion
set "SRC=%~dp0skills\mapmaker-atlas"
if not defined CODEX_HOME set "CODEX_HOME=%USERPROFILE%\.codex"
set "DST=%CODEX_HOME%\skills\mapmaker-atlas"
if not exist "%SRC%\SKILL.md" goto fail
if not exist "%SRC%\scripts\project_svg.py" goto fail
if exist "%DST%" goto exists
mkdir "%DST%" || goto fail
robocopy "%SRC%" "%DST%" /E /R:1 /W:1 /XJ /NFL /NDL /NJH /NJS /NP
if errorlevel 8 goto fail
if not exist "%DST%\SKILL.md" goto fail
echo Skill installed. Restart Codex and type $mapmaker-atlas
if /I not "%~1"=="--quiet" pause
exit /b 0
:exists
echo Existing mapmaker-atlas kept unchanged. Choose a backup before updating.
if /I not "%~1"=="--quiet" pause
exit /b 2
:fail
echo Install failed. See README.md for manual setup.
if /I not "%~1"=="--quiet" pause
exit /b 1
