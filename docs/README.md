# Ogygia documentation

Start with the current guide for the component or device below. The project,
shared and device guides use the same sections: status and scope, run and
configuration, controls and host features, validation and limitations, and an
evidence index.

LG W5200 is highly playable; OT-715 is generally playable. OT-756
takes multiple seconds per frame and is primarily for development and
investigation, with [best-effort sound](devices/alcatel-ot756/sound.md).
Its offline ffmpeg anthology exports are separate from in-emulator codec
support: live MP3/AMR decoding is unsupported, and MP4 playback is not confirmed.

- [LG W5200](devices/lg-w5200/README.md): operating controls, configuration, runtime findings and validation.
- [LG W5200 WAP](devices/lg-w5200/wap.md) records the native browser and virtual data bearer evidence.
- [Alcatel OT-715](devices/alcatel-ot715/README.md): boot status, timing, native input/display, peripherals and guarded HLE.
- [Shared Alcatel documentation](shared/alcatel-README.md) includes the [Easy-EU flash-read path](shared/alcatel-easy-eu-read-path-notes.md), application notes, and claimed devices.
- [OT-715 WAP transport findings](devices/alcatel-ot715/wap-transport-findings.md): loopback WML and form delivery, plus the OT-756 comparison.
- [OT-715 WAP startup and public-site validation](devices/alcatel-ot715/wap-startup-validation.md): Optimization Slider profile setup, cold-reboot persistence and headless browser checks.
- Experimental OT-208 support includes the locked image's startup logo and
  unlocked no-SIM Home, native `*#06#`, local TEST SIM Idle/Searching and a
  verified native virtual-shutdown route. See the
  [OT-208 operating guide](devices/alcatel-ot208/README.md) and
  [runtime milestones](devices/alcatel-ot208/runtime-feature-milestones.md).
- Experimental OT-311 bring-up loads the external repair dump or its 7z
  archive, executes native reset and scatter-load, and continues through
  guarded high-window HLE to the first firmware clear frame and the service
  startup flag. Current blockers are the no-SIM or idle screen, the next UI
  and service messages, and one key-to-UI transition. See the
  [OT-311 operating guide](devices/alcatel-ot311/README.md) and
  [runtime milestones](devices/alcatel-ot311/runtime-milestones.md).
- [Alcatel OT-756 operating guide](devices/alcatel-ot756/README.md): firmware identity, launch/settings, controls, storage, diagnostic tools and a topic-based evidence index.
- [OT-756 file, logging and UART quick reference](devices/alcatel-ot756/quick-reference.md) covers WAP uploads, XHTML storage, WMLScript hex readouts, physical OBEX over IrDA, and emulator logging and UART I/O.
- [OT-756 handset upload guide](devices/alcatel-ot756/handset-file-upload.md) covers the WAP receiver, XHTML form and typed file URI.
- [OT-756 compatibility status](devices/alcatel-ot756/OT756_STATUS.md): verified Home and menu routes, language persistence, games, camera and peripheral limits. See the [native boot evidence](devices/alcatel-ot756/status-history.md) and [firmware regression results](devices/alcatel-ot756/validation.md). [Photo](devices/alcatel-ot756/camera.md) and [Video](devices/alcatel-ot756/video-camera.md) cover the operating routes and their protocols.
- [OT-715 knowledge for OT-756 support](devices/alcatel-ot715/ot715-environment-for-ot756.md): environment contracts and porting cautions, with links to native evidence.
- [OT-756-to-OT-715 optimization guide](devices/alcatel-ot715/ot756-to-ot715-optimization-guide.md): existing OT-715 capabilities, worthwhile porting candidates, conditional techniques, scoped measurements and acceptance requirements.
- [OT-715 optimization follow-up](devices/alcatel-ot715/optimization-followup-2026-10-28.md): accepted current-table scalar-rule learning, firmware comparisons and measured rejection of remaining candidates.
- [Shared emulator](shared/README.md): architecture, host preferences, save states, acceleration and packaging.
- [LG implementation status](devices/lg-w5200/implementation-plan.md): supported routes and compatibility boundaries.
- [OT-715 current status](devices/alcatel-ot715/OT715_STATUS.md): supported routes, compatibility policies and open issues.
- [Upcoming changelog](releases/unreleased.md) records changes since v0.4.0.
- [v0.4.0 changelog](releases/v0.4.0.md) covers the changes since v0.2.0.
- [v0.2.0 release notes](releases/v0.2.0.md) and the
  [v0.1.0 release notes](releases/v0.1.0.md) record their builds and validation.

## Documentation ownership

Shared host features, CPU/backend contracts and cross-device vendor-tool
notes belong under `docs/shared/`.
Each device owns its operating instructions, hardware observations,
compatibility policies and validation under `docs/devices/<machine-id>/`.
The [project README](../README.md) provides installation and common operation;
the device guides provide model-specific details. Bundled
[device definitions](../devices/) index implementation and evidence without
replacing the model's source or settings.

## Reading evidence

Current guides describe the implemented defaults and supported scenarios.
Detailed investigations preserve the image, source revision, configuration,
observations and validation scope of their recorded runs. Historical or
superseded behavior is labelled and linked to the replacing evidence; old
failures and test counts are not current compatibility or validation claims.

