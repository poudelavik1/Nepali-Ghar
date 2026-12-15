@echo off
setlocal
title Pull New Updates
cd /d "%~dp0"

where git >nul 2>&1
if errorlevel 1 goto no_git
git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 goto no_repo
git rev-parse --verify "@{upstream}" >nul 2>&1
if errorlevel 1 goto no_upstream
git diff --quiet
if errorlevel 1 goto local_changes
git diff --cached --quiet
if errorlevel 1 goto local_changes

echo Pulling new updates for you...
git fetch
if errorlevel 1 goto failed
git merge --ff-only --no-overwrite-ignore "@{upstream}"
if errorlevel 1 goto failed
echo.
echo Updates are ready. Run install.bat if dependencies have changed.
goto done

:no_git
echo Git is not installed or is not on PATH.
goto failed
:no_repo
echo This folder is not a Git checkout. Download or clone the repository first.
goto failed
:no_upstream
echo This branch has no remote update branch configured.
goto failed
:local_changes
echo Local files have changes. Save or commit them before pulling updates.
goto failed
:failed
echo.
echo Updates could not be applied. Your local changes were left in place.
pause
exit /b 1
:done
pause
exit /b 0
