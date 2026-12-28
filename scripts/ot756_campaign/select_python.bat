@echo off
rem Export the selected interpreter and module paths into the caller's setlocal.
set "PYTHONHOME="
set "ogygia_bootstrap=python"
where py.exe >nul 2>nul && set "ogygia_bootstrap=py.exe -3.15"
if defined OGYGIA_PYTHON set ogygia_bootstrap="%OGYGIA_PYTHON%"
set "ogygia_selected_python="
for /f "usebackq tokens=1,* delims=|" %%I in (`"%ogygia_bootstrap% -E -s "%~dp0select_u3_python.py""`) do (
    set "ogygia_selected_python=%%I"
    set "PYTHONPATH=%%J"
)
if not defined ogygia_selected_python exit /b 1
if not defined PYTHON_JIT set "PYTHON_JIT=1"
exit /b 0
