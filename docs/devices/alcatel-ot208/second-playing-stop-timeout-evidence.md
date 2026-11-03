# Second playing-stop timeout after native STAR

## Actual boundary and capture

The normal window run rendered the native number editor and visible `*`, then
later stopped at the firmware's assertion entry `081D3EAC`. The complete external
capture is
`runs/physical-star-20261103-131613`, containing matching diagnostic, low RAM,
SRAM, reset window, native frames and the append-only input/assertion trace.

| Evidence file | SHA256 |
| --- | --- |
| `diagnostic.json` | `ad6543150271dfc985741d73a94b65cc6bf2500d12e284cbdcff74901efd0d94` |
| `physical-launch-source-observation.json` | `e560550c227ccf7b9bd4ba383cea99a0b3ae09a59ddea946a674fdc7be72d7bb` |
| `physical-ready-observation.json` | `3d8d386610b6f9faf81197dace37f14a314d82c4870279a39f070a372e51b8c9` |

The launch-source observation was sampled **after process launch during
startup**, not before reset. It records equality with the complete reset
capture's source identity and native helper hash. Its arguments select the
normal window and `lcd,input,assertion` trace; desktop input automation is false.
This observation must not be relabelled as a pre-reset source manifest.

**CONFIRMED runtime:** CPU199209746/device391630834, `PC=081D3EAC`,
`LR=0821AE77`, `SP=27FBC`. Actual arguments are
`[0,082482D8,2019,1]`. Registers R4 and R6 are both200; R5 is12748 and R7 is1.
The native handle bytes at12748 are `03 01 01 64`: state3 and stop flag1.
The saved return at27FE0 is080E90E1, with outer returns081B5EA9 and0810BEC9.

## Exact native instructions and reference search

The unchanged stop helper dispatches the playing-state case to:

```text
080E90CE  STRB R0,[R4,#1]       ; native stop flag1
080E90D0  MOVS R1,#200          ; actual playing-stop retry budget
080E90DA  ADDS R0,R4,#0         ; handle12748
080E90DC  BL   0821AE48
```

The called helper retains the native timeout:

```text
0821AE54  LDRB R0,[R5]
0821AE56  CMP  R0,#2
0821AE58  BEQ  0821AE84         ; only native state2 exits
0821AE5A  CMP  R4,R6
0821AE5C  BLO  0821AE76
0821AE6A  ADDS R3,R7,#0         ; argument1
0821AE6C  MOVS R0,#0
0821AE6E  LDR  R2,[PC,#18]      ; literal2019 at0821AE88
0821AE70  LDR  R1,[PC,#18]      ; literal082482D8 at0821AE8C
0821AE72  BL   081D3EAC         ; captured Thumb LR0821AE77
0821AE76  MOVS R0,#2
0821AE78  BL   081D4458         ; native sleep2
0821AE7C  ADDS R4,#1
0821AE7E  LSLS R4,R4,#16
0821AE80  LSRS R4,R4,#16
0821AE82  B    0821AE54
```

Thus this is the second native playing-stop wait reaching its count200 while
the object is still3. It is not an unsupported MMIO access or an unknown key IRQ
route. The filename literal resolves in the actual unlocked image to
`..\lc_6223\l1audio\jsmf.c`.

**Disproved transcription lead:** the initially supplied address08248CD8 would
point into unrelated AT-handler text. The captured numeric argument136610520
and actual literal both convert to **082482D8**. The apparent ATHandler link
came from that transposition and supplies no evidence about this assertion.

The supplied original decompiled C corroborates the same shape:
`sub_E90F0`, lines252196–252228, sets the playing stop flag and selects200;
`sub_21AC28`, lines574028–574042, tests state2, asserts at its limit and sleeps2
between checks. Original-image addresses differ; actual unlocked bytes and
runtime values take precedence. Neither C is compiled into the emulator.

Matching-family `l1audio/jsmf.c` names the corresponding routines `JSmf_Stop`
and `smfWaitDsp`. That version uses80 for its playing-state timeout, so it
corroborates purpose without replacing the observed native budget200.
Family `l1audio/dspsyn.c` describes the separate native tick/task path that
processes stop commands and eventually calls the end handler. It does not
establish a new external DSP input or completion.

## Preserved first-stop history and current limit

The first bounded stop owner still retains exactly one original request,
seven issued notifications, seven completed native tick events and the native
state2 observation for **that earlier stop**. Its first notification history
is unchanged. The later native open first invalidated the old request with its
own stop-byte0; this subsequent playing-stop store1 at080E90CE is now the latest
invalidation. It does not reset the owner or grant another seven notifications.

The separate keytone policy has spent exactly its approved idle0 and post-wait2
for the genuine new MCU request1. Those inputs likewise do not provide later
playing-stop completion. At the new assertion the synth head/tail bytes remain
`00/00`; the registered notification19/HISR/task handlers remain installed.
Ordinary RAM has not performed the required subsequent native state2 store.

The visible native STAR result remains established: the two recorded MMI
dispatches are code18/kind1 through08027EC1 and code18/kind0 through08065C6D.
The latter is the editor's native replay, not a physical-release callback.
The later unsupported audio-stop boundary limits continued interaction; it
does not erase the earlier native frame or prove physical DSP/audio operation.
No additional virtual reply or notification has been approved for this later
stop. No assertion, state byte or return value is changed by this investigation.

## Input chronology and physical-key scope

The trace orders boot contact6 press/release, contact7 press, the seven
first-stop notifications, contact7 release and the two native STAR dispatches.
It then records two contact21 press/release pairs before the assertion. The diagnostic
key ring is consumer3/producer6, retaining the driver0A pair followed by the
driver0B pairs; the new down processing has not returned to drain all events.
These contact records alone do not identify a physical keyboard source.

