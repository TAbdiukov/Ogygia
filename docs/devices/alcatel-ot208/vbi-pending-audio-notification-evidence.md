# Pending native VBI audio notification

## Request capture and limits

`VBIPendingAudioNotification` captures one native halfword `0838` output to
`80320004` at `08184B86`. Its intrinsic default is disabled. This is a pending
MCU-authored notification, not evidence of delivered DSP/MCU interrupts,
completed reset, audio samples, DSP processing or acknowledgement. All
readback and later notifications/retries remain diagnostic.

**CONFIRMED runtime:** the complete external checkpoint
`runs/cold-unlocked-bounded-gaps-20261103/afe-start-to-vbi-request-checkpoint`
has diagnostic SHA256
`04833c3058215b772082def86bb7ab6688a6915d5e4c739dad56784e81a5a0f2`.
At CPU184997352/device199312008 its pending store is H16 `0838@80320004`,
PC `08184B86`. Operands are `R0=0838`, `R1=80320000`, `R2=R3=000A`,
`R4=0360`, `R5=2`, `R6=R7=0040`, `SP=40005C14`, `LR=08184B83`.
The earlier [AFE start request](afe-pending-audio-start-evidence.md) remains
pending, with its one native configuration read900/reassert900 complete.
Frames3, native-key count0 and2220 pending receive commands remain separate
evidence; this request does not establish Home or key acceptance.

The checkpoint includes matching low RAM/SRAM, `native-vbi-context.json` and
the actual fully known MCU SHERIF map in `sherif-authored-words.json`.
The latter file's SHA256 is
`d1ef67efc937335fb9c2da9ad7779f87d9b3d497e367036dd53a16c23142e0339`.
Its202 authored words reproduce the authoritative snapshot's full-known-map
digest. No supplied image, C file, capture or authored-word fixture is committed.

## Binary, C and source evidence

**CONFIRMED raw:** native callback `08184AF8` first requests AFE audio start,
then takes its argument-type2 path through `080D92B4`, the existing WTDMA
power-output helper. It publishes the following nine MCU SHERIF words:

| Store PC | Address | Authored halfword |
| --- | --- | --- |
| `08184B68` | `580003F8` | `0002` |
| `08184B6A` | `580003FA` | `0040` |
| `08184B6E` | `580003FC` | `0020` |
| `08184B74` | `58000400` | `0360` |
| `08184B7A` | `58000246` | `8000` |
| `080DA2E6` | `5800020C` | `000A` |
| `080DA2EC` | `5800020E` | `000A` |
| `080DA2F0` | `58000210` | `424F` |
| `080DA2F4` | `58000218` | `0000` |

The last four outputs are produced by unchanged `080DA2DC`; its selected
type2 ROM row at `082370AA` supplies the first three values. Notification
`0838@80320004` follows immediately. The helper's next ordinary-memory
operation ORs10 into the audio-manager state at `45BAC`; it then returns
through the dispatcher. That ordinary state change is firmware work and is
not synthesized by this owner.

The supplied original decompiler `sub_184E18`, around lines416869–416921,
corroborates the type branch, nine parameter outputs, notification and state
update. It remains supporting evidence; actual raw order governs.

**CONFIRMED primary:** the supplied MT6223 Rev2.10 map, printed page40,
identifies SHARE2 at `80320000` as an MCU-DSP shared-register interface.
It does not establish this port's full physical read/write behavior.

**STRONG INFERENCE from matching family source:** `l1audio_def.h` lines851–857
names `SHARE2+04` as the MCU-to-DSP Interrupt1 register for a chip selection
including MT6223/MT6223P. `am.c` lines1138–1146 defines `VBI_Reset()` as
`0838` written to that port; `AM_DSP_AudioPlaybackOn`, lines2892–2943,
performs the matching parameter/idle-delay outputs, notification and state
update. The argument fields are raw type2/encoded0040. Related family constants
identify melody16K and encoded32kHz sampling;0040 is not a recovered volume.

**UNKNOWN:** physical port readback/reset value, self-clearing/strobe behavior,
DSP interrupt vector/delivery, recipient processing and response protocol.
The software name does not prove a physical reset or make the port readable.

## Guarded implementation

The constructor requires the exact external unlocked image and callbacks
`memory_read`, `registers`, `afe_start_snapshot`, `sherif_snapshot` and
`sherif_words`, with `enabled=False` intrinsically. `sherif_words` returns the
authoritative owner's detached fully known map; no guest MMIO read is issued.

Only the exact first H16 `0838` store at `08184B86` is admitted. It requires:

- Relevant native operands and caller SP/LR, the original live callback,
  idle helper/table, WTDMA helper and dispatcher bytes.
- The first consumed audio queue entry with packet `00020040`, callback
  `08184AF9`, producer1/consumer1, initial manager state0 and saved dispatcher
  frame. Unrelated interrupted registers and unused stack locals are not pinned.
- The actual pending AFE start record plus its single completed900
  read/reassert, with authored operation word1 still pending.
- The active authoritative SHERIF snapshot, a matching full-known-map digest,
  the exact ordered last nine native output records and their fully known
  current payloads. Retained values alone cannot substitute for that prefix.

Failed guards do not create a request. The captured request retains a detached
bounded proof of the nine outputs. No AFE/SHERIF word, queue, filter, CPU state,
clock or interrupt owner is mutated. Notification readback is diagnostic even
before the first request; a pending request retains its read/retry guards if
capture is subsequently disabled. Other ports delegate to existing owners.

Playback control `5800041C` remains unowned here. A historical native zero
would require its own actual provenance; neither reset0 nor later DSP-ready2
is inferred. The later native request1/poll2 exchange remains essential and
diagnostic without separately established response behavior.

## Validation

The new component/native suite passes96 checks with zero skips. It covers
default-off behavior, exact widths/values/ports/PCs, caller/queue/code/AFE
provenance, complete ordered SHERIF prefix and matching word-map proof,
failed-token atomicity, unknown readback, retries and disabled pending guards.

The external native regression loads the actual captured RAM/registers and
authoritative202-word map, executes the original notification store and
unchanged callback through return `080D977E`, and observes only the one APB
output and firmware's ordinary AM-stateOR10. All2220 captured DSP requests
remain pending; it supplies no interrupt or acknowledgement.

Root's three separate Machine integration checks pass with zero skips,
including exact Board routing, strict fallback and preserved actual AFE,
SHERIF, RAM, IRQ and pending-request state. The focused total is99 passes.
The combined component/Machine, predecessor AFE/bypass and SHERIF regression
union passes341 checks with zero skips in18.52 seconds. Compilation and
whitespace checks pass.
External evidence variables are `OT208_UNLOCKED_FIRMWARE` and
`OT208_VBI_CHECKPOINT`; absent evidence skips rather than passes. No desktop
or cursor action is part of these checks.
