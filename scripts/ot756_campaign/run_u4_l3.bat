@echo off
rem Set OT756_FIRMWARE for external firmware.
setlocal DisableDelayedExpansion
set "PYTHONHOME="
set "u4_bootstrap=python"
where py.exe >nul 2>nul && set "u4_bootstrap=py.exe -3.15"
if defined OGYGIA_PYTHON set u4_bootstrap="%OGYGIA_PYTHON%"
set "u4_python="
for /f "usebackq tokens=1,* delims=|" %%I in (`"%u4_bootstrap% -E -s "%~dp0select_u3_python.py" %*"`) do (
    set "u4_python=%%I"
    set "PYTHONPATH=%%J"
)
if not defined u4_python exit /b 1
if not defined PYTHON_JIT set "PYTHON_JIT=1"
"%u4_python%" -u "%~dp0u4_campaign.py" %*
exit /b %ERRORLEVEL%
