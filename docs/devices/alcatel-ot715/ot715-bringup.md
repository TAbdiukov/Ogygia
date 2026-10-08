# Alcatel OT-715 bring-up evidence

The external raw image used here is 6,291,456 bytes, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The entire five-document handoff pack was read before implementation. Its
creation prompt is architectural guidance; the user's request and actual binary
execution govern this port. Neither the image nor the reference C is bundled or
compiled. The C is searched for semantics and the raw bytes settle machine state,
addresses, widths and control flow.

## Architecture and boundaries

`phoneemu.cpu` supplies the TI925T ARMv4T backend, ARM7 load correction and banked
CPU state. `phoneemu.memory` supplies bounded RAM/device mappings;
`phoneemu.machine.CoreMachine` preserves architectural access widths across
Unicorn MMIO fragments. `phoneemu.trace` supplies selected JSONL categories.
`phoneemu.display` supplies screen descriptors, pixel decoding and captures.
Existing LG scheduling, host phone controls, NOR, SIM and audio protocols remain
in `w5200` / `w5200.models.lg_w5200`. The new `ot715` package composes the shared
core rather than inheriting LG services or its RTOS ABI.

The command selector recognizes the OT-715 raw vector layout; other inputs
retain the LG default. `--machine alcatel-ot715` explicitly chooses its own
CLI/profile, display window, matrix, controller, timebase and boot observations.
No LG MMIO value or firmware instruction exception is enabled for OT-715.

The reusable additions are host-backed shared memory/aliases, explicit ARM
exception entry and packed grayscale decoding. Ordinary LG memory mapping remains
unchanged. `map_shared` owns the storage lifetime; `map_alias` maps the same
bytes with separate permissions; `unmap` replaces whole regions at a stopped
CPU boundary. Synthetic tests cover alias writes and executable cache invalidation.
Writable executable aliases install an instruction observer before translation
and defer cache invalidation until the guest store has completed. LG mappings
do not enable that observer. [NOR bus integration](ot715-flash-bus.md) describes
the separate OT-only observer that restores temporary command/status bytes.
Physical cache behavior is still unmodeled.

## Reset and mapping observations

| Region | Model | Evidence / confidence |
| --- | --- | --- |
| `03000000..031FFFFF` | initialized writable memory | Provisional initial image view; actual boot overwrites it. STRONG INFERENCE. |
| `03200000..035FFFFF` | canonical code/resource storage | Raw file offsets `200000..5FFFFF`. CONFIRMED executed instruction sites. |
| `03C00000..03FFFFFF` | shared executable alias | Same storage as canonical code, no second copied code image. CONFIRMED reset/continued execution, extent STRONG INFERENCE. |
| `03A00000..03BFFFFF` | separate physical flash array | Original first 2 MiB with optional protected NOR deltas, distinct from writable `030xxxxx`. Linked resource records prove this mapping. STRONG INFERENCE. |
| `00000000..00000FFF` at reset | read-only alias of vector image | Original vector loads `03C005B0`; low vector visibility STRONG INFERENCE. |
| `00000000..0005FFFF` after remap | executable internal RAM | Guest scatterload and heap clear directly establish accessibility. CONFIRMED used extent, not chip capacity. |
| `06000000..0600FFFF` | strict peripheral dispatcher | Only specific device registers or previously shadowed writes can be read. |

The default CPU power-on state is ARM Supervisor with I/F masked, PC zero. This
exposed an existing adapter bug: `emu_start(begin=0, until=0)` executed nothing.
The stop sentinel is now the exclusive 32-bit address-space end, covered by a
synthetic instruction-at-zero regression.

All eight original vectors are `LDR pc,[pc,#0x18]`. Actual reset fetch and handler
entry are observed, followed by original register writes, data copies, stack
initialization, the `AAAAAAAA` fill and `BX 03C008A5`. At Thumb entry the tests
check SVC mode, SP `41520` and all `0x544` fill bytes.

The physical low-remap trigger is UNKNOWN. The provisional model exposes the
ROM alias until the first protected low-memory store, stops, replaces that page
with RAM and retries the identical instruction. A test captures both executions
of `STM` at `03C40C94` and compares every register. Original instructions copy
all `0x4F4` low vector/IRQ/kernel bytes; the host does not perform a scatterload.
The canonical ROM remains unchanged.

The heap clear at `03C3D30A` starts at `41A2C` and writes `0x1E5D4` bytes. Its
raw endpoint literal at file `2485E8` is `5FFC0`; firmware adds `0x40`, proving
an exclusive `60000` bound. The initial smaller mapping exposed this as an
explicit store blocker before being extended.

