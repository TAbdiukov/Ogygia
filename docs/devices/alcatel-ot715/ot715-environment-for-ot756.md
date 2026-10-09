# OT-715 environment knowledge for OT-756 support

OT-715 provides a useful starting point for an OT-756 emulator: its original
bootstrap, RTOS, resource manager, UI and storage execute on the shared ARM core,
while guarded high-level emulation (HLE) supplies missing board data and bounded
peripheral responses. Reuse those contracts and investigation methods where
OT-756 instructions establish the same behavior. Firmware addresses, factory
values, memory extents and device wiring need an OT-756 profile of their own.

The OT-715 baseline is repository revision `c37d8b3` (v0.2.0). Its supported
KK188451 raw image is `0x600000` bytes (6 MiB), SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
All addresses and resource IDs below describe that image and current OT-715
implementation. They are search anchors for a port, not established OT-756
addresses. [Current status](../../../OT715_STATUS.md) governs defaults;
the [evidence catalog](EVIDENCE.md) distinguishes later policies from historical
bring-up blockers and measurements.

Addresses, resource IDs, instruction operands and packet/opcode words below
are hexadecimal unless stated otherwise. Sizes, counts, rates and sound-mode
numbers are decimal.

## Reusable implementation boundaries

The shared `phoneemu` package supplies ARM/Thumb execution, banked exception
state, bounded memory and aliases, image parsing, traces, host audio, screen
decoding, a local test SIM, host controls, AT endpoints and save-state containers.
`ot715.machine.OT715Machine` composes these services with its own board, loader,
timers, IRQ controller and compatibility policies. It does not inherit LG's
hardware or RTOS ABI. See [shared architecture](../../shared/architecture.md)
and [machine composition](../../../src/ot715/machine.py).

