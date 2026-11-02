# Approved virtual silent-card test policy

The user explicitly approved this prepared test policy on2026-11-02. It supplies two
related virtual inputs: zero for unreadable SIM control lanes at one cold-start
RMW, then one delayed no-ATR status word `0020`. It is not recovered card data,
physical card absence, measured SIM timing, or an authentic chip ATRERR formula.
Component and intrinsic profile defaults remain strict. Machine wiring is
present, and the active unlocked profile explicitly selects
`sim_policy=virtual-no-atr`; `--set sim_policy=strict` restores the diagnostic
boundary. A fresh enabled firmware run now verifies the single native failure
continuation described below; later diagnostic reads/deactivation stay strict.

## Actual essential dependency

The earlier strict unlocked continuation reaches H16 CONT read `80140000` at `0817EE62`,
after84,397,619 admissions. Its actual SIM-task frame is SP `246D4`, LR
`0817EE47`, with saved returns at `+0C=0817F239`, `+4C=080F6EE1` and
`+7C=080F6B1D`. The genuine second status discard has completed in that same
frame, leaving strobe epoch2. No value had been supplied past this read in that
strict capture. It remains historical evidence separate from the later fresh
enabled source run.

The selected manufacturer table defines SIMON/CSTOP R/W bits1..0 reset0.
WRST bit2 is write-only; reserved bits15..3 have no established readback.
The existing masked-read guard at `0817EE8A` proves only a different LSLS31
use. Here, unchanged native code reads the full word, ORs1 at `0817EE64` and
writes it back at `0817EE66`. An unknown WRST read lane could change the
command. Returning a whole physical zero is therefore not an opaque-discard
exemption. The proposed zero is an explicit virtual bus convention that
chooses the native cold-start command1.

The completed native prefix includes IRQEN `0122`, CONF3 with TOUT disabled,
retry limits `0101`, two actual FIFO flushes, and TIDE field1. The latter is
the native encoding for a two-byte receive threshold: helper `081A9B88`
subtracts1 from argument2. The current modeled eligible subset `0122=0`
is bounded inactive-state knowledge, not a reset or physical full status.
See [SIM startup evidence](sim-startup-evidence.md).

## Approved bounded policy

`VirtualSIMNoATR` in `src/ot208/virtual_sim_no_atr.py` has this interface:

```python
VirtualSIMNoATR(
    external_composed_image,
    memory_read=ordinary_functional_read,
    registers=native_register,
    sim_snapshot=authoritative_startup_owner_snapshot,
    second_status_snapshot=completed_second_strobe_snapshot,
    clock=device_clock,
    on_irq=logical_sim_irq_level,
    on_activation=record_actual_foreign_controller_write,
    instructions_per_qbit=32,
    enabled=False,
)
```

The enable property is read-only. Default construction supplies no input,
consults no runtime callbacks and emits no IRQ. Enabled construction requires
an owner-invalidation callback. Before the first exact request, earlier
CONT sites delegate to their existing strict or masked-read owners.

An explicitly enabled read supplies virtual0 only at `0817EE62`, after
checking the exact unlocked image, live helper/caller code and literals,
SIM TASK/stack, all saved returns, current registers, actual quiet prefix and
completed second-strobe proof. It then checks the unchanged OR/store sequence
through `0817EE68`, including flags, store width/value/address, frame and both
Board/global store observations. IRQ diversion, unexpected writes, skipped
instructions or stale provenance remain diagnostic.

The actual cold1 store does not silently preserve the startup owner's old
knowledge. At the post-store gate, the required callback records one foreign
controller write. Its snapshot must change only the derived CONT knowledge
to unknown, eligible status mask to unknown, and FIFO occupancy to unknown.
All other configuration and strobe history must remain identical. Failure to
invalidate that old knowledge prevents the virtual epoch from starting.

The candidate then chooses this deliberately conservative virtual delay:

`3 * (ATIME + 1) + 40,000 = 175,000 nominal SIMCLK cycles`.

