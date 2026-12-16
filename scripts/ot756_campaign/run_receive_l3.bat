@echo off
rem Resume the stock OT-756 Melody receive, then send CTL2.MID once.
rem Usage: run_receive_l3.bat [campaign directory, default: current directory]
rem Set OT756_FIRMWARE to the external image. Set OGYGIA_PYTHON to override python.
setlocal DisableDelayedExpansion
for %%I in ("%~dp0..\..") do set "repo=%%~fI"
set "PYTHONPATH=%repo%\src"
if not defined OGYGIA_PYTHON set "OGYGIA_PYTHON=python"
if not defined OT756_FIRMWARE (
    echo Set OT756_FIRMWARE to the external OT-756 firmware image. 1>&2
    exit /b 1
)
for %%I in ("%OT756_FIRMWARE%") do set "OT756_FIRMWARE=%%~fI"
if not exist "%OT756_FIRMWARE%" (
    echo Firmware file not found: "%OT756_FIRMWARE%" 1>&2
    exit /b 1
)
set "campaign=%CD%"
if not "%~1"=="" set "campaign=%~f1"
pushd "%campaign%" || exit /b 1

set "result=1"
if exist "MIDI2_L3" (
    echo MIDI2_L3 already exists. Move it aside before starting a new CTL2.MID run. 1>&2
    goto done
)
if exist "MIDI_L3\finished.ppst" goto second
if not exist "REENABLE.ppst" goto missing_checkpoint
if not exist "REENABLE.json" goto missing_checkpoint
if not exist "MIDI_L3\checkpoint.ppst" goto missing_checkpoint

:resume_first
echo [1/3] Resuming CTL.MID in Melody for up to 900 seconds.
"%OGYGIA_PYTHON%" "%repo%\scripts\audit_ot756_provider_receive.py" provider REENABLE.ppst MIDI_L3 --directory Melody --epoch-policy runtime-default --resume --seconds 900
set "result=%ERRORLEVEL%"
if "%result%"=="2" goto resume_first
if not "%result%"=="0" goto done

:second
set "result=1"
if not exist "MIDI_L3\finished.ppst" goto missing_finished
if not exist "MIDI_L3\finished.json" goto missing_finished
echo [2/3] Sending CTL2.MID to Melody for up to 900 seconds.
"%OGYGIA_PYTHON%" "%repo%\scripts\audit_ot756_provider_receive.py" provider MIDI_L3/finished.ppst MIDI2_L3 --directory Melody --epoch-policy runtime-default --filename CTL2.MID --seconds 900
set "result=%ERRORLEVEL%"
if "%result%"=="2" (
    echo CTL2.MID is incomplete. To continue it, run the second command with --resume.
) else if not "%result%"=="0" goto done
echo [3/3] Showing comparison command help.
"%OGYGIA_PYTHON%" "%repo%\scripts\ot756_campaign\compare_receive.py" --help
if "%result%"=="0" set "result=%ERRORLEVEL%"
goto done

:missing_checkpoint
echo This campaign needs REENABLE.ppst, REENABLE.json and the saved MIDI_L3 checkpoint. 1>&2
goto done

:missing_finished
echo The first receive did not produce both MIDI_L3 finished files. 1>&2

:done
popd
exit /b %result%
