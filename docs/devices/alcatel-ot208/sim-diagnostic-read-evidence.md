# Native SIM diagnostic reads and persistent stack uncertainty

The source component is default-off and supplies no semantic control or FIFO
reply. It is limited to two otherwise unknown scalars that the unchanged
native worker passes through an actually disabled diagnostic logger. Native
copies left on the stack remain unknown until actual later MCU overwrites.
There is no card, activation, timeout, IRQ or event output in this component.

## Actual read and raw correction

The clean enabled virtual no-ATR experiment reaches CONT H16 at `0817F272`,
CPU admission86,266,104/device tick97,791,186. SP is `246E4`; R0/R2 contain the
current native timestamp, R3 is `80140000`, R4/R5 are `67CAC/67CBC`, R6/R7 are
`67D1C/67D2C`, LR is `0817F26D` and CPSR is `A0000033`.

**CONFIRMED raw:** `0817F26C` loads `80140020` from literal `0817F398`, and
`F270` subtracts20h before the CONT read. `F274` loads that same literal
without subtraction; `F276 LDRH [R0,#14h]` therefore reads **COUNT80140034**, not
STS80140014. The earlier STS lookahead hypothesis is disproved. `F27E` reads
the retained CONF80140004 word3.

The original supporting C is `sub_17F3BC`, lines410203–410215. Its trace call
lists CONF, COUNT and CONT, agreeing with this corrected raw interpretation.
The C is neither compiled nor used as an execution substitute.

## Native lifetime and disabled logger

CONT is saved at workerSP+14h; COUNT at SP+10h. Both are diagnostic varargs
at the real `081CA308` call from `0817F298`. The logger copies the scalars
again at SP-2Ch/SP-30h, then its normal TASK logger spills them at
SP-5Ch/SP-60h. Each is a 32-bit zero-extension of a16-bit unknown read: its
upper16 lanes are known0 and its lower16 remain unknown.

The admitted path requires the actual SIM TASK rather than a HISR, unchanged
native code/callers and these known logger conditions:

- the fault/context word `4000659C` is0;
- the trace-enable byte `63281` is1 and `6327D` is not1;
- message-group filter byte `6532D` has bit1 clear.

The real logger takes its native filter-off branch at `08128158`, before
formatting or transmitting any arguments. It returns through `081CA384` to
`0817F29C`. There are94 executed instructions from the first read to that gate,
with every PC checked. All registers and flags are known again there: R0=12h,
R1=0, R2=1, R3/LR=`081CA385`, the worker's other registers restored, and NZCV
`40000000`. Both scalars still exist in the six stack locations above.

This proves a nonessential diagnostic lifetime only under that exact path.
An enabled filter, ISR route, IRQ diversion or other consumer is unsupported.
It does not prove physical CONT readback, an empty receive FIFO or physical
timing equivalence. The actual guest executes the logger; it is never skipped
or replaced with a host return value.

## Guard, provenance and memory ownership

`OpaqueSIMDiagnostics` in `src/ot208/opaque_sim_diagnostics.py` requires explicit
selection. It checks the external composed image identity, live worker/logger/
filter/caller code, native SIM TASK and saved returns, first-attempt frame,
completed single virtual no-ATR event in that frame, native resultFD and the
native saved status20. The authoritative startup owner must already have
withdrawn preactivation CONTROL/status/FIFO knowledge after the actual CONT1.
No further controller or RX producer is admitted by this slice.

CONT and COUNT representatives0 are returned only at their exact two native
read PCs. They are opaque scalars, not semantic zeros. The exact following
CONF3 read uses the already known MCU-authored R/W latch and is counted in
this guard; it changes no base-owner history, pending state or physical input.
In particular, startup-owner configuration-read count remains2, FIFO-read
count remains0 and FIFO occupancy remains unknown. The guard records one
additional known-configuration read separately.

All32 actual native stack stores must occur in order with the expected bus
width, destination and representative/known value. Actual writes alone create
the twelve unknown bytes. Only the exact native copies at `081CA30E` and
`08128242` may consume these bytes during the bounded sequence, once each.
The common gate rejects all device writes and any unexpected instruction or
stack access before the known return.

After completion, generic guest reads, instruction fetches and functional
model reads overlapping any remaining unknown byte trap. Diagnostic inspection
may inspect the representative without making it functional evidence. A later
actual MCU overwrite releases only the bytes it covers. No reseeding, full
stack reset, logger completion or scalar discard makes those saved bytes known.
Memory hooks can subscribe to the fixed native SIM stack; only the six precise
low-halfword pairs are tainted, not the whole stack.

## Validation and reproducibility

`tests/test_ot208_opaque_sim_diagnostics.py` passes25 configured checks. These
include the actual external native94-PC route, both global/persistent write
callback orders, exact32-store proof, persistent read/fetch/functional rejection,
partial-byte release, code/task/provenance/filter rejection and a144-pair native
scalar differential over zero, sign and bit-pattern boundaries. The diagnostic
component plus owner-handoff group passes51 checks. Firmware tests require the
external `OT208_UNLOCKED_FIRMWARE` directory and skip if it is absent.

The separate Machine integration suite
`tests/test_ot208_sim_diagnostics_integration.py` passes15 configured checks.
It observes95 native instruction boundaries including the initial CONT read
and final pre-instruction gate, checks the three MMIO reads use one active
guard, and verifies32 actual writes/twelve persistent unknown bytes. Real CPU
loads and instruction fetches cannot consume those bytes; ordinary functional
reads also trap while named diagnostic inspection remains available. Host
writes do not release uncertainty. Genuine byte/full-word guest stores release
only covered lanes. Strict selection, wrong widths, follow-up reads and hook
cleanup are checked. These are isolated native-fragment tests, not an enabled
phone run or a claim that95 instructions retired.

An independent external native experiment exhaustively varied all65,536 CONT
values and all65,536 COUNT values on two axes. With the other scalar held at
55AA/AA55 respectively, complete gate registers and all stack bytes outside
the six unknown low-halfword pairs were identical. This is131,072 cases, not
an exhaustive four-billion-pair claim. Scalar dataflow is copies only. No
model policy was enabled in the live guest by this experiment.

The offline copy of the actual `sim-native-failure-checkpoint` executes the
new guard through the native return with32 stores/twelve unknown bytes and
unchanged external ROM. The old capture predates the candidate's new
`frame_sp` snapshot field; offline metadata derives it from the already
completed native second-status frame. The source candidate now exposes the
same existing frame directly. Neither experiment rewinds or resumes the live
asserted/stopped guest.

Code metadata for the composed unlocked image SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`:

| Native span | SHA256 |
|---|---|
| `0817F26C+34h` | `838d4d07f3374588f87426733355ac3f041c2e80bd90f02fb4fe31a9c34cbb31` |
| `081CA308+80h` | `e0a6900c81548ab3f933452c6da89937e8ce1f8d9f32ecd70a657d15ce2b22ad` |
| `0812812C+120h` | `4ba420cf44c2f88f6e0663da5e9633ab5e7a1b8aea70eebcade28ea5f343c69d` |

This slice contains only source, tests and evidence metadata. Original firmware,
reference C, isolated proof scripts and runtime captures remain external.
