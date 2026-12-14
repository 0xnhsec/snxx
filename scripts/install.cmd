@echo off
REM ============================================================================
REM Snxx Agent Installer for Windows (CMD wrapper)
REM ============================================================================
REM Standalone build: this wrapper used to download the upstream installer from
REM NousResearch's site. There is no upstream to download from, so it points at
REM the checkout you already have instead.
REM
REM Usage:
REM   cd <your snxx checkout>
REM   install-snxx.ps1        (or: scripts\install.ps1)
REM ============================================================================

echo.
echo  Snxx is a standalone build - this installer does not download a repository.
echo.
echo  Install from a checkout instead:
echo    1. copy the snxx tree to this machine
echo    2. run scripts\install.ps1 from it (or install-snxx.sh on POSIX)
echo.
exit /b 2
