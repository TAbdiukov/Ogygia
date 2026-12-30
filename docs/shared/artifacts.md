# Runtime artifacts

Runtime output is grouped by the implementation that produced it:

| Folder | Contents |
| --- | --- |
| `%LOCALAPPDATA%\ogygia\ot208\latest` | Default OT-208 runtime captures and diagnostics |
| `artifacts/devices/alcatel-ot715/` | OT-715 traces, captures, profiles and device validation |
| `artifacts/devices/alcatel-ot756/` | OT-756 traces, captures, profiles and device validation |
| `artifacts/devices/lg-w5200/` | W5200 traces, captures, profiles and device validation |
| `artifacts/shared/` | Shared components, cross-device tests and package audits |

LG W5200, OT-715 and OT-756 default to
`artifacts/devices/<machine-id>/latest` relative to the working directory.
OT-208 uses the location above, with the user's home directory as the base
when `LOCALAPPDATA` is unset. Use `--output` to retain named runs in separate
directories. Put OT-208 captures outside the external firmware package.

Ogygia stores the OT-208, OT-715 and OT-756 startup preferences in
`%LOCALAPPDATA%\ogygia\<device>\startup-settings.json`. If the new preference file
is absent, Ogygia reads the matching file from `%LOCALAPPDATA%\w5200emu` when it
exists. Saving an optimization selection writes to the Ogygia path.

For example:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --output artifacts/devices/alcatel-ot715/startup-check
.\.venv\Scripts\python.exe run.py C:\firmware\w5200.bif --headless --max-quanta 400 --output artifacts/devices/lg-w5200/boot-check
```

Reports can include summaries, traces, framebuffer captures, synthesized
`audio.wav`, profiles and diagnostic snapshots. Firmware and reference inputs
remain external. Generated artifacts, phone storage, save states and builds
remain outside Git and are excluded from clean packages.

Persistent phone storage and [resumable save states](save-states.md) have
independent settings. Historical traces, summaries and save-state metadata keep
their recorded paths verbatim when captures move. The local migration manifest
under `artifacts/shared/artifact-migration-20261004/` maps old locations to their
canonical locations and records file hashes; no redirect files or alias
folders are created. Moving captures does not change a running emulator's
selected storage. Unlocked OT-208 saves to
`%LOCALAPPDATA%\ogygia\ot208\ot208.nv` independently of `--output`.
Use `--nvram` (alias `--storage` on OT-208) to choose a separate file for a run.
See [OT-208 storage](../devices/alcatel-ot208/persistent-storage.md).

## Crash reports

All four machines write a single, tab-indented UTF-8 JSON file when emulation
stops with an error, including a diagnostic stop that leaves the window open.
Reports go in `crashreports/` beside the packaged executable or in the working
directory for source runs. If that directory is unwritable, Ogygia tries its
user data directory (`%LOCALAPPDATA%\ogygia\crashreports` on Windows). The console
prints the report's filename and location. A new failure after a reboot or
state load gets its own file.

Each report identifies the machine, firmware filename and SHA-256 when loaded,
Ogygia version, host platform and failure phase. It includes the source revision
when available and the launcher SHA-256 for packaged builds. It records the
error and its causes, module and line information, selected launch and effective
runtime settings, named ARM registers, milestones, counters and bounded recent
execution context. MMIO context retains numeric addresses, access widths and
native context when available. Tabs and compact separators keep formatting
overhead small. The file opens directly as plain text.

Review the JSON before sending it to the developer and describe the steps
that led to the error, including whether you loaded a save state or reused
phone storage. Error messages can mention local paths. Reports contain
diagnostic metadata and bounded context. Firmware, storage, save states, raw
memory dumps and full traces stay in their own locations. Normal shutdowns,
work budget stops, requested milestones and Ctrl+C do not generate crash
reports. A forced termination or a native fault that kills the process can
prevent a report from being written.

## Migration validation history, 2026-10-04

The following results belong to the output-folder migration checkpoint; they
are not a new validation of the current tree or its device behavior.

Artifact-default and isolation validation passed 165 focused checks, with seven
unrelated cases deselected. Mixed package reports remain shared while their
per-phone runtime captures belong to the corresponding device folder.
The local migration preserved all 7,788 existing files, verified by SHA-256,
including the release directory's earlier captures and saved phone data.