After the `native_firmware_assertion` event, the append-only trace records host
scancode41 and then scancode60 (F3). Their corresponding contact callbacks run
with the CPU already stopped at081D3EAC. The diagnostic/RAM snapshot belongs to
the assertion boundary; the window can append later host events without any
further guest execution.

There is no preceding host-scancode envelope tying the earlier native STAR to
F3. Its earlier contact7 input may have come through the window's mouse path;
the trace does not establish that attribution conclusively. **Physical F3
acceptance remains unverified.** The post-assertion F3 events cannot be used as
evidence of a firmware key event or visible transition caused by F3.

This work inspected the captured binary, RAM, trace, decompiled C and family
sources only. No process execution, cursor action, input, source change or Git
mutation was performed as part of the investigation.

## Genuine saved-state replay, 2026-11-03

The subsequent headless run `second-stop-from-state-20261103-160806` loads the
complete native Star archive from
`cold-unified-nosim-state-v2-20261103/uninterrupted-star/star.ppst` rather than
reconstructing a phone from diagnostic RAM. Its seed SHA256 is
`21e1ce340a0feddf560aad6b36b9f457e18604e8c13f667a6442c64f3254616c`.
After two million further admissions without another playing-stop, an internal
digit1/contact11 down takes the unchanged native route back to the stop helper.
This is a headless matrix-contact experiment, not physical keyboard acceptance.
No new external DSP input, guest patch or native callback shortcut is supplied.

**CONFIRMED runtime:** the real one-byte stop store is captured before and after
execution at080E90CE/080E90D0. Pre-store CPU198617031/device361375964 becomes
CPU198617032/device361375965 on commit, with the native frame SP27FE4. Object12748
changes state3/stop0 to state3/stop1. The synth ring is00/00 and its native
control words at6B578 are1/0/6/0. The audio queue at45BAC has producer/consumer3/3,
distinct from the first stop's1/1. Both boundaries are saved as genuine complete
archives; neither imports missing request history. This first replay leaves
contact11 held and reaches the same assertion; its exception path does not
retain the loop-iteration list. The independent released replay below supplies
that missing observation without relabelling it as part of the first capture.

| Actual archive | SHA256 |
| --- | --- |
| `pre-store.ppst` | `7505a7eb5962f00341868a493ed0d413ba1b697145f8a4636442e1f03b9f274d` |
| `committed.ppst` | `eba6203df31b3063f971673a8ccdd4517aad804325eb84c41194b048929a2ad6` |

The separate `second-stop-release-replay-20261103-161154` loads that committed
archive and releases contact11 once through normal `set_contact`. It publishes
no additional virtual hardware reply or interrupt. The normal keypad path
requests its existing interrupt; the release reaches the native ring while the
second stop remains pending. The script records every actual visit to0821AE76
and writes its observations even when the unchanged firmware assertion raises.

**CONFIRMED runtime:** there are exactly200 native Sleep2 iterations, with
R4=0..199, R6=200, R5=12748 and state3/stop1 throughout. Kernel ticks advance
1865→2263, two per recorded iteration. The first visit is CPU198620109,
device361379042; the last is CPU199734140/device424910823. The final assertion
is at CPU199739747/device425230834, PC081D3EAC/LR0821AE77, with R4=R6=200 and
arguments0/082482D8/2019/1. The native literal still names
`..\lc_6223\l1audio\jsmf.c`. This independently confirms the existing native
timeout and **disproves a held contact as the reason this stop cannot finish**.

The final matrix is released, edge count6 and key-ring consumer/producer03/04.
The two retained Star MMI callbacks predate this replay; no further callback or
key-caused UI transition occurs. Frame27 retains the native `*` canvas, with
RGB565 SHA256
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
Saved RAM, raw canvas and PNG agree. The earlier first-stop owner still records
exactly seven notifications/completed ticks and its earlier state2 observation;
the keytone policy still has only one idle and one start reply. None of those
spent inputs completes this new stop. The old state2 flag is historical and is
not evidence that the second stop reached state2.

| Released replay evidence | SHA256 |
| --- | --- |
| `diagnostic.json` | `3fe962948edd3f69ed9e5d128dc3c1f8a20911598aaf75f03fb6f95aa7735a08` |
| `native-wait-iterations.json` | `66a0eb7ba5fcf714b6ef9e84f18ebc5210519d8a7ee30ce3e2af1c994cd027fa` |
| `trace.jsonl` | `008e419a275fceafabd613b304039a3b59632a22d6b95dc009eab917c81b0f87` |
| `execution-source-manifest.json` | `19d19694ef36773019126a2a301d8793cf59950d8aaefaa777f04ee1582cf55a` |

All emulator source hashes remain identical across each run, and the released
replay's script hash is unchanged before/after execution. Firmware stays
external. No cursor/focus/OS-key automation, source patch during execution,
commit or push occurs. Physical keyboard acceptance, general audio completion,
further key transitions and SIM-present Home remain open. The configured
`tests/test_ot208_second_stop_capture.py` checks the real saved-state provenance,
all200 iterations, unchanged finite budgets, release/queue state and native
frame evidence; it does not claim that this diagnostic blocker is resolved.
With `OT208_SECOND_STOP_CAPTURE` selecting this released replay and the external
unlocked package configured, **six checks pass, zero skips** in0.85s. The binary
check reads the actual assertion literals and filename from that hash-guarded
external package; the reference C is not compiled or embedded.
