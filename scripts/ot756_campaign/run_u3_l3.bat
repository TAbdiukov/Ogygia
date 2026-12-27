@echo off
rem Set OT756_FIRMWARE and OGYGIA_U3_CHECKPOINT for external inputs.
setlocal DisableDelayedExpansion
for %%I in ("%~dp0..\..") do set "repo=%%~fI"
set "PYTHONPATH=%repo%\src;%repo%\scripts;%PYTHONPATH%"
if not defined OGYGIA_PYTHON set "OGYGIA_PYTHON=python"
"%OGYGIA_PYTHON%" -u "%~dp0u3_campaign.py" %*
exit /b %ERRORLEVEL%
