# Experimental OT-715 IRQ-mask transport

This branch preserves the deferred IRQ-mask optimization for later testing. It
is based on `f84c1f5` and retains that revision's reviewed RAM/GUI observer and
filtered LCD tracing changes. The IRQ source and tests were restored unchanged
from the archive saved during the 2026-10-26 review. They are not a validated
realtime playback fix or approved for merging into `main`.

## Implementation

The optional generic native extension transports proved ARM halfword AND-clear
and OR-set stores. The OT adapter recognizes four original vector-page STRH
sites and supplies controller policy. Original guest instructions still execute;
live mask, shadow, status and IRQ/FIQ eligibility are updated at the original
store. Captured event state joins the existing ordered MMIO journal and is
published before later Python observers. Callback boundaries revoke future
permission. Missing exports or unsupported contexts retain ordinary emulation.

No guest clock, hardware deadline, audio rate, decoding, buffering or waveform
processing is changed. Native pointers are excluded from save states and rebound
on restore. The native helper must be rebuilt to exercise this branch: an older
helper will fall back and cannot validate the optimization.

## Known limitations

- A throughput benefit has not been established. The historical V28 capture
  regressed under uncontrolled host load; a paired baseline comparison was not
  completed for that experiment. Repeated `_publish`/`_valid` work and ctypes
  source publication were significant profiling costs. This preservation branch
  does not implement the later proposed proof/publication optimizations.
- The adapter's canonical-method guard does not check replacement of
  `InterruptController._access`. Fix that gap and add an override regression
  before considering a merge. Existing passing cases do not cover it.
- Continuous Yeah, Cow and Cuckoo playback remains unresolved. The reviewed
  mainline's [separate results](observer-performance-review.md) are not evidence
  that this IRQ experiment improves throughput or passes continuity.

## Reproduction

Use an existing compiler and external firmware; neither firmware nor compiled
helpers are committed. Follow the repository README to create the Python
environment and build the native helper and optional LCD observer. For example:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py --zig C:\tools\zig.exe
.\.venv\Scripts\python.exe scripts/build_ot715_lcd_observer.py --zig C:\tools\zig.exe
$env:OT715_FIRMWARE = 'C:\firmware\your-ot715-image.dat'
.\.venv\Scripts\python.exe -m pytest -q tests/test_bit_mask_stores.py tests/test_ot715_irq_mask_writes.py tests/test_ot715_gui_writes.py tests/test_request_latch.py tests/test_native_mmio_fragments.py
```

Preservation validation on 2026-10-26 rebuilt both helpers with the existing
Zig 0.14.1 compiler. The selection above passed **121 tests with zero skips**
using external OT-715 firmware and the branch's matching compiled helpers.
All ten restored source/test files were verified byte-identical to the archive.
There was no full regression or new realtime capture for this branch; the known
guard gap and throughput limitations remain open.

Unset external firmware or unavailable helper exports cause skips, not passes.
Future end-to-end testing should compare this branch with its exact mainline
base, preserve complete CPU/device/LCD/PCM contracts, record host workload, and
capture final WASAPI output for all three reported ringtones plus Bird. Check the
actual window separately. Do not change hardware timing or post-process audio
to conceal starvation.
