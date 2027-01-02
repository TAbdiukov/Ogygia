# Native mode2 SHERIF bit0 clear

Current installed V38 proof and the subsequent FM/IRQ boundary are recorded in
[CPU control confinements](cpu-control-confinements-v38.md). The native clear
and coherent archive now pass through normal Machine routing; complete
SIM-present cold Home remains open. The isolated evidence below is retained.

## Actual boundary — 2026-11-04

**CONFIRMED:** a fresh immutable-source local TEST SIM boot completes46 APDUs,
including native BCCH READ16, then reaches the uninitialized H16 read
`5800037A` at `080ED036`. The coherent boundary is CPU92,745,838/device104,270,920,
SP `40005C54`. The separate old OR1 owner is still unissued. One native logo
frame and zero host/native key events remain; this is not SIM-present Home.

The complete external archive is
`sim-cold-first-dsp-bit0-20261104-024500/pre-read.ppst`, SHA256
`b5da8a5b7567edc0cc5c47248a389a7e1c74ed22d0a58543f7845e07defa7727`.
RAM, SRAM, diagnostic and a complete normal archive comparison are beside it.
Its source manifest records no changes. The current CPU-authored mode byte at
`44378` is2, and the native leaf argument is2. An initial investigation message
transcribed the port as `5800077A`; that is **DISPROVED** by the archived address
and original instructions. The old owner's static `known_mode=1` snapshot
label likewise does not describe this different live byte.

The supplied C and existing analysis were searched before implementation.
As recorded in the [earlier OR1 evidence](opaque-dsp-bit0-control-evidence.md),
this unlocked leaf's bytes also occur at original-image offset `1996D0`, but
the C has no named representation of the leaf between `sub_199618` and
`sub_1996F8`. Neither that omission nor an unsuccessful literal search proves
a reset value, DSP producer or physical field meaning. Actual code and
execution determine this scope; reference C is not compiled.

## Raw liveness proof

| PC | Original effect |
| --- | --- |
| `080ED036` | H16 read into R1, zero-extended to32 bits |
| `080ED038` | Logical right shift R1 by1 |
| `080ED03A` | Logical left shift R1 by1 |
| `080ED03C` | H16 echo to the same port |
| `080ED03E` | Return through LR `080EFBB3` |
| `080EFBB2` | Reload the known MCU mode byte2 into R0 |
| `080EFBB4` | Call unchanged helper `08196AF8` |
| `08196AF8` | Replace R1 with the known literal `0006B244` |
| `08196AFA` | Compare known R0=2 with3 |
| `08196AFC` | Release boundary: source register and flags are clobbered |

**CONFIRMED by exhaustive original-instruction execution:** for every even or
odd initial halfword `x`, the only source-dependent effect is the same-port
write `x & FFFE`. All registers and NZCV converge at the release boundary;
there is no ordinary-memory write. The intermediate zero flag may depend on
the unknown upper lanes, but no branch observes it before the known compare.
The source word never determines an address or another port.

The observed interrupt frame belongs to the actually interrupted registered
L4 task, TCB `25BF4`, stack `24BF8` plus `FF8`, entry `081387B5`, saved SP
`25BEC`. It is not a manufactured SIM-task frame. The exact SRAM caller chain,
mode/callback state and live code remain guarded. Inherited unused registers
R7–R9 are sealed as observed, not replaced with guessed constants.

The persisted TEST SIM replay reaches the same mode2 caller, L4 task and
saved returns. Its preserved R2/R3 pair is `00002710/40005C5C`. The original
clear, echo and clobber instructions leave those registers untouched. Both
observed pairs are checked at entry and preserved through the clobber.

## Separate partial authority

`OpaqueDSPBit0Clear` is intrinsically off. Its first exact read admits an
opaque zero representative only while the finite instruction guard seals the
entire register/frame context. Initial port bits all remain unknown. Actual
Board and global store observations are both required before release.

The dedicated `record_bit0_control_clear` authority operation records only
bit0 as known0, with unknown mask `FFFE`. The other15 echoed bits are not
promoted. Generic reads still fail and the representative never enters the
fully known-word map. The old OR1 actor, its helper and its histories remain
unchanged; its exact reader is delegated without consulting this new owner.
Replay, another caller/width, a missing observation or a later unsupported
consumer stays diagnostic. No source history, task, queue, PC, flag or assertion
is patched, and no result, IRQ, acknowledgement or physical mode is supplied.

The constructor takes the external image and explicit ordinary-read, register,
authoritative snapshot/mask and partial-publication callbacks. Its standard
opaque instruction/store observer interface allows normal Machine integration
and complete state preservation without reconstructing a past read.

## Validation and limits

The new suite passes42 configured cases, including actual archived RAM/SRAM,
both store-observer orders against detached real SHERIF authority, all65,536
native input halfwords, wrong context/code/width, missing publication progress,
malformed state, strict generic readback and old-reader delegation. Isolated
arithmetic words and negative metadata doubles are explicitly tests, not live
DSP inputs. The combined new clear, old OR1 and SHERIF groups pass192 cases
without skips. Compile and whitespace checks pass.

**UNKNOWN/open:** physical meaning/initial contents of the port and DSP mode,
later consumers, and full current Machine/reset continuation after this new
clear remain outside those isolated component proofs until separately run.
