# Reset and saved phone data

Without a storage override, LG uses `w5200.nv` in the process working directory.
Use `--nvram PATH` to choose another file. Captures default separately to
`artifacts/devices/lg-w5200/latest`; `--output` does not move the NVRAM file.
Complete [save-state slots](../../shared/save-states.md) are separate from both
phone NVRAM and per-boot diagnostic output.

The built-in and shipped JSON profiles use this model-specific name. To keep
settings from the previous default, rename `phone.nv` to `w5200.nv` or select it
explicitly with `--nvram phone.nv`; existing storage is not moved automatically.

Filename-change validation (2026-10-28): loaded built-in and JSON profiles matched
and selected `w5200.nv`; an explicit `nvram.path=phone.nv` override remained
supported. The configuration, machine-selection and session checks reported
90 passed and 3 skipped. Firmware checks skipped because `W5200_FIRMWARE` was
unset; this validation does not claim an original-firmware run.

Closing the emulator window is a successful host stop (exit code 0). The console
prints a brief closure message and the session output directory. Writable NVRAM
is saved, audio and AT input are closed, and the full `summary.json`, snapshots
and captures remain on disk. Closing the window is a host action. Use the
firmware's End/Power key to run the phone's power-off sequence.

A CPU trap stops guest execution, leaves the last LCD frame visible, and shows
an orange notice. The current boot's snapshot and summary are saved when the
trap occurs. Use **Phone → Reboot phone** or load a saved state to resume
guest execution in the same window. Closing a trapped session reports exit
code 1, as does a headless trap. Budget stops and interrupted runs retain
their diagnostic summaries and exit codes.

**Phone → Reboot phone** runs the loaded image's original bootstrap again in the same window. It keeps the current scale, screen visibility, keyboard arrangement, text-input preference and SIM presence. The shared **NVRAM** menu has **Import…**, **Export…** and **Reset NVRAM**. Writable SIM files, file invalidation, PIN settings and retry counts survive reboot and storage reset because the card is separate from phone NVRAM. Card transaction state and PIN verification restart normally. RAM, timers, pending key/text events, callbacks and AT commands start over. Startup input and AT scripts belong to the initial boot and are not replayed.

Rebooting saves the current writable NOR data before starting the firmware again. `--fresh-nvram` applies to the initial boot. **Reboot phone** reloads the saved state. A run with no NVRAM path, or read-only NVRAM, retains its current in-memory NOR contents across reboot without writing the file.

**Reset NVRAM** opens a confirmation panel. Confirming removes only the configured NVRAM file and immediately starts a fresh phone bootstrap with erased NOR. The firmware may create new saved settings as it initializes; the next normal save writes those new settings. The retired runtime cannot write its old data back. Read-only NVRAM, directories, symbolic links, an unexpected file size and paths aliasing the firmware image are refused with a notice; the existing phone session continues. Initialization of the replacement runtime must succeed before deletion occurs. A declined confirmation changes nothing.

**Export…** saves committed phone bytes and device/configuration metadata to a user-selected portable `.ppnv` bundle. **Import…** validates that bundle, applies its supported device configuration and cold-boots the current phone using its existing local NVRAM location. Exact emulator build identity is not required. See [portable NVRAM](../../shared/nvram.md) for the shared format and compatibility rules.

Successful reboot closes shared AT endpoints and leaves them Off. Pending host bytes, native commands and script commands from the old boot are discarded. Reopen an endpoint through **Interfacing** to use the original firmware parser after boot. Successful save-state loading also closes endpoints. A refused reboot or failed state validation retains the live session and its endpoints. The previous audio device output and WAV are closed. Unicorn's normal Python finalization releases the old CPU and native callback objects after the UI and AT manager have detached. [AT lifecycle](../../shared/at-interfaces.md)

The first boot retains the normal output layout. Later boots use `boot-0002`, `boot-0003`, and so on under the selected output directory, choosing an unused directory when necessary. Each boot retains its own trace, AT transcript, audio and frame captures. `session.json` identifies the current directory and completed boots. The root `summary.json` describes the latest boot and includes `output_directory`; `summary-boot-0001.json` preserves the first boot summary.

Validation in `tests/test_session.py` runs three original-firmware boots with an external `W5200_FIRMWARE` image and isolated NVRAM. It checks original scatterload/vector/GUI/frame milestones after Reset and Delete NVRAM, preservation of the window and live settings, discarded old commands, saved NOR persistence, erased NOR on deletion and collection of both retired CPU engines. Additional checks cover deletion refusal, failed replacement construction, and in-memory/read-only Reset. Development tests never delete the user's saved phone data.
