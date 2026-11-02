# Native SHERIF bit0 same-word echo

## Actual blocker and evidence

**CONFIRMED runtime:** the unlocked continuation reaches an uninitialized H16
read of `5800037A` at `080ED02E`, after91,945,837 CPU admissions and
103,470,919 device ticks. Its three additional SIM epochs are complete and
the FM guard has accepted84 address-failure samples for12 direct writes.
The display remains one native startup-logo frame and there are zero native
UI key callbacks. This is a controlled continuation, not a new clean-reset
claim through all current edits.

The external immutable checkpoint is
`cold-unlocked-virtual-fm-20261102/dsp-bit0-initial-checkpoint`:

| File | SHA256 |
| --- | --- |
| Diagnostic | `040f8782f1bec1ec288db045df8a5fbe574e0ebe63e98d10aea8d0d076723a8b` |
| Low RAM | `b66ddb379a809a473bbc135e4d6a6ee8c5b02d680454b18367fd7911eab6107a` |
| SRAM | `c8c0cbc6768e10b363a7e752921bea278e502960df9e08ef4826925f810ebbe4` |
| Trace | `54887f7c3959d7456406cdc8e903062331619e1f8073cece6af8ba8fc384be0d` |

The captured native LR is`080EFBB3`. An investigation message transposed it
as`080EFFB3`; that address lies in a different function's literal pool. The
apparent invalid-return hypothesis is **DISPROVED** by the actual diagnostic
register value and raw caller. No code corruption or CPU defect follows from
that transcription error.

The supplied original-image C and analysis were searched before defining this
behavior. The exact unlocked leaf bytes at`080ED01C..080ED03E` also occur in
the original image at offset`1996D0`. The C does not expose that leaf as a named
function between its `sub_199618` and `sub_1996F8` representations. This absence
cannot establish an unused word, a reset value or a DSP result. The executed
unlocked instructions are authoritative.

## Native dataflow

**CONFIRMED raw code:** the current native mode byte at`44378` is1. The caller
loads it, calls the leaf at`080ED01C`, reloads the same byte, and calls the
known mode-state helper at`08196AF8`.

| PC | Effect |
| --- | --- |
| `080ED02E` | LDRH unknown word into R1; this zero-extends to32 bits. |
| `080ED030` | Set R2 to1. |
| `080ED032` | OR1 into R1. |
| `080ED034` | Unconditional branch to the store. |
| `080ED03C` | Echo R1 as H16 to the same `5800037A`. |
| `080ED03E` | Return through actual LR`080EFBB3`. |
| `080EFBB2` | Reload known native mode1 into R0. |
| `080EFBB4` | Call the unchanged native helper; LR becomes`080EFBB9`. |
| `08196AF8` | Replace R1 with the known literal`0006B244`. |
| `08196AFA` | Compare known mode1 with3. |
| `08196AFC` | Guard boundary: no source bit survives in registers or flags. |

For every possible initial halfword`x`, the only source-dependent effect is
the same-word write`x|1`. Bit0 becomes known1; the other15 bits remain unknown.
No source bit enters an address, conditional branch, ordinary RAM store,
another port or surviving register. LDRH zero-extension and OR1 make N=0/Z=0
for all source words; an initial concern about an unknown sign flag is also
disproved. The final known compare establishes NZCV=`80000000` independently.

The source word is inside the existing conservative software-defined SHERIF
data slice (**STRONG INFERENCE**). Its physical field meaning, initial contents
and DSP producer remain **UNKNOWN**. This is not a recovered hardware control
value, acknowledgment, measurement or successful DSP operation.

Live/native-ROM spans checked by the guard:

| Span | SHA256 |
| --- | --- |
| `080ED01C+28h` | `fe42c674681e56100935ed1978c631f9abc66a9ed4d14db2647da6bbae8437cd` |
| `080EFBA8+1Ch` | `83440d77302400f01be8d0415a6d28ab45f6bd16b74607c04d2403ac2fdcbb8e` |
| `08196AF8+14h` | `e8df0b5695f38db0c1f083a83dbf75a576321682a01157c3e1d9894ed93fe0b1` |
| `0819A61C+24h` | `12710e03df6582c1e52dd4dbf67e7aae6a6b14dabc43944109950e333e2639bb` |

## Guard and unknown-word boundary

`OpaqueDSPBit0ControlEcho` is disabled by default. It admits only the first
exact halfword read, the verified mode1 register context, observed SRAM frame
and saved caller chain, unchanged code/literals, an active authoritative SHERIF
handoff and a completely unknown source word. It represents the word as0 only
while its instruction guard follows the complete native echo and register
clobber. Other access widths, callers, branches or additional writes diagnose.

The actual store requires both Board and global CPU observations, in either
order. The global observation invokes the separate SHERIF metadata operation
`record_bit0_control_update(value=1, pc=080ED03C)`. That operation records only
known mask1/unknown mask`FFFE` and preserves the fully known-word map. A direct
generic same-PC write cannot bypass the guard and mark the representative as
fully known. Generic reads continue to stop on the15 unknown bits. A later
actual full native overwrite may establish all bits through the ordinary owner.

The guard releases at`08196AFC` only after the source register has been replaced
and the known mode compare has executed. Frame, source mode and code are checked
throughout. It supplies no new virtual board input and performs no guest-memory,
task, queue, PC or assertion patch. Repeated/clear-mode echoes remain diagnostic
until separate actual evidence supports them.

## Validation

The component and SHERIF groups pass150 configured checks in15.90seconds, with
the external unlocked image present and no skips. This includes both real
store-observer orders against the actual partial-known owner and an exhaustive
native differential over all65,536 initial halfwords. Every execution makes
exactly one H16 same-word store and converges to identical registers/CPSR at
the real caller gate. ROM remains unchanged. Negative checks cover the
transposed caller, changed code/frame/mode, wrong widths and instructions,
register/flag escape, direct-write bypass and premature knowledge.

These fixtures declare prior boot metadata independently; they are not a
whole-phone reset or GUI acceptance claim. Runtime acceptance of Machine wiring
is separate. Firmware and reference C remain external and are never compiled
into the emulator. The major-visible-milestone commit hold remains active.

## Native controlled acceptance

The real paused run accepts this guard and executes its actual same-word
store, return and clobber. Only mask1 becomes MCU-known; high15 remain unknown.
The controller reports both native store observations and completion. There is
no DSP reply, reset value or host register/memory substitution.

The next stop is the MMI task's first FM read/modify/write address probe at
`080E35FC`, SP2937C, CPU92,862,723. The immutable external
`cold-unlocked-virtual-fm-20261102/fm-first-rmw-read-checkpoint` diagnostic hash is
`8ed02806329549a13368536fb6bedb12624f61400ceb4564d8a3b1ed495fc1b5`.
Native SIM completion remains recorded and the display is still one startup
logo with zero UI key callbacks. This is controlled continuation, not new
clean-reset GUI acceptance.

Three additional Machine tests execute the real echo/caller through both bus
observers, verify partial-known storage and guard cleanup, and retain strict
unknown reads and pending-write rejection. The configured combined bit0,
SHERIF, Machine and FM policy/integration group passes173 checks in22.50s.
The separate locked-launch/real-logo regression group passes15 checks with its
external original image configured. These groups do not establish Home or a
physical-key transition.
