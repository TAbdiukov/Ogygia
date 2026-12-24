@echo off
rem Usage: run_forms_l3.bat seed-or-post-import.ppst campaign-directory [run flags]
rem Set OT756_FIRMWARE to the external TH42V-3EALRU1 image.
rem OGYGIA_PYTHON can point to the checkout's development Python.
setlocal DisableDelayedExpansion
for %%I in ("%~dp0..\..") do set "repo=%%~fI"
set "PYTHONPATH=%repo%\src"
if not defined OGYGIA_PYTHON set "OGYGIA_PYTHON=python"
set "audit=%repo%\scripts\audit_ot756_openwave_forms.py"
"%OGYGIA_PYTHON%" "%audit%" launch %*
set "result=%ERRORLEVEL%"
if exist "%~f2\ledger.md" echo Ledger: "%~f2\ledger.md"
exit /b %result%