With default ATIME `AFC7` and selector1, nominal SIMCLK has three cycles per
TDMA qbit. Ratio32 gives one fixed rounded-up deadline1,866,667 device ticks
after the verified post-store gate. Polling does not move that deadline.
Clock regression, changed owner state, extra requests or producer activity
stop diagnostically. At the deadline the candidate raises its own SIM IRQ
request once; it does not call a guest event/queue routine.

Machine integration uses the existing device clock, including real elapsed
sleep ticks. Absolute SIM deadlines become remaining allowances for both awake
execution and sleep. The verified post-store gate requests a budget reschedule
before further native instructions. The IRQ adapter validates the native
logical-source4 inverse mapping, then sets the actual controller level; it
does not seed a map or directly inject a CPU exception. Pending request writes
are checked before any other MMIO owner can mutate state. Diagnostics and boot
traces label the virtual policy separately from nonessential opaque reads.

**EMULATOR POLICY:** the three-stage mapping, `+1`, added silence interval and
IRQ-event time are review conventions. The manufacturer defines ATIME units
and activation ordering, but not this ATRERR equation. Its Figure25/Table19
gives minimum timing constraints rather than a precise ATR-error deadline.
[MT6223 manual, pages99–102](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=99)
provides those register and sequence definitions.

The explicit silent response is a virtual condition, not evidence about a
historical SIM. [ETSI TS102230-1, section5.1.5.6, page41](https://www.etsi.org/deliver/etsi_ts/102200_102299/10223001/17.03.00_60/ts_10223001v170300p.pdf#page=41)
requires at least40,000 clocks of waiting before deactivation when no ATR is
received. It supports a conservative virtual wait; it does not identify the
MT6223 hardware counter implementation.

## One native failure consumer and remaining boundary

The virtual `0020` word is available only after that fresh deadline and only
at actual SIM HISR status read `0822B8E6`. Guards bind the unchanged handler,
native DRIVER HISR dispatcher return `080D740B`, callback index25/slot `F4F4`,
DRVHISR control block/stack and source registration. The read consumes the
single virtual event and withdraws its IRQ request. It does not turn the
remaining physical status lanes into known zeros or enable generic status
reads. Another read, another epoch, a warm reset, card bytes, unrelated SIM
operations and deactivation remain unsupported.

**CONFIRMED isolated native execution:** feeding this deliberately hypothetical
`0020` to the unchanged handler stores it at `67D24`, sets native result `FD`
at `67CC8`, and reaches the real event-setting call at `0822B96E` with event
bits1. The isolated fixture stops before that RTOS call. There is no host event
injection, RTOS HLE or assertion/RAM patch in the component.

This policy intentionally leaves later deactivation strict. It does
not assert successful card activation, SIMOFF completion, physical absence,
ATR content or a later UI result. The runtime still has one startup-logo frame
and no native UI key event at the later strict diagnostic-read boundary.

The metadata-only `record_deactivation_handoff(...)` hook permits a separately
guarded owner to retire this completed cold epoch. It requires the consumed
single event, no pending IRQ, the unchanged old owner proof, the exact native
`EE98` store and `EE9A` post-store proof from both observers, and a deactivation
frame exactly18h below the activation frame. It runs before the new owner's
producer counter changes. Retirement changes only ownership metadata; it
creates no SIM response, IRQ, guest-memory write or deactivation permission.

## Fresh enabled native acceptance

**CONFIRMED source-cold acceptance:** the external run
`runs/cold-unlocked-virtual-sim-20261102` starts from reset with the approved
explicit policy and completes one verified native cold1 request, one timed
virtual failure event and one native status20 consumption. Its immutable
`sim-native-failure-checkpoint` subdirectory preserves the capture before
any subsequent controlled model upgrades.

The actual EE68 post-store gate starts the virtual epoch at device95,922,686.
The fixed deadline is97,789,353, exactly1,866,667 device ticks later. The trace
records assertion at that deadline through the verified native logical-source4
to hardware-line3 mapping. Ordinary controller/CPU dispatch reaches the
registered SIM DRIVERHISR callback. Its exact status read consumes20 at
device97,790,383 and withdraws that virtual level. The snapshot records one
event, one input and no pending virtual IRQ. This is acceptance of the selected
test policy, not evidence for a measured card timeout or physical IRQ timing.

Actual unchanged firmware stores status20 at67D24 and resultFD at67CC8,
sets its native event, and resumes the blocked SIM task. The captured current
TCB24860 has TASK magic5441534B, SIM name, entry0816C711 and stack24060+800;
the resumed SP is246E4. No host event/queue call or task-state patch is used.

The fresh run then stops strictly on CONT80140000 at0817F272, after86,266,104
CPU admissions/device97,791,186. It records126,913 native flash program
halfwords and685 validated task dispatches. The next raw diagnostic reads are
FIFO_COUNT80140034 at0817F276 and CONF80140004 at0817F27E. F276 is not STS:
its literal is80140020 plus14. Those later values enter a native varargs call
and are not admitted by this policy. Later model experiments would be hot
controlled continuations, not further acceptance of this immutable cold run.

The screen remains one native startup-logo frame and zero accepted UI key
callbacks. Home, physical-key transition, deactivation and SIMOFF completion
remain OPEN/unsupported. Physical status known mask remains0.

| External checkpoint file | SHA256 |
| --- | --- |
| `diagnostic.json` | `dcc0ccddea9c12cc90c5a379ed1b6af91f5ac9b39dfe7cba08f91d73f23e6af0` |
| `low-ram.bin` | `e0373663c7c8dc05ad3556570c19c981d38a0dd7fd39d78a1f79413df8187d09` |
| `sram.bin` | `86cbd5ca8e131f3ca43fbd80895c2037d188e9a4ddc1724d55a17d0ac7f01546` |
| `trace.jsonl` | `daeba79fbd060772d9aef91ff560d36d6ece9ce7edf86e52866305f05f6abbe8` |

These hashes identify the external immutable checkpoint, not committed firmware
or runtime data. No capture bytes are copied into the repository.

## Validation

`tests/test_ot208_virtual_sim_no_atr.py` passes77 configured checks, including
both Board/global callback orders, required owner invalidation, fixed deadline
and rounding, no early event, one-shot IRQ/status consumption, no repeat epoch,
bad clocks and changed producer history, saved frames/code, wrong consumers,
continued strict follow-ups and disabled behavior. Its external-image test
executes both the unchanged cold RMW and native failure-consumer prefix.
The earlier candidate plus initial interrupt-owner group passed87 configured
checks; the initial interrupt-owner group contributes32 of those checks.
A real-owner regression distinguishes the historical zero-disable writer
`080F6EB4` from nested IRQ-enable writer `0817EE4A`; independent synthetic
fixtures alone had initially hidden that distinction. An offline preflight
against the current external capture also passes the exact native read guards,
while activation and IRQ callbacks remain unreachable. That experiment supplies
no value to the live guest and starts no activation epoch.
The metadata-only post-store test and actual external native RMW fixture both
use the real owner's `record_external_control_write(pc=0817EE66, value=1)`;
its exact derived-state invalidation is checked before the timer can start.
The15 new checks in `tests/test_ot208_virtual_sim_integration.py` pass with
the external image configured. They cover strict versus explicit constructor
selection, unchanged native EE62-to-EE68 bus routing with real owner
invalidation, both write observers and cleanup, wrong widths/data, pending
write preflight, absolute deadlines, zero-admission sleep wake and actual ARM
IRQ entry after native CPSR unmask. Timing-only cases use an explicitly labelled
epoch stub with the real controller and CPU; they do not represent a phone
activation or status input.

The component and Machine groups together pass92 configured checks in8.85s.
The retirement cases verify exact native frame/code/register and post-store
metadata, rejection of changed or unconsumed epochs, no repeated retirement,
and no guest state or event changes. They do not enable a deactivation policy.

No firmware instructions or supplied reference C are embedded or compiled.
The component, tests and documentation remain uncommitted under the user's
visible-milestone hold. Later full-register reads and deactivation remain
diagnostic; no Home or physical-key milestone is implied by this acceptance.
