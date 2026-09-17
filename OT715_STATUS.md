# OT-715 status

Furthest native boot milestone: **MILESTONE_OS_BOOTSTRAP**.

The supplied image executes its real reset vector, ARM reset handler, low-memory
copies/remap, SVC stack and fill, ARM-to-Thumb transition, then enters original
kernel/platform initialization at `0x03C42338`. No task creation, running
scheduler, boot-delivered timer IRQ, GUI, interactive menu or game is claimed.

## Strict-mode blocker and optional compatibility path

The original resource lookup at `0x03C2145A` requests tag `0x10`. Its physical
linked directory reaches `0x03FFE014`, which is erased in the image; following
its `FFFFFFFF` link faults. The image's entire final 8 KiB is erased. A separate
code resource chain contains offset metadata for tags `10/11/12`, but no matching
payloads were identified; no plausible required `13/17` records were found.
This supports missing board/factory resource data under the observed mapping;
an unmodeled bank/overlay remains an unresolved alternative.

An isolated empty-tail experiment reached the firmware's missing-resource error
`0x10003420`, then its fatal reporter. It did not advance boot and is **not a
production HLE path**. The default strict runtime stops with this precise resource
diagnostic and leaves image bytes unchanged.

`--factory-resource-fallback` explicitly enables an image-specific HLE data
path for the erased factory-resource directory. Original instructions still
open resources and resolve typed pointers/lengths. A separate read-only region
contains only bounded synthetic fields; unknown synthetic IDs stop explicitly.
The supplied image, NOR state and erased calibration header remain unchanged.
The firmware therefore retains its uncalibrated status. See
[factory-resource evidence](docs/ot715-factory-resources.md).

With the fallback enabled, native boot now completes all eight initial opens
(seven synthetic tags and original tag `71`), reads the allowed board fields,
performs three serial write transactions and executes its original timer-based
clock calibration. The fallback also supplies tag `19` with one provisional
baseline clock row, an aligned scalar, one client mapping and default selectors.
Original `03C023D4` initializes the clock globals and `03C02604` takes its own
unchanged-selection path. Unsupported selectors/client indices stop before
cached table access; no successful clock-ratio check is fabricated.

**The next blocker is unsupported structured resource `1A00`**, requested by
the original board/calibration initialization. Its units and usable values
have not been established. The highest named milestone remains OS bootstrap.
See [clock-table evidence](docs/ot715-clock-resources.md).

## Implemented

- Separate `alcatel-ot715` machine/profile, automatic vector-layout detection
  and explicit CLI selection; other images retain the LG default.
- External raw loader, shared executable aliases, physical resource flash view,
  low RAM/remap, actual ARM/Thumb/exception execution.
- 28-source IRQ controller, counted interrupt gate, provisional IRQ/FIQ routing,
  free-running counter and three compare timers.
- Local clock-control halfword with configurable provisional reset value;
  native calibration instructions execute against the timer.
- Finite serial FIFO, delayed transactions and a limited board-control write
  endpoint; unsupported endpoint reads remain diagnostic stops.
- Original low IRQ dispatcher and ARM/Thumb returns validated in controlled
  integration tests; this is separate from normal boot progress.
- Firmware-owned dynamic packed 2-bpp surface capture and independent host window;
  numeric/star/hash keypad matrix, press/release and IRQ2 backend.
- NOR command lifecycle, delayed program/erase, DQ6/DQ7/DQ5 status, explicit
  protection/geometry and atomic sparse NVRAM deltas. Original firmware erase/
  program routines execute in isolated tests. Real settings persistence has not
  been reached.
- Strict unknown-MMIO stops, width/state/time/PC breadcrumbs, polling diagnostics,
  optional execution/task/IRQ/timer/framebuffer/flash traces, headless tests.

## HLE, deviations and unresolved questions

The optional factory-resource path is HLE data, not reconstructed factory values.
The serial board-control endpoint is an HLE sink for identified writes only;
discarded duplex samples are provisional zeros, and no read values are invented.
No replacement bootstrap, scheduler, UI, applications, SIM, modem or audio HLE is
active. The low-remap trigger is a provisional first-write policy. Cold reset
flags, IRQ acknowledgement/routing details, timer scale and keypad IRQ pulses
remain labeled approximations. Time advances in deterministic peripheral ticks,
not measured ARM cycles. LCD optics and final panel transfer are unknown.
Clock-control reset bits and the later sixfold clock-ratio behavior remain
unknown; the calibration currently measures abstract device ticks.
NOR identity, erase geometry and writable partitions are not guessed: the default
profile protects the image and leaves geometry unspecified. Explicit profile
ranges/geometry enable storage experiments. No audio/RTC/modem/SIM service is
currently implemented.

The binary disproved the handoff's cold-copy direction and fixed-framebuffer
assumption. See [bring-up evidence](docs/ot715-bringup.md),
[display/input](docs/ot715-display-input.md), [IRQ/timers](docs/ot715-interrupts.md),
[system state](docs/ot715-system.md), and [NOR/resources](docs/ot715-flash.md).

## Run and next work

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --machine alcatel-ot715 --headless --trace bootstrap,mmio,poll,irq,task --output artifacts\ot715
```

Use `--stop-at MILESTONE_THUMB_BOOTSTRAP` for a successful early milestone run.
Without that stop, the known resource blocker exits diagnostically. Optional
`--config profiles/alcatel-ot715.json`, `--nvram`, `--fresh-nvram` and
`--read-only-nvram` control the independent OT profile and sparse flash state.
Fresh state ignores saved deltas for this run; saving replaces them. Combining
fresh and read-only leaves the saved state file intact. Neither erases the image.

Use `--factory-resource-fallback` to explore beyond the missing directory with
the guarded synthetic board data. Establishing real missing payloads or an
alternative flash-bank mapping remains preferable for hardware fidelity.
The launcher recognizes the established OT-715 vector layout without requiring
`--machine`; detection alone does not enable the factory fallback. Its raw loader
uses the model's fixed memory map instead of LG's first-word address convention.
Next: establish the structured `1A00` device/calibration configuration and its
endpoint responses. Nonzero clock transitions and additional clock clients
also require evidence before expanding the baseline profile.
Observe successful task creation and real scheduling before advancing display/
menu claims. Retain firmware-driven NOR and input paths.

## Validation

The final OT/component run passed **211 tests without skips**, using the external
image. Coverage includes original boot, IRQ and flash routines, clock-resource
initialization, ARM/Thumb exception semantics, aliases, bounded synthetic data,
and unchanged NOR. A separate focused factory/strict-resource run passed all
42 tests; without `OT715_FIRMWARE`, that set reports one pass and 41 skips.

The earlier full integrated suite recorded 1,309 passes, four LG GUI readiness
failures and no skips. All four passed in a subsequent focused run with unchanged
budgets; archived pre-change HEAD also reproduced a readiness timeout. This is
not one clean full-suite pass. See [LG regression evidence](docs/ot715-bringup-regression.md).

Both final debug/release builds pass the packaged runtime self-test, OT reset
through OS bootstrap, the strict directory diagnostic and the fallback's
continuation to `1A00`. Both LG packages pass all 15 baseline milestones and two
key callbacks; their raw framebuffer hashes match the saved pre-change baseline.
