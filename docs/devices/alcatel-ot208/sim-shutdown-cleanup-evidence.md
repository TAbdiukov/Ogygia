# Native SIM shutdown FIFO cleanup

**CONFIRMED actual arrival:** the enabled source run
`cold-unlocked-sim-shutdown-20261102` reaches H16 COUNT1 at `0817EEFC`,
CPU admission86,276,175/device tick97,801,257. Its native SIM task has
SP`246BC`, LR`40001B9D`, R0=1 and R1=`80140020`. The previously approved
virtual shutdown event has been consumed once; native RAM contains result3
at `67CC8` and status40 at `67D24`. The screen remains one startup logo,
with no native UI key callback. This capture precedes cleanup acceptance.

The immutable external `cleanup-write-checkpoint/diagnostic.json` has SHA256
`230e122a75c0a13d167d0388eff77a3a31e4c41cebf08caeed6d812cfc14d5ce`.
Firmware and captures remain external to the repository.

## Binary and primary evidence

Native `0817EEF6/F8/FA` loads SIM base `80140000`, places1 in R0 and adds20
to R1. `0817EEFC` then executes **STRH R0,[R1,+14h]**, writing1 to
`80140034`. The raw access width is two bytes; a C integer expression does
not widen it. Original supporting C `sub_22B8D4`, line592151, records the
same write after the native event wait and timer cleanup.

The manufacturer defines SIM_COUNT at SIM+0034, bits4..0 R/W. Reading
reports occupancy; writing flushes the FIFO. See
[MT6223 Rev2.10, section3.9.1, printed page99, SIM_COUNT](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf).
This is a documented MCU output with a digital flush effect. Capturing it
adds no virtual card data, control readback, completion, deadline or IRQ.

The current native LR disproves the tempting assumption that LR must equal
the immediate caller return `0817EEF7`. The copied native function at
`40001B74` contains BLX at `40001B98`, leaving LR`40001B9D`; its final POP
restores the execution address separately. The guard compares that64-byte
copy against external image span `0827E104+64h`, and checks the actual LR.
It does not replace the timer call or seed a return register.

The native wait previously wrote `FFFFFFFF` at `[SP]` at `0817EED4`.
Cleanup checks that known local store and the known saved caller words.
It does not capture the separately tainted diagnostic words as functional
inputs. Four diagnostic bytes remain unknown at the actual arrival.

## Flush and normal-path retirement

`VirtualSIMDeactivation` admits this exact first COUNT1 only after its one
SIMOFF40 was consumed, the original cold owner retired, and the native
result/status, current task, saved caller chain and unchanged code agree.
The authoritative startup observer records flush history2→3 and writer
`0817EEFC`. Controller history stays3, IRQEN stays40, and earlier configuration,
strobe and timeout histories are preserved. Generic FIFO occupancy and status
remain unknown; the flush does not create a blanket zero readback.

The adapter then guards the real subsequent boundaries `0817EEFE..0817EF12`.
The CPU must perform both actual STRB10 writes to operation byte `67CC7`
at `0817EF06` and `0817EF10`. The load at `0817EF0A`, CMP3 at `0817EF0C`
and untaken assertion branch must establish the normal result3 path. Wrong
flags, missing/extra writes, another device access, changed producer history
or a divergent instruction stops diagnostically. No assertion or guest RAM
is patched by the model.

At the `0817EF12` gate the adapter retires. The remaining native stack restore
and return execute normally; the model supplies no forced return or RTOS call.
Retirement withdraws no new request and produces no second event. It permits
later owners to handle subsequent accesses without enforcing a stale shutdown
snapshot. Unsupported accesses still reach their ordinary strict owners;
this change enables no protocol retry or repeated virtual input.

## Held-object metadata configuration

Fresh construction initializes cleanup metadata. A stopped consumed adapter
can call `configure_cleanup_tracking(on_write=...)` after installing the new
metadata observer. This initializes only missing host metadata and preserves
the live epoch, cumulative history, CPU and RAM. It cannot reset started
cleanup, replay the flush or re-enable a retired epoch. Snapshot access uses
defaulted metadata for older held objects; no schema reset is required.

The common code gate must be armed when the Board write admits this new
sequence. Depending on native hook ordering, the initial COUNT store may
precede installation of the global write observer. The adapter permits zero
or one exact origin observation; it never counts that optional observation
as either later byte store. Duplicate or changed observations remain diagnostic.

## Validation

`tests/test_ot208_sim_shutdown_cleanup.py` checks native cleanup execution,
three origin-hook arrangements, cumulative metadata, unknown-lane retention,
wrong widths/values/context, typed history, genuine wait/caller/timer-copy
provenance, missing byte stores, the assertion branch and held-object refresh.
Its external-image fixture executes the unchanged `0817EEF6..0817EF12`
fragment and observes exactly COUNT1 plus the two native operation-byte stores.
The isolated fixture represents resumed-task inputs explicitly; it neither
replaces nor claims execution of the preceding RTOS wait.
Its30 configured cases pass. Together with the deactivation component,
Machine integration and startup handoff tests,116 checks pass with no skips.

An offline copy of the actual stopped checkpoint also passes through the
normal gate with its actual registers, RAM and authoritative startup metadata.
It observes twelve boundaries, those three stores, no new IRQ and unchanged
ROM. Report `research/sim-shutdown-cleanup-preflight.json` remains external,
SHA256 `a45a8fffabe7f0ef3e872570afe306af215ee70cec0d751081441798fe48ca7f`.
That replay is separate from live continuation acceptance.

Native cleanup span `0817EEF6+20h` has SHA256
`b0bfdc860b2e6e7ab814562993d74091da1c9a21621e44e7e214709ca17d8e2f`.
No supplied firmware instructions or decompiler C are embedded or compiled.
No staging or commit is made under the user's visible-milestone hold.

## Actual cleanup continuation

**CONFIRMED controlled continuation:** after the source-cold COUNT boundary,
the stopped run installs the new metadata observer and cleanup guard, without
changing CPU or guest RAM. The real COUNT1 flush, both operation-byte stores
and native result3 comparison complete through `0817EF12`. The shutdown
adapter retires; its one event/input and original timing are preserved.
Four separately owned diagnostic bytes remain unknown, with none released
by this adapter.

Native code restores the caller and selects the next worker path itself.
The current voltage-selector bytes become `01/04/02`; the native worker
re-enters its request helper. A documented retained RETRY read returns the
previously programmed `0101`, and execution stops on the next H16 write
at `0817EE1C`, with R3=`0101`. No repeated virtual response is supplied.
The retired adapter allows that access to reach its strict passive owner;
its stale shutdown proof no longer blocks legitimate subsequent execution.

The new checkpoint has86,276,339 CPU admissions/device97,801,421, SP`246D4`,
LR`0817F239` and CPSR33. The authoritative owner records three controller
writes, three FIFO flushes (latest`0817EEFC`), unknown occupancy and three
RETRY reads/two prior writes. The display remains one logo and zero native
UI key callbacks; Home and physical-key transition acceptance remain open.

External `retry-limit-write-checkpoint/diagnostic.json` has SHA256
`932c8fa4dcc64924b6d72988447f15f45a0a6874d578681e641efa5dc58d840f`.
This is a controlled cleanup continuation of the clean run that stopped
at COUNT1. It does not claim a fresh boot through subsequently added retry
configuration behavior. Additional native configuration is a separate slice;
this cleanup adds no repeated card/timeout/shutdown result.
