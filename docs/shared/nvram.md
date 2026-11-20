# Portable phone NVRAM

LG W5200, Alcatel OT-715 and OT-756 support **Import NVRAM…**,
**Export NVRAM…** and **Reset NVRAM…** in the shared **NVRAM** menu.
These operate on persistent phone storage. They are separate from the
complete CPU/RAM continuations in
[save-state slots](save-states.md).

Unlocked OT-208 supports optional durable NOR and virtual record storage
through `--storage` (alias `--nvram`). Its storage format is device-specific
and the portable `.ppnv` menu actions are unavailable. See
[OT-208 persistent storage](../devices/alcatel-ot208/persistent-storage.md).

## Import and export

**Export NVRAM…** opens a platform save dialog for a `.ppnv` file at a location
you choose. The suggested filename uses the model ID, such as `lg-w5200.ppnv`.
The bundle captures the running phone's committed storage, including
changes not yet saved to its local `.nv` file. A pending program or erase
operation is not completed early and is not exported as a completed change.
Export is also available when local NVRAM is read-only.

**Import NVRAM…** opens a platform file dialog, validates the selected bundle
and restarts the current device through its original firmware bootstrap.
The imported storage becomes the phone's own NVRAM at its existing local
backing location. The import file remains an independent portable copy;
subsequent phone changes are saved locally rather than written into that copy.
The bundle's supported device configuration is applied to the new phone.
Local output/storage paths and host presentation preferences remain those of
the current session.

Import requires the same device and compatible external firmware baseline.
It rejects corrupt payloads, malformed or unsupported metadata, invalid
storage extents and unsupported device configuration before adopting a new
runtime. A failed import leaves the current phone available. Read-only local
NVRAM refuses import and reset.

The bundle does **not** require the exact emulator build that created it.
Compatibility follows the versioned container, device configuration and
storage representation. This permits later compatible emulator builds to
open existing bundles without accepting an unrelated device or firmware
baseline. Firmware remains an external input.

## Reset local storage

**Reset NVRAM…** asks for confirmation, with Cancel initially selected.
Confirming deletes only the configured local NVRAM file and starts a new
firmware bootstrap with fresh phone storage. LG starts with erased NOR.
OT-715 and OT-756 return to their supplied image baseline and retain
the model's initialization and compatibility corrections. The firmware
can create new settings during startup, which are saved as new local NVRAM.
The retired runtime cannot restore the discarded settings.

Resetting phone storage does not erase the separate local SIM's durable
files. Import and reset construct a valid replacement before retiring the
current phone, and successful restart closes existing host serial endpoints.
They do not resume RAM, an application, pending flash transactions or host
input from the previous boot. Keep a portable export if you want to restore
the prior phone settings later.

## Container and metadata

Version 1 uses a ZIP container with `manifest.json` and `nvram.bin`.
The manifest identifies `format: "phoneemu-nvram"`, `version: 1`,
`device_id`, `firmware_sha256`, sanitized device `config`, storage base/size
and encoding, and `payload_sha256`. Alcatel metadata also identifies its
firmware-derived baseline with `baseline_sha256`. The payload checksum
detects corrupt storage data; no executable or pickled host objects are used.

LG's encoding is `raw` NVRAM bytes. The Alcatel encoding is `delta-runs`:
offset/length byte runs relative to the external baseline. Unchanged firmware
bytes are reconstructed from the user's supplied image rather than bundled
in an export. Storage extents and changed runs are checked against the selected
device before application. Metadata does not select an arbitrary local path
or force an emulator build identity.

Existing local `.nv` files continue to use their device's native persistence
format. A portable `.ppnv` is the shared import/export format and includes
the metadata needed to interpret it. NVRAM, portable bundles, firmware and
runtime captures stay outside repository commits.

## Validation and limits

Shared component tests cover container integrity, metadata, device/configuration
validation, storage boundaries and protected paths. Window tests cover the
common actions, file-dialog cancellation/failure and reset confirmation.
Device integration tests use isolated local storage and external firmware
through `W5200_FIRMWARE`, `OT715_FIRMWARE` and `OT756_FIRMWARE`.
An unset firmware input skips its tests; that is not a pass. Native startup
evidence and compatibility policies remain in the relevant
[device guides](../README.md).

### Validation recorded 2026-10-25

The exact staged source was exported into a separate temporary directory to
exclude unrelated local development changes. With all three external firmware
variables set, the following focused run produced **463 passed, 4 skipped**:

```powershell
python -m pytest -q -rs -p no:faulthandler tests/test_nvram.py tests/test_nvram_runtime.py tests/test_window_placement.py tests/test_phone_window.py tests/test_ot715_window.py tests/test_host_actions.py tests/test_startup_ui.py tests/test_emulation_ui.py tests/test_ot715_cli.py tests/test_ot756_sim_host.py tests/test_ot756_text_host.py tests/test_session.py tests/test_ot715_session_reset.py tests/test_emulation_config.py
```

All four skips were existing OT-715 CLI symlink cases: Windows refused symlink
creation with error 1314. No firmware-input checks skipped. This validates
portable committed bytes, applied custom settings, local destination ownership,
immediate import persistence, failed-import preservation, read-only refusal,
fresh native reset/vector execution, and LG custom-size storage replacement.
It does not establish a complete native boot or application acceptance for
every device. The separate [Windows placement probe](shared-host-window.md)
records actual decorated-window bounds using synthetic host display fixtures.

The external images used for this run were:

| Device | SHA-256 |
| --- | --- |
| LG W5200 | `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed` |
| Alcatel OT-715 | `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` |
| Alcatel OT-756 | `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880` |