## Corrections to handoff assumptions

* Raw ARM `03C40D38..50` loads source `5000`, end `03007DB8`, destination
  `03000000`, then executes LDM/STM bursts. Its copy direction is **low RAM to
  `03000000`**, not the handoff's reverse direction. The final burst is rounded
  to 32 bytes. The subsequent separate scatterloader populates low RAM from ROM.
* The fixed graphics address `55430000` is a propagated initial global value.
  Original allocation changes `u32[030DA06C]`, and drawing dereferences that
  pointer. The host follows the live allocation in existing RAM. See
  [display and keypad evidence](ot715-display-input.md).
* The numeric lookup has 25 entries, but scan code uses seven active-low sense
  bits and includes directional chords. A simple hard-coded 5-by-5 keyboard
  would conceal that distinction.
* The full physical flash view begins at `03A00000`, while `030xxxxx` is also
  used as writable runtime memory. Aliasing the flash head to that mutable RAM
  would corrupt resource data during native bootstrap.

## Instrumentation and time

`--trace mmio,poll,irq,timer,exception,execution,task,key,keypad,framebuffer,flash`
selects diagnostics. MMIO breadcrumbs include emulated time, PC, ARM/Thumb,
CPU mode, direction, width, address, value and repetition count. Repeated reads
are sampled at powers of two, reported as possible polls at 4096, and bounded
at 65536 unchanged reads. Unknown initial reads stop with the exact access;
callback ABI zero is discarded when the outer machine raises that stop.
Shadowed writes preserve overlapping byte/halfword/word values and do not imply
transaction completion. Accesses overlapping a routed register but crossing its
boundary trap with their original width and PC; they cannot fall through to
unknown-write shadow storage and bypass the device's width checks.

Physical host key transitions use `key`; matrix drive/sense accesses use `keypad`.

The deterministic timebase advances after bounded CPU slices. Units are explicit
abstract device ticks, **not ARM cycles or a measured handset frequency**.
Reads do not themselves advance time: the original delay routine requires two
consecutive reads of `D000` to agree. Profile quantum and tick ratio are
provisional and independently configurable. Host speed does not redefine a tick.

Task creation observation checks the original context builder before native
enqueue; the later public return supplies its actual handle. Scheduler
observation requires execution at an original task entry after the native
context-install store, with the current TCB matching that store, the entry
matching its saved stack descriptor, and the original task trampoline return
address. A nonzero current-task pointer alone also describes bootstrap/idle
state and is not proof of dispatch. Context-install counts are observations
of the TCB store; the scheduler milestone additionally requires task entry.
[Native scheduler proof](ot715-scheduler-observation.md) explains the ordering
and negative tests.
Display writes, captured frames and recognizable UI are distinct milestones.

## Guarded HLE data boundary

The supplied image has an erased factory-resource tail. Strict mode preserves
that blocker and is selected with `--no-factory-resource-fallback` or a false
`factory_resource_fallback` profile field. OT-715 enables the fallback by default,
providing guarded, typed synthetic data
while the original resource open/getter/consumer instructions continue to run.
The [factory resource evidence](ot715-factory-resources.md) documents the image
and callsite guards, provisional values, unsupported calibration IDs and native
prototype result. This compatibility path is local to OT-715 and leaves the
supplied image unchanged. Virtual factory data is an immutable protected NOR
view; it changes neither physical NOR bytes nor persistent deltas. Subsequent
native filesystem writes persist through the separate bounded flash model.

## Reproduction

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --machine alcatel-ot715 --headless --output artifacts\devices\alcatel-ot715\ot715 --trace bootstrap,mmio,poll,irq,task --max-quanta 10000
.\.venv\Scripts\python.exe scripts\inspect_ot715.py C:\firmware\ot715.dat 0x03C2144E --thumb --size 0x80
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler
```

Tests without the corresponding external firmware skip; skipped checks are not
passes. Firmware dumps, decompiler inputs, IDA files, NVRAM and captures remain
ignored. [Current status](../../../OT715_STATUS.md) records the final reached milestone
and validation result. [IRQ/timers](ot715-interrupts.md), [system state](ot715-system.md)
and [flash](ot715-flash.md) carry device-specific evidence and uncertainty.
[Synchronous serial](ot715-serial.md) records the bounded FIFO and explicit
board-control endpoint HLE reached with optional factory data.