Keep native firmware observations, inferred hardware contracts and explicit
virtual-board/HLE policy distinct. A successful native menu or audio route
does not prove complete peripheral coverage, original physical timing or exact
acoustic output. Retain unresolved limitations alongside the supporting result.
Report passes, skips, failures, reruns and incomplete runs separately. Set
the matching environment variable to the external firmware input for the
scenario you are validating.

| Device or variant | Firmware input |
| --- | --- |
| LG W5200 | `W5200_FIRMWARE` |
| Alcatel OT-715 | `OT715_FIRMWARE` |
| Alcatel OT-756 | `OT756_FIRMWARE` |
| Alcatel OT-208 locked image | `OT208_FIRMWARE` |
| Alcatel OT-208 ALNL1 unlocked package | `OT208_UNLOCKED_FIRMWARE` |
| Alcatel OT-311 repair dump | `OT311_FIRMWARE` |
| Alcatel OT-311 repair archive | `OT311_ARCHIVE` |

### Running firmware regression

Run from a checkout using the CPython 3.15 development environment. The test
process and its workers use that interpreter. The runner defaults to
`PYTHON_JIT=1` and honors an explicit `PYTHON_JIT=0`.

```powershell
.\.venv\Scripts\python.exe scripts/run_firmware_regression.py
.\.venv\Scripts\python.exe scripts/run_firmware_regression.py C:\firmware --verify-only
```

The optional directory argument replaces the default search of the current
directory's `firmware` folder and `C:\firmware` on Windows. The recursive
search matches the supported test inputs by SHA-256 regardless of
filename. For OT-208 ALNL1, it also verifies the component hashes and the
composed image of a supplied scatter directory. The test process receives
the verified paths. Missing inputs require interactive approval, or
`--allow-missing` for unattended runs. Tests requiring missing firmware
or separately supplied captures and checkpoints report skips.

A present ALNL1 archive or scatter directory that fails to load is shown as
`REJECTED`, with its path and reason below the inventory entry. For example,
reading the `.7z` archive requires `py7zr` in the interpreter running the
script. Use the checkout's `.venv\Scripts\python.exe` as shown above and
install `.[dev]` there using the [quick start](../README.md#quick-start).
Rejection details are also retained in `report.json`.

The default run executes all pytest tests in headless SDL mode. The `[dev]`
dependencies include `pytest-xdist` and `psutil` for automatic worker selection.
The runner uses up to three quarters of the logical CPUs available to the process
and budgets 2 GiB of available RAM per worker, with a minimum of one worker.
An environment without `pytest-xdist` runs serially. Refresh the development
dependencies using the install command in the [quick start](../README.md#quick-start).
Use `--workers N` to override the default or `--workers 1` for a serial run.
To rerun a failed case, pass its exact pytest test ID after `--`.

```powershell
.\.venv\Scripts\python.exe scripts/run_firmware_regression.py C:\firmware --workers 1 -- 'tests/test_ot208_shared_cli.py::test_ctrl_c_during_headless_execution_returns_interrupt_status'
```

The runner prints the elapsed wall-clock time when it finishes and includes
it in `summary.md` in the printed `artifacts/firmware-regression/` run
directory. By default, a single console line updates from 0% during collection
to 100% after all selected tests finish, including failures and skips. Parallel
workers share one suite total. Interrupted or early-stop runs retain their
partial percentage. Use `--no-progress` to hide this display. Detailed pytest
output remains in `console.log`.
`report.json` records the elapsed seconds, firmware hashes, source
revision, command, outcomes, failure phases and traces. `events.jsonl` records
each completed result as it arrives. Each run uses an isolated pytest temporary
directory outside the checkout. `console.log` and `junit.xml` provide the pytest
output and report. Ctrl+C stops the runner with exit status 130 and a partial
report. Use `--output` to select a new report directory.

Some OT-208 scenarios also require external captures or complete save states.
The [OT-208 validation guide](devices/alcatel-ot208/README.md#validation-and-limitations)
and linked evidence describe the inputs for each test. Unset optional inputs
cause skips. An explicitly configured missing or wrong image is a configuration
failure.

New behavior should update its current device guide/status when coverage or
defaults change, its detailed evidence, and any affected shared contract or
bundled definition metadata. Keep firmware, reference inputs and generated
artifacts outside commits; see [artifact layout](shared/artifacts.md).

Keep operating references useful without a session timeline: describe commands,
defaults, supported routes and unresolved limits in the present tense. Put run
chronology, dates, hashes, measurements and test counts in linked evidence
records. Identify historical settings explicitly in reproduction commands;
omitted settings can acquire different defaults. Avoid unqualified "latest",
"today", "next" or promises to run checks later. Record a deferred or cancelled
check as the disposition of a specific checkpoint. Preserve failures and stable
section links when moving evidence into an archive.

## Adding a device

Add a future phone under
`docs/devices/<machine-id>/`, alongside its bundled
`devices/<machine-id>/definition.json`; do not put its findings in another phone's folder.
