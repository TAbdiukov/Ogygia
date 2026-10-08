# Ring-tone cleanup compatibility

The default `mmio.null_ringtone_store=true` policy allows the original
Ring-tone handler to clean up after its observed file-service error. It does
not supply ringtone files or establish ringtone playback. Use **F1 (Menu) →
phone 7 (Fun & Tools) → phone 1 (My Folder) → phone 4 (Ring-tone)**, waiting
for each menu; **F11** is the right softkey used for Back, while F3 cycles
host save-state slots. The failed store described below is the strict-policy
reproduction, and the recorded results belong to the 2026-09-14 checkpoint.

Menu > Fun & Tools (7) > My Folder (1) > Ring-tone (4) reproduced the reported
byte store to `0x0000040C` at Thumb PC `0x011D4168`, including with fresh NVRAM.
The external image and reference C agree on the cleanup order; neither is
included in the emulator or these tests.

## Runtime cause

The native file service returns GUI event `0x3808`, status 5, for request
`0x231B`. The ringtone handler closes its window and requests the original
“List empty” banner. This is the observed error response, not evidence that a
successful file enumeration returned zero records.

The window's `0x2302` destructor calls native free-and-clear at `0x01029F0C`,
clears its owner pointer, then reloads its now-null local pointer and calls
`0x011D4154`. The free wrapper itself writes zero through its pointer-to-pointer
argument at `0x01029F6A`; no HLE return or allocator patch causes the null value.
The helper adds `0x400` and writes its playing flag at offset 12. This explains
R0=R3=0x400 and the failing address. The rest of the helper uses no freed context:
it allocates a four-byte `0x1A67` audio-stop message, sets its source byte to 64,
sends it to task 8, and returns.

## Scope

The helper executes in the loaded firmware at `0x011D4154`, outside the
`0xFFFE0000..0xFFFFFFFF` HLE range. A high-address HLE pointer guard therefore
does not apply; this implements the requested limited W5200 exception instead.

`mmio.null_ringtone_store=true` enables a **TENTATIVE** compatibility exception
for that single expired-context flag write. It checks the exact address, byte
width, zero value, Thumb PC, source/base registers, caller, saved return,
cleared stack local and owner pointer, original owner handler, confirmed RAM
bounds, and the full helper/caller instruction signatures. Addresses rebase
through the runtime image loader. A different call or changed instruction
continues to produce a diagnostic.

The write-only low page permits no guest reads or instruction fetches. The
original native free, error response, message allocation, audio stop and return
continue executing. Calls with live state still write their real RAM flag.
No firmware instructions, LCD buffers, file-service results or saved phone
state are patched. No new global instruction observer is installed.

This policy does **not** establish how the historical handset decoded low bus
writes. It is independent of `mmio.null_text_store`; disabling both leaves the
low page unmapped. To reproduce the original diagnostic, set:

```powershell
.venv/Scripts/python.exe run.py C:\path\firmware.bif --sim --set mmio.null_ringtone_store=false
```

## Validation

The external-image boundary tests cover the exact store, live RAM writes,
changed instructions/context, independent disable controls and rejected reads
and instruction fetches. Run with an external runtime image:

```powershell
$env:W5200_FIRMWARE='C:\path\firmware.bif'
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests/test_ringtone_policy.py tests/test_ringtone_firmware.py
.venv/Scripts/python.exe scripts/validate_ringtone_ui.py $env:W5200_FIRMWARE --output artifacts/devices/lg-w5200/ringtone-ui
.venv/Scripts/python.exe scripts/validate_ringtone_package.py $env:W5200_FIRMWARE --mode release
```

The UI driver posts normal SDL scancodes and waits for original key descriptors,
including the timed banner's temporary input lock. Its optional `--nvram` source
is copied into isolated output storage; the source is preserved. Runtime images,
phone data, logs and framebuffer captures stay outside Git. Firmware-dependent
checks skip without `W5200_FIRMWARE`; skipped checks are not passes.

### Observed results

Validation on 2026-09-14 used the external supplied BIF:

- **139 relevant checks passed, no skips**, including 25 ringtone boundary
  checks, the original menu regression and strict control, existing low-memory
  behavior, audio-start policy and configuration compatibility.
- Normal SDL key events opened Ring-tone twice and returned to Fun & Tools
  twice, with all 16 native press/release callbacks complete. Each tolerated
  store was followed by receipt of the original `0x1A67` message in task 8.
  The original “List empty” banner expired on the firmware timer; the driver
  waited for its key descriptors and My Folder frame before pressing Back.
- A separate run with a copied saved NVRAM file completed the same sequence,
  including both audio-stop receipts. The input NVRAM was not modified.
- Disabling the policy reproduced the exact original `0x40C` diagnostic at
  `0x011D4168` through the same menu path.
- Rebuilt debug and release packages passed the ringtone sequence, all eight
  native key callbacks and all 15 bootstrap/GUI/input milestones. Their
  current-run LCD traces and corresponding raw frames contain the original
  empty-list banner. Both builds also passed the existing physical-key and
  five-command AT baseline checks.

This fixes cleanup after the observed file-service error. It does not add
ringtone files or change that error into a successful file-list response.
