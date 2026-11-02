# Bounded native DSP runtime request capture

`DSPRuntimeRequestCapture` records MCU-authored command3 requests without
answering them. Its intrinsic default is disabled. It neither executes a DSP
algorithm nor supplies completion, readiness, radio measurements or an IRQ.
The algorithm, acknowledgement contract and result layout remain **UNKNOWN**.

## First real request

**CONFIRMED runtime:** after the native BSI/BPI receive-associated parameter
batch, the unlocked image writes exact H16 `0003` to `5000008A` at
`080EE04E`, admission96,584,242 / device tick108,109,324. The previous
boot-only peer rejects this as a patch command, although its boot exchange and
129-record post-ready table are already complete. The separate external
`runtime-dsp-command-checkpoint/diagnostic.json` has SHA256
`dcd1df6ad20d62fbd9a5ddde24c7cc4c58994bc1cf4100bf936a35cda48a151a`.
This is an ownership boundary, not evidence for a DSP response.

**CONFIRMED raw:** `080EE046` loads base `50000080`; `080EE048` constructs3;
`080EE04A/4C` form base+4*slot; `080EE04E` performs `STRH` at+0A. The
captured request registers are R0=3, R1=R2=`50000080`, R4=R5=R6=0,
R7=`BB544`, R12=`080EDE11`, SP=`40005BAC`, LR=`080EE047`. The slot comes
from the same bounded native row used for the preceding parameter batch.

The selected external row `0826E924` contains slot indices0,1,2,3 and timing
indices0,2,4,6,9, with9 terminating the loop. Queue-empty and special-mode
checks may end it sooner. This establishes a prefix of at most four request
slots `5000008A/8E/92/96`; it does not establish arbitrary slot reuse.
There is no adjacent+2 argument store in this caller.

The preceding helpers program BSI and BPI parameters. In particular,
`081985E4` is the BPI parameter writer, with the current group reaching
`80230004/08/0C/10/90`; an earlier informal AFC label was incorrect.
They do not write a DSP result or complete command3.

## Actual MCU queue provenance

**CONFIRMED raw/runtime:** the caller loads producer `BB620` and consumer
`BB624`, compares them, indexes the four-entry12-byte ring at `BB628` using
consumer&3, copies three words into SP+18..23, then advances the consumer.
At the first command capture, producer=4 and consumer=1; four actual ordinary
MCU records are present. The current frame matches the consumed ring record.
The remaining three records are input already produced by native MCU code,
not data invented by the request owner.

The supplied original C and analysis were searched before implementation.
Original `sub_EDC4C`, line256838, corroborates H16 command3 at
`5000008A+4*slot`, after the parameter helpers at lines256834–256837. Its
queue code around line256787 loses the producer load and folds one comparison
to an apparent constant536936466. **DISPROVED:** that decompiler constant is
the live queue-empty operand; the raw instructions load the producer from RAM.
The generated supplied analysis indexes boot/calibration/debug aliases but
adds no command3 dispatcher or result semantics. Inspected family `l1d_reg.h`
defines SHERIF/DPRAM addressing, not an applicable named command3 protocol.
The C remains supporting evidence and is never compiled.

## Capture and uncertainty boundaries

Admission requires the exact external unlocked image identity, unchanged live
caller and row, the native request registers and index prefix, a bounded SRAM
frame with unchanged row pointers and saved caller, the actual producer4 /
consumer(index+1), and the ring record matching the frame. Later slots must
use the same caller frame and fresh native consumed records. Repeated slots,
another frame, another row, a fifth request, another command or wrong access
width stop before recording a new request.

Metadata must establish the completed boot exchange/post-ready configuration,
the complete known44-control BSI write bank, PAIR_NUM44, CON `A7`, the current
five exact BSI control/data pairs, the current five native BPI write-bank
words, and exact known-zero TDMA BSI enable banks `80200158/15C`. Callback
data is captured as MCU output, with hashes of the real queue record and
frame; no DSP producer or algorithm outcome is inferred from it.

Accepted requests remain pending and unserviced in the emulator. The owner
does not change guest RAM, registers, PC, tasks, queues, code or peripheral
data. `sequence_pending` stays false because no unknown CPU register is
introduced. There is no automatic acknowledgement, timeout or completion.

The existing command7 retirement of `[5000008A,500000FE)` persists after the
new request. **This is preservation of an established conservative staging
boundary, not a recovered command3 result layout.** Reads overlapping it stop,
including the old patch words, command aliases, A2 and calibration measurement
aliases. Old boot status/core-command ranges `[50000000,50000004)` and
`[58000002,58000004)` are also retired before a historical boot owner can
replay its response. Invalidation persists if the optional enable is turned
off later. Unowned addresses delegate; no default zero is returned.

Machine read routing must run this invalidator before the command7 virtual
failure inputs, the calibration fresh-A2 exception, generic SHERIF and boot
peer. Those older scoped values cannot become command3 replies. Write routing
must capture the new exact runtime request before the boot-only patch peer.
The peer itself needs no permissive command extension. A later fresh writer
or result consumer requires separate evidence; this owner implements neither.

External-image SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `080EDE10+274h` | `92565ca0b7b88d3d1d8a8142e047276941891b9a0211287e55bae4637fc63198` |
| `080EE046+0Ah` | `c6b747bbb632c6a2ab5383796c02472012c52b6672154bf453d24d343c8efff9` |
| `0826E924+0Ah` | `752979f58aca4381ae6b89f13c4de67d4cd447d552ee6e448952108b23dc56c6` |

Validation:309 configured runtime-request, boot-peer, calibration and SHERIF
checks pass with no skips. The new76 checks include four unchanged native
command stores, zero DSP reads, unchanged ROM, strict queue/frame/parameter
provenance, bounded pending requests, rejected reuse and persistent retirement
of old staging/status aliases. Component prefix fixtures do not claim that
the continuing real run has already issued the later three requests or reached
a new GUI/key acceptance milestone.

The separate17 configured Machine integration checks also pass without skips.
They execute the native command store through real Board routing, check that
pending-read retirement runs before historical virtual/boot owners, preserve
unowned-port width checking, and reject unfinished-boot and strict-profile
fallbacks. Compilation and whitespace checks pass.

## Continuing real-image run

The controlled continuation accepts the first native request without changing
guest code, RAM, registers or the instruction/device clocks. It then executes
77 further native instructions and stops at `080EDF72`: H16 `FF1E` to TDMA
`802000B8`, admission96,584,319 / device tick108,109,401. The first request
remains pending; no DSP read or response occurs between these boundaries.
The native logo remains the only frame and the UI key callback count remains0.
The external `runtime-dsp-request-first-checkpoint/diagnostic.json` SHA256 is
`3644da86855bc9b8d08a5956a81036c577421cfdee01a4bf17b458436c301cf3`.
This verifies first-slot Machine routing, not the later slots or a cold run
through the entire accumulated model.
