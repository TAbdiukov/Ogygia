@echo off
rem Set OT756_FIRMWARE and OGYGIA_U3_CHECKPOINT for external inputs.
setlocal DisableDelayedExpansion
set "PYTHONHOME="
set "u3_bootstrap=python"
where py.exe >nul 2>nul && set "u3_bootstrap=py.exe -3.15"
if defined OGYGIA_PYTHON set u3_bootstrap="%OGYGIA_PYTHON%"
set "u3_python="
for /f "usebackq tokens=1,* delims=|" %%I in (`"%u3_bootstrap% -E -s "%~dp0select_u3_python.py" %*"`) do (
    set "u3_python=%%I"
    set "PYTHONPATH=%%J"
)
if not defined u3_python exit /b 1
if not defined PYTHON_JIT set "PYTHON_JIT=1"
"%u3_python%" -u "%~dp0u3_campaign.py" %*
exit /b %ERRORLEVEL%