For OT-756, keep firmware detection, address maps, reset state, HLE guards and
state compatibility model-owned. A new bundled
`devices/<machine-id>/definition.json` must resolve real parser, machine,
profile and state-adapter implementations; metadata alone cannot add support.
Add its own evidence under `docs/devices/<machine-id>/` and include its modules
and contracts in packaging. Extract a common OT component only after both
models establish its contract. [Device extension requirements](../../shared/device-contracts.md#adding-a-device)
describe the registration and configuration boundary.

## Image layout and native bootstrap

OT-715 uses little-endian ARMv4T-compatible execution on Unicorn's TI925T
backend, with ARM7 load corrections. This identifies a working execution
backend, not the handset's silicon or oscillator: ARM7TDMI remains a tentative
silicon hypothesis and absolute CPU frequency is unknown.

| OT-715 region | Meaning and consequence for a port |
| --- | --- |
| `03000000..031FFFFF` | Initial first 2 MiB image view becomes mutable runtime RAM. |
| `03200000..035FFFFF` | Canonical upper 4 MiB of code and resources, at file offsets `200000..5FFFFF`. |
| `03A00000..03FFFFFF` | Physical NOR view of the full image; its first 2 MiB is separate from mutable `030xxxxx` RAM. |
| `03C00000..03FFFFFF` | Executable alias of the canonical upper 4 MiB, sharing storage rather than holding another copy. |
| `00000000..00000FFF` at reset | Read-only vector alias of file offset `200000`. |
| `00000000..0005FFFF` after remap | Executable internal RAM used by native scatterload, vectors, kernel and heap. This is a proved used extent, not proved chip capacity. |
| `06000000..0600FFFF` | Peripheral dispatcher; each device owns its registers and access widths. |

Canonical addresses are `03000000 + file_offset`; upper executable aliases add
`00A00000`. Low copied routines need their own byte match and relocation offset.
Do not apply the alias delta to an arbitrary low PC or turn the first physical
NOR bank into an alias of the mutable image-head RAM.

Reset begins at PC zero in ARM Supervisor mode with IRQ/FIQ masked
(`CPSR=D3`). All eight vector instructions are `E59FF018`
(`LDR pc,[pc,#0x18]`), followed by destinations
`03C005B0, 03C00544, 03C00580, 03C0058C, 03C0054C, 03C0059C, 00000040, 0000046C`.
The launcher checks this whole layout at file offset `200000`; an extension or
first word alone does not select the device. The factory HLE separately checks
the exact image hash. [Layout detection](../../../src/ot715/hardware.py) is
deliberately narrower than generic raw-image loading.

Original reset code performs register writes, stack setup, copies and clears,
then switches to Thumb at `03C008A4` with SP `00041520`. The physical remap
trigger is unknown. OT-715 provisionally replaces the low vector page with RAM
on the first protected low store, stops execution and retries that identical
instruction with unchanged registers. Firmware copies its own `0x4F4` low
vector/IRQ/kernel bytes and clears the heap through exclusive address `60000`.
The host does not scatterload on its behalf.

The raw ARM copy at `03C40D38..03C40D50` goes **from low RAM to `03000000`**,
followed by a separate scatterloader. The decompiler described the reverse.
Treat copied-code byte identity, actual source/destination registers and
exclusive bounds as evidence before transferring any loader assumption.
[Bring-up and mapping evidence](ot715-bringup.md) covers these corrections.

The shared core can deliver native SWI/undefined exceptions and preserve
ARM/Thumb exception return state when enabled by the model, as OT-715 does.
ARM7 unaligned-load corrections have explicit supported forms; the backend
is not a complete silicon conformance model. LG's scoped Thumb `BX PC`
correction is model-specific and provides no evidence for an OT-756 exception.
Recover OT-756 instruction assumptions from its actual interworking code.
[CPU backend contract](../../shared/cpu-backend.md) describes those limits.

## Native RTOS and resource manager

OT-715 has no scheduler HLE. Native context construction, task creation,
message delivery, mutexes, timers and context switches run as firmware.
Observation at `03C432B8` verifies the created TCB and register frame before
enqueue can dispatch it. A first native dispatch requires the TCB installed by
`03C43140` at `000025D4`, the original saved entry, and trampoline return
`03C4311F` at that entry. A nonzero current-TCB pointer or a call to a future
task function does not prove a running scheduler. Task creation can dispatch
before its public call returns a handle. [Scheduler evidence](ot715-scheduler-observation.md)
explains the required ordering.

Resources are linked binary records, not a dictionary of guessed C globals.
The physical directory begins at `03BFC014`; traversal follows `next:u32` at
`+0` and compares `tag:u16` at `+4`. Zero terminates the chain; erased
`FFFFFFFF` does not. Kind `1000` records contain inline field metadata and
payload; kinds `1001` and `1002` split data from compiled metadata. A field ID
such as `130D` selects tag `13`, field `0D`. Preserve native open/close, handle
allocation and reference counting as well as pointer and length lookup.
[Directory inspection](../../../src/ot715/resources.py) and
[factory implementation](../../../src/ot715/factory_resources.py) are the
starting points for recovering the ABI.

Useful OT-715 lookup anchors are traversal `03C2144E`, pointer getter
`03C215BC`, length getter `03C21620`, and handle table `0308432C`. Copied wrapper
`000226B2` gets a pointer, adds the requested offset and runs native memcpy.
The handle table has 50 native 16-byte descriptors containing tag, base,
metadata pointer and reference/lifecycle bytes; a numeric handle alone does
not establish ownership.
Find the corresponding OT-756 routines from instructions and call frames;
matching a tag number alone does not establish a matching schema.

## Missing factory data and current HLE design

The supported OT-715 dump has an erased final 8 KiB containing missing board
resources and calibration data. Current compatibility supplies an immutable
protected NOR ARRAY overlay: a 20-byte header at `03FFE000` and a 5,720-byte
directory beginning at `03FFE014`. Its `AA55`, length and complemented 16-bit
byte sum pass original checksum routine `03C1C390`. Native code sets its own
calibration-valid state. The overlay leaves the supplied image, physical NOR
bytes and persisted deltas unchanged.

The existing incoming link reaches this virtual tail, whose last record joins
the original compiled chain at `03C00A14`. Native traversal, descriptor
allocation, getters and copies execute. Getter/length observers validate
synthetic fields and contexts; they do not replace successful return values.
The historical separate `04000000` factory region and per-lookup redirections
have been retired. QUERY, AUTOSELECT and busy responses still come from the
physical flash bus. Guest writes or execution in the virtual tail reject.
[Current factory policy](ot715-factory-resources.md) describes the complete layout.

Construction requires the exact hash and size, missing tags, known incoming
link, erased header/tail, compiled index structures and unchanged live mapped
copies. Erased-looking bytes alone are insufficient to enable the fallback.

For a port, determine whether the OT-756 input actually lacks these records.
Use existing native data when present. Construct synthetic records only with
proved widths, offsets, metadata and consumers, and keep supplied values
explicitly virtual. A zero can disable an optional path, create an invalid
capacity, break a clock test or skip allocation later needed for teardown.
Unmodeled fields reject before pointer and length lookup; reserved zero storage
does not authorize consumption. Copy-only opaque fields remain protected even
after firmware caches them in RAM.

| Factory area | OT-715 knowledge useful during OT-756 bring-up |
| --- | --- |
| `10`, `11`, `12` | Split data uses original kind-`1002` metadata with 17/112/13 fields. Analog thresholds, filtering and feature masks need their actual native consumers. |
| `13` | Board policy includes power source `1301/1302`, output configuration, SIM/display timers, startup key `130D`, stream initialization, UART baud selectors and controller flags. These are typed fields with different scopes. |
| `14` | `1401` supplies an invalid 64-byte block so original checksum-failure/default code runs; it does not supply recovered DSP calibration. |
| `17` | Sound fields distinguish voice modes, SEQ/key modes `10/11`, VOX mode `12`, IAL mode `25`, tuning, gain and options. Unsupported modes and columns remain guarded. |
| `19` | Two 22-byte clock rows and guarded client mappings let original clock selection and calibration run. |
| `1A` | `1A00` is a bounded 24-byte virtual panel profile; it does not identify OT-756's display. |
| `20`, `21`, `22` | Virtual RF data for `20/21` joins original `22` payload and metadata; native resource ownership and teardown remain necessary even offline. |
| `30` | The task initializer copies 49 fields. Positive timers and valid capacities matter: `301F=4` is the minimum for four entries; `3027=1` selects an existing compiled row. `3030` is copy-only, with later cached consumption blocked. |
| `31`, `33` | Existing native records are reused. Tag `31` at `03C00A14` contains six bytes `20 20 20 31 30 33`; copying offset 3, length 2 gives cached halfword `3031`, with separately proved packing semantics. |

Do not duplicate the whole field table as OT-756 defaults. The detailed
[factory list](ot715-factory-resources.md), [task schema](ot715-task-resources.md),
[original tag31](ot715-original-tag31.md) and
[RF profile](ot715-virtual-radio-profile.md) explain native bounds and which
values remain provisional.

## Startup source and readiness

The default virtual board represents a power-key start. This requires three
independent native inputs: source latch bit `0010` at `0600080C` (or retained
`03000580`), capability `1301=01`, and the actual matrix contact named by
`130D=19` (drive 4, sense 0). Missing any prerequisite rejects that source.
Reset-cause register `06000818` is separate; its default bit 0 selects cold
initialization and discards retained boot state through original code.

Automatic startup holds the contact through the later UI check, then releases
it only at the guarded native acceptance branch `03DB4C92`. Releasing at an
early bootstrap milestone previously caused a legitimate native shutdown.
The adapter supplies a physical contact and latch, not a final startup flag
or successful function return. Strict factory mode disables this convenience.
[Power-key evidence](ot715-startup-power.md) documents the native conditions.

Startup illustration completion and initialized Home fields are distinct from
visible, interactive Home. Native provider readiness includes mask `030E4458`;
the cold SIM/file-cache terminal chain publishes bit `08`, allowing consumers
requiring `(mask & 7C)==7C` to proceed. Historical captures showed that late
native readiness, NOR work and CPU pacing could all affect startup. Do not
force a provider reply or readiness bit to shorten a waiting screen.
[Readiness investigation](ot715-startup-readiness.md) preserves that dependency,
with its old timings explicitly historical.

## Interrupts and time domains

Interrupt entry uses real banked LR/SPSR and native vectors. Peripheral causes
survive masking and are acknowledged by their own protocols. Pending reads do
not clear all sources, and the host does not call firmware handlers directly.

Arbitrating only at CPU slice ends can miss an eligible interrupt forever:
native idle code releases the counted gate, loops and reacquires it in one
slice. OT-715's `IRQBoundary` stops an eligible outermost release before bus
mutation, replays exactly the original load, verifies the committed decrement
and result, then delivers the exception before another instruction or time
advance. OT-756 needs its own proved release sites. A pending FIQ masked by
`CPSR.F` must also leave an eligible IRQ deliverable.

| OT-715 interface | Native use and current model behavior to check on OT-756 |
| --- | --- |
| `06002800 + 4*n` | 28 source configuration halfwords; bit `20` routes to FIQ in the current model. |
| `06002890/94`, `06002898/9C` | Write-one mask clear and set, low/high halves. |
| `060028A8/AC` | Non-destructive unmasked IRQ pending halves; FIQ is routed separately. |
| `060028C8/C0/C4` | Counted inhibit increment, decrement with remaining-depth result, and peek. It is not a boolean gate. |
| `060028B8` | Halfword `2` asserts software source 19; zero deasserts it. Native queued work depends on this connection. |
| `06009000/06009100/06009200` | Timer0/1/2, sources 21/22/23; enabled down-counters and independent A/B comparators. |
| `0600D000/4/8` | Stable low/middle/high free-counter limbs. Original double-read loops require unchanged values until time explicitly advances. |
| `06004008/0C/10`, `06006010..20` | Frame control/status plus separate 18-bit action and 25-bit software countdowns; native callbacks and deferred work depend on their ownership. |

The frame source and software source 19 are different layers: a frame/countdown
handler can enqueue native work, then assert the deferred-work interrupt.
Preserve status snapshot and acknowledgement order, including arrivals during
an active handler and cancellation/replacement of a countdown. See
[IRQ/timers](ot715-interrupts.md), [frame timer](ot715-frame-timer.md),
[action timer](ot715-action-timer.md) and
[elapsed frame boundary](ot715-elapsed-frame-boundary.md).

Native register accesses and software use establish these contracts;
electrical reset values, gate saturation and comparator timing still include
provisional board policy. Preserve that distinction when comparing OT-756.

Current source-0 handling consumes represented causes at the original initial
status read `63F8`; the final drain read `640C` returns empty while retaining
new arrivals for a later dispatch. Consuming on every read loses wakeups because
the native worker dispatches from its first snapshot. Action-countdown high-word
commit cancels an unread cause belonging to the disabled or replaced action;
software-countdown reprogramming retains unread expiry. These intentionally
different policies supersede older action-rearm notes. `4008.bit0` requests or
stops command service and is not the frame-enable bit.

Keep requested CPU work, completed instructions, board time and host wall time
separate. Current OT-715 defaults are quantum `1000`, `cpu_work_scale="1/2"`,
`cpu_slice_divisor=1`, `free_counter_ratio="6144/325"`, and
`timer0_board_clock=true`. Low/high selector phases request 500/3,000
instructions. These are compatibility allowances, not MHz or cycle counts.

Original clock calibration measures Timer1 across a copied 500-iteration loop,
stores the difference at `030808E4`, then requires a later measurement times
six to match within eight. Virtual clock rows select `0000/0010`; selector
`10` supplies sixfold work per phase. The ratio is supported by native
comparisons; the encoding and absolute frequency remain provisional. Timer1
calibration and Timer2 retain work-domain policies while Timer0 uses board time.
The firmware's 13 MHz IAL tone literal is not evidence of a 13 MHz ARM clock.
[Clock rows](ot715-clock-resources.md) and [virtual time](ot715-virtual-clock.md)
describe these distinctions.

Auto timing is deterministic headlessly and elapsed in a window. Elapsed
catch-up is bounded by available CPU opportunities; proved waits and CPU sleep
allow independent devices to progress. Advancing devices freely while native
idle code cannot run previously starved input admission. Historical scale-1
results and host seconds must not become OT-756 clock calibration.

## NOR and persistent phone storage

Native OT-715 NOR commands use aligned halfword stores with a command page
aligned down to 4 KiB. Unlock offsets are `AAA` and **`554`**, unlike LG's
`555`. Program is `AA,55,A0,data`; erase is `AA,55,80,AA,55,30`; block unlock
is `AA,55,60,D0`. Program data `F0/FF` remains data when the state machine is
in its data phase. Erase polls DQ7/DQ5; program polls DQ6 toggling and DQ5.
Complete responses must follow the submitted operation and its status loop.

The original filesystem descriptor and formatter establish fifteen 64 KiB
blocks, writable only in `[03A00000,03AF0000)`. This does not prove sector
geometry across the entire NOR. Physical `03AF0000` begins protected resources;
code and the factory tail are protected too. Only completed program/erase bytes
persist, and reset discards unfinished work. The current default retains a
bounded busy-read fallback; `nor_deadline_clock=true` is an uncalibrated,
non-default experiment. [NOR evidence](ot715-flash.md) and
[mapped bus restoration](ot715-flash-bus.md) cover the transaction boundary.

Unicorn's mapped-memory write callback cannot cancel a store. `FlashBus`
therefore restores command/status bytes from committed NOR across mapped
views before subsequent execution, including executable aliases. Treat this
ordering as part of bus correctness, not just display or persistence cleanup.

Two exceptions are especially easy to overgeneralize during a port:

- The copied NOR helper uses four odd Thumb `LDRH` sites but consumes only their
  low bytes. OT-715 assists those exact sites under image, code, stack, mode and
  RAM-extent guards. Generic ARMv4T odd halfword behavior remains unsupported.
  [Packed flash bytes](ot715-packed-flash-bytes.md) includes main-RAM and
  internal-RAM sources reached by fresh versus saved-NOR boots.
- Native initialization attempts ordinary memset over already-zero resource
  fields `5102/5103`. A guarded ARRAY-mode no-change policy preserves only those
  exact fields and contexts, allowing native comparison to skip programming.
  It does not turn protected resources into RAM or permit arbitrary NOR writes.
  [Resource zero-clear probe](ot715-resource-probe.md) defines the exception.

Cold restart with naturally saved NOR is a separate scenario from fresh image
storage: it has exposed valid internal-stack source buffers missed by fresh
boot. `--fresh-nvram` restores the supplied image baseline. Read-only storage
also rejects guest program/erase, so a fresh native filesystem needs writable
NOR. English language persistence has been proved through native setters,
delayed writes and a new process loading only NOR deltas. Other settings need
their own proof. [Persistence evidence](ot715-native-settings-persistence.md)
keeps complete save states separate from phone storage.

Native settings APIs `03C127C6` (read) and `03C12968` (update) take record ID in
R0, buffer in R1 and length in R2. These IDs are filesystem records, not factory
resource IDs or NOR offsets. Update success can mean RAM queue admission before
durable commit. In the Language route, OK changes the view; leaving with C
applies records `622B=01` and `6205=04`. Require native queue retirement and
completed NOR before checking a separate cold reader.

The native QUERY path also feeds identity generation. OT-715's virtual flash
query personality and packed identity are explicit policy, not recovered chip
IDs or CFI geometry; AUTOSELECT remains unconfigured. Retain native byte order
and conversion rather than using a displayed identity as evidence of hardware.
[Flash identity evidence](ot715-flash.md) and [IMEI packing](ot715-imei.md)
describe the scoped endpoint.

## Display and physical input

The OT-715 display is a native grayscale surface plus LCD write bus. Follow the
live allocations rather than the decompiler's fixed `55430000`. Candidate
surface pointer `030DA06C` describes a 160 by 104 observation buffer; the
separate main GUI pointer is at descriptor `03093078+0`, validated against
handle `030AB090` and owner `030931D4`. Use the corresponding decoder for each.
The selected main panel is 100 by 150 pixels; its native GUI uses 3,800 bytes
of vertical eight-pixel halfwords with two hidden rows.

Controller command/data ports are `02800000` and `02880000`; byte pairs form
high-byte-first halfwords and architectural halfword stores retain their widths.
A recognizable RAM surface, native LCD traffic and visible Home are separate
observations. OT-756 needs its own dimensions, pixel packing, allocation rules
and controller protocol.

Keypad sense `06000820`, drive `06000824` and event status `06004014` feed
IRQ2. The native numeric table has 25 entries, but scanning uses seven
active-low sense bits and directional chords. Host presses/releases change
contacts; firmware decides regular press, release, repeat and held-C shutdown.
[Display/input](ot715-display-input.md), [special keys](ot715-special-keys.md)
and [UI translation](ot715-ui-keys.md) provide the recovered path.

Native release publication and IRQ acknowledgement can precede UI consumption.
The milestone runner waits for the correct release producer's committed return
and UI event `1682`. It also checks the native burst guard: count `030800A2`
must be at most four, or current idle epoch `03084DF0` must differ from saved
epoch `030800A0`. A sixth contact in one epoch can return normally without
publishing a regular press; holding that rejected contact is not proof of later
admission. Fixed host delays and writes that clear these counters obscure the
actual dependency. [Native validation](ot715-milestone-validation.md) explains
the committed-return and readiness checks.

Optional direct typing uses guarded original editor/glyph routines, while
physical digits and navigation use matrix contacts. Host screen rotation
changes presentation and directional bindings without changing firmware
pixels or captures. Those host mechanisms can be shared; editor addresses,
glyph support and physical key maps need OT-756 evidence.
[Typing](ot715-direct-typing.md) and [shared window](../../shared/shared-host-window.md)
describe the boundaries.

## Peripheral services and audio

The offline DSP is a bounded command/mailbox endpoint, not a DSP ISA emulator.
Accept only a proved command structure and ownership context; deliver its
response and IRQ at the native completion boundary. Unknown packet classes,
changed reservations, malformed rings and unproved callers remain strict.
Activation ordering follows native state: inserted SIM can also take the
audio-before-radio path, and current RF calibration can precede audio. See
[DSP mailbox](ot715-dsp-mailbox.md), [activation](ot715-dsp-activation.md),
[stream stop/release](ot715-dsp-stream-stop.md) and
[no-SIM startup](ot715-no-sim-dsp-startup.md).

Outgoing mailbox data is at `06003804 + 4*n`, bounded to 127 halfwords.
Header `06003800` packs word count in the high byte and sequence in the low;
publish/acknowledge register `06004000` counts native commands. Receive ACK
uses `06004000`, not the mailbox header. Native sequence byte `0307FC34` wraps
modulo 256. Reply cause is `0600400C.bit1`. An aggregate word count is distinct
from the number of descriptors, including proved zero-length descriptors.
Boot packets include `012B` with delayed `0BA1` plus ten zero reply words, and
diagnostic START `0437,0001,3024,0001` followed by poll
`0336,0001,3023` and delayed result `03E0,0000,result`. Those are scoped virtual
responses, not permission to acknowledge arbitrary commands.

| Service | OT-715 contract and useful porting constraint |
| --- | --- |
| Board serial and ADC | `06009800` supplies bounded serial transactions and conversion results; native analog acquisition, filtering and classification still execute. Use coherent virtual calibration and raw samples, not a patched percentage. |
| Local SIM | Auxiliary `0600C300` serial path and IRQ8 carry original ATR/T=0 processing to shared `phoneemu.sim_card.SimCard`. ATR, procedure bytes and bulk transfer are distinct phases; increasing FIFO depth can cross a protocol boundary. |
| Wired AT | Optional UART0 at `0600A000`, RX/TX sources 24/25, with virtual cable detection and modem inputs. Original accessory setup and AT parser run. |
| Infrared | Separate UART1 at `0600A800`, RX/TX sources 26/27, with native SIR setup. Wired cable and Infrared are exclusive; there is no optical IrDA/IrCOMM host endpoint. |
| Battery and identity | Immutable virtual factory data lets original checksum, ADC conversion, filtering and identity packing run. Default full battery is 4200 mV/100%; calibration and identity are synthetic board policy. |
| Offline RF | Nonzero bounded capability and typed resources allow native initialization, reference counting and teardown. Zeroing capabilities previously skipped opens, leaving zero handles that later caused native fatal close. No cellular service is supplied. |

See [SIM serial](ot715-sim-serial.md), [wired accessory](ot715-serial-accessory.md),
[AT and Infrared](ot715-infrared-at.md), [virtual battery](ot715-virtual-battery.md)
and [RF lifecycle](ot715-virtual-radio-profile.md). Successful offline startup
does not establish physical calibration, network registration or arbitrary AT
command support.

Both UART banks use byte registers at four-byte spacing: DATA `+0`, RSR `+4`,
LCRH `+8`, divisor high/low `+C/+10`, control `+14`, flags `+18`, interrupt
status/clear `+1C`, and low-power divisor `+20`. Exercised behavior resembles
PL010; chip identity remains unproved. FIFO, divisor commit and receive-timeout
semantics are causal board-time behavior, not time spent reading registers.

Battery policy uses ADC sample 800 and filter coefficients 25 for native
4200 mV/full reporting. Its upper threshold is 4350 mV: setting it equal to
the full 4200 mV gauge previously selected native high-voltage status and
shutdown reason `0042`. Earlier percentage/report substitutions are historical.

Sound has three distinct native routes:

- **SEQ:** original sequences and DSP transport feed host synthesis. Startup and
  all 24 catalogue SEQ plans are supported; instruments and launch/prebuffer
  timing remain approximate. Sequence data and instrument selection come from
  firmware, with acoustic fits kept separate from recovered ROM parameters.
- **IAL:** the original ARM interpreter, note countdown and tone register run.
  All ten assets use an approximate pulse waveform with field-derived octave
  tuning and provisional gain. The `13000000` tone literal belongs to this
  divider calculation, not to CPU timing.
- **VOX and Games:** guarded native stream1 transports encoded firmware resources
  to an independent GSM-HR preview decoder at 8 kHz. Thirty recovered resources
  (12 catalogue and 18 Games; 3,007 frames) match original PC Suite preview PCM.
  That establishes the media boundary, not the physical handset amplifier,
  DSP clock or acoustic gain.

For SEQ parser comparison, little-endian halfwords encode opcode in bits 0..4.
Note, instrument and volume commands use channel bits 5..8 and pitch/value
bits 9..15. Opcode `02` consumes an extra word with a ten-bit gate magnitude
above a six-bit velocity; `03` selects instrument and `04` sets volume.
Delay `16` and relative-timebase `1B` instead use an eleven-bit operand in
bits 5..15; `01FE` terminates. Note gates multiply the extra word's gate
magnitude, relative timebase and absolute timebase; delay `16` ignores relative
timebase. Notes on one channel can overlap. The native positive 24-bit `04F5`
timebase is interpreted as microseconds, a strong inference separate from
CPU/kernel clocks.
[Sequence format](ot715-sequence.md) and [decoder](../../../src/ot715/sequence.py)
provide the implemented grammar.

VOX stream1 uses a 504-byte ring with 18-byte records containing 14 encoded
bytes, four-word START `0437,0001,1CBA,0000`, and controls `0225,0001/0000`.
SEQ's eight-word START cannot authorize this route. Decode only delivered native
DATA; native EOF schedules STOP without invented completion packets.

[SEQ previews](ot715-ringtone-previews.md), [IAL tone](ot715-ial-tone.md)
and [VOX playback](ot715-vox-playback.md) contain the format and validation
details. Reference recordings and PC Suite binaries are development evidence,
not runtime playback assets.

Sound correctness includes native START, DATA/acknowledgement, STOP, RELEASE
and cleanup, with request-generation and reservation ownership. Replacement,
volume refresh and cancellation can overlap a delayed RELEASE; an idle visible
state does not prove the old allocation is free. Menu-held C produces a finite
cue, while Home's later file request cancels the immediate cue before DATA.
Do not create success or replay PCM merely to satisfy a blocking wait.
Current `sound_diagnostics=true` declines unsupported requests only from checked
callers through native error blocks; structural errors and unknown callers
remain strict. [Cancellation](ot715-preview-switch-cancellation.md),
[cleanup](ot715-sound-cleanup.md), [diagnostics](ot715-sound-diagnostics.md)
and [held-C evidence](ot715-c-key-sound.md) cover these cases.

Boot is only part of the lifecycle. Validate held-C power-off after audio,
Games and Infrared, then reset and restore stopped states. Native shutdown
includes a final DSP transaction, bounded wait and power removal.
[Shutdown](ot715-shutdown.md), [game exit](ot715-game-exit-shutdown.md)
and [Infrared shutdown](ot715-infrared-shutdown.md) record the proved routes.

Idle power command `0002` pauses the CPU after its original store without
changing guest registers or RAM; board devices continue. An unmasked pending
IRQ/FIQ wakes the CPU even if CPSR masks or gate depth postpone exception
delivery. Final shutdown command `0001` requires owned native shutdown work
and wait/cleanup completion. Some copied drivers are overwritten by native
RAM preservation during shutdown, so code guards must respect their lifetime.
[Power idle](ot715-power-idle.md) and shutdown evidence cover this distinction.

## Guarding and validating an OT-756 port

OT-715 guards combine exact image identity, original and copied code bytes,
ARM/Thumb and CPU mode, caller stack/return, resource schema, live memory
permissions, and transaction or allocation ownership. Expected original bytes
come from the external hash-checked image. Do not broaden an OT-715 hash or
replace a PC constant merely because OT-756 has a similar-looking function;
recover the corresponding invariant and its native failure paths first.

Unknown initial MMIO reads stop with PC, state, width, address and context.
Previously written configuration can be read back without fabricating ready
bits. Retain exact access widths and cross-register rejection: Unicorn may
fragment a guest access, so shared bus plumbing preserves the original width.
Use raw instructions and passive traces to distinguish a missing cause from
a valid native rejection. The C reference is a search aid; it is never compiled
and has lost meaningful loads, loops, pointer updates and branches.

Start with the Python/reference observer path while establishing OT-756
semantics. OT-715's native polling, counted-gate, repeated-store and exact-PC
optimizations are guarded around its own instruction contexts. They reduce
host callback cost without advancing guest time or replacing firmware work.
`--host-set native_poll_cache=false` retains the diagnostic path. New models
need their own equivalence evidence before enabling these fast paths.
[Native hooks](../../shared/native-hooks.md) and
[IRQ gate filtering](ot715-native-irq-gate-read-filter.md) describe their ordering
and replay constraints.

A practical order for OT-756 evidence is:

1. Identify the external image and vectors; prove real reset, RAM copies,
   ARM/Thumb transitions, stacks, remap and bounds before adding board services.
2. Recover resource traversal and metadata. Classify present, erased and
   disconnected records before proposing factory data.
3. Establish causal serial, clock, timer and IRQ protocols. Prove native task
   creation and dispatch separately from UI readiness.
4. Reproduce power-source acceptance and both SIM/no-SIM boot using isolated
   writable storage. Require animation completion, native Home return and new
   LCD pixels before driving menus.
5. Validate physical key release and admission, game updates, settings writes
   and a separate NOR-only cold restart. Add each sound route with its stop and
   cleanup lifecycle, then test shutdown and reset.
6. Give OT-756 its own state identity and explicit CPU/RAM/NOR/device coverage.
   Reconstruct transient host hooks after load and reject incompatible policy
   archives before replacing the live session.

The OT-715 [milestone runner](ot715-milestone-validation.md) is a template for
evidence criteria, but its PCs, menu IDs, game rows and readiness observers are
image-specific. Use paired input/no-input runs from the same healthy native
state with equal work to demonstrate causal input effects. Budget exhaustion
is an incomplete run, not boot success; isolated routine fixtures do not prove
fresh reset-to-Home behavior. Report passes, skips and stopped runs separately.

Useful existing tools, all with external firmware inputs, include:

```powershell
# OT-715 examples; adapt mappings and observers before using on OT-756
.\.venv\Scripts\python.exe scripts/inspect_ot715.py C:\firmware\ot715.dat 0x03C2144E --thumb --size 0x80
.\.venv\Scripts\python.exe scripts/inspect_ot715_resources.py C:\firmware\ot715.dat
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --machine alcatel-ot715 --headless --fresh-nvram --nvram artifacts/devices/alcatel-ot715/port-baseline/phone.nv --output artifacts/devices/alcatel-ot715/port-baseline --trace bootstrap,mmio,poll,irq,timer,task,key,keypad,flash --max-quanta 10000
.\.venv\Scripts\python.exe scripts/validate_ot715_milestones.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/milestones-new
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_machine.py tests/test_ot715_factory_resources.py tests/test_ot715_irq_firmware.py
```

`inspect_ot715.py --offset` bypasses its alias hypothesis when an exact file
offset is known; it cannot infer an OT-756 map. The bounded launch above gathers
boot diagnostics and does not guarantee Home. Firmware-dependent OT-715 tests
skip without `OT715_FIRMWARE`; LG checks use `W5200_FIRMWARE`. Keep firmware,
reference C, saved NOR, states, captures, native binaries and build output out
of commits. Preserve the [artifact layout](../../shared/artifacts.md) and
[save-state boundary](../../shared/save-states.md).
