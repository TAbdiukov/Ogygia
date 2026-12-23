@echo off
rem Usage: run_forms_l3.bat seed-or-post-import.ppst campaign-directory [run flags]
rem Set OT756_FIRMWARE to the external TH42V-3EALRU1 image.
rem OGYGIA_PYTHON can point to the checkout's development Python.
setlocal DisableDelayedExpansion
for %%I in ("%~dp0..\..") do set "repo=%%~fI"
set "PYTHONPATH=%repo%\src"
if not defined OGYGIA_PYTHON set "OGYGIA_PYTHON=python"
if not defined OT756_FIRMWARE (
    echo Set OT756_FIRMWARE to the external TH42V-3EALRU1 image. 1>&2
    exit /b 1
)
if "%~2"=="" (
    echo Usage: "%~nx0" seed-or-post-import.ppst campaign-directory [--smoke ^| --prepare-only ^| --optional ^| --case F3] 1>&2
    exit /b 1
)
if not exist "%OT756_FIRMWARE%" (
    echo Firmware file not found: "%OT756_FIRMWARE%" 1>&2
    exit /b 1
)
if not exist "%~f1" (
    echo Checkpoint not found: "%~f1" 1>&2
    exit /b 1
)
set "audit=%repo%\scripts\audit_ot756_openwave_forms.py"
echo [L3 1/2] Verifying fixtures and estimating work without guest execution.
"%OGYGIA_PYTHON%" "%audit%" --plan
if errorlevel 1 exit /b %ERRORLEVEL%
echo [L3 2/2] Starting the forms campaign. Existing output offers a clean restart.
"%OGYGIA_PYTHON%" "%audit%" run --checkpoint "%~f1" --out "%~f2" %3 %4 %5 %6 %7 %8 %9
set "result=%ERRORLEVEL%"
if exist "%~f2\ledger.md" echo Ledger: "%~f2\ledger.md"
exit /b %result%
