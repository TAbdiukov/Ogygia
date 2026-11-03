# Fourth native audio programming job

The unlocked image now executes one fourth FIR/configuration/AM callback/
operation/838 job after the third WT stop and its native cleanup. This is
CPU output confinement. It supplies no playback-control input, interrupt,
DSP completion, audio sample or physical analogue result. The next native
idle read at `081880E6` remains a separate input boundary.

## Classification and source

- **CONFIRMED, raw binary and complete runtime archives:** the native16-word
  copy, four MED accesses, AM6→7 enqueue/dequeue, original operation OR1 and
  configuration tail, nine parameter stores and final H16 `0838` output.
- **STRONG INFERENCE, matching-family C:** these paths implement upsampling
  coefficient programming, queued audio playback startup and a VBI reset
  notification. The supplied family source is explanatory, not compiled or
  treated as this exact binary's hardware specification.
- **EMULATOR POLICY, confined unknown lanes:** the existing operation bit0
  is known; its upper15 lanes remain opaque through the same-word OR1 echo
  until native code clobbers the register with the known configuration word.
- **UNKNOWN:** physical AFE operation status, DSP processing, notification
  delivery/readback/self-clear, acoustic output, physical timing and later
  programming jobs. None is supplied or marked complete.

The source image SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The external matching-family source is under
`se-research/mtktest/ mtktest --username qq413187589/N65/N65_V1/l1audio`:

| Source | Relevant bounds |
| --- | --- |
| `am.c:1366–1405` | `UPSAMPLE_FIR[16]`, then16 sequential coefficient stores |
| `am.c:1193–1205` | Function/argument enqueue inside the native IRQ-masked section |
| `am.c:1601–1603` | Dequeue, then call the captured function with its argument |
| `am.c:2947–3015` | FIR/configuration work, enqueue playback-on and flush the queue |
| `am.c:2892–2944` | Audio clock setup, ASP parameters, idle delay and `VBI_Reset` |
| `am.c:1138–1153` | Family `VBI_Reset` authors `0838`; `VBI_End` authors `0839` |

The raw copy reads32 bytes at `0823707E`, SHA-256
`2c552fa7a176dc22c785084a13fdc865d2de948429de40cff3794b9b3c194548`,
and authors H16 words at `681073B4..681073D2` using `080D97C4`.
MED then reads/writes the already authored `80400024` through
`900/100/100/900` at `080D8FDE/E6/E8/F0`.

The exact new callback slot is function `45BEC`, argument `45BF0`.
Original stores at `080D9F86/88/8E` author `08184AF9`, `20040`, producer7;
the `080D9F90` hook verifies the real commit. Consumer7 is authored at
`080D977A` and committed at `080D977C`. No token is created from a held7.

The original operation path at `0818459C` reads representative1 with known
mask1 and unknown mask`FFFE`, writes the same word at `081845A2`, then
reads/reasserts known`900` at `081845A4/B0`. Its exact instruction/register/
frame path reaches `08184B36` before opaque register tracking is released.
Both Board and global-store observations are required for both writes.

## Genuine execution boundaries

All following paths are beneath the external OT-208 `runs` directory. Each
`next-boundary.ppst` is a coherent archive before the named instruction,
not the later diagnostic RAM dump. Every staged integrated run reported
`source_changes=[]`. None introduced a new virtual hardware input.

| Run | Native boundary | CPU / device clock |
| --- | --- | --- |
| `fourth-fir-boundary-20261103-191633` | Before first FIR store `080D97C4` | `199056400 / 365880052` |
| `fourth-programming-med-20261103-193134` | FIR16 + MED4 complete; before enqueue store `080D9F86` | `199056559 / 365880211` |
| `fourth-programming-am-20261103-193858` | Actual enqueue7/dequeue7 complete; before OP read `0818459C` | `199058605 / 366029220` |
| `fourth-programming-operation-20261103-194822` | Original OP tail + fresh prefix9 complete; before `08184B86` | `199058664 / 366029279` |
| `fourth-programming-vbi-20261103-195241` | Actual fourth838 captured; before idle read `081880E6` | `199060484 / 366031099` |

Archive SHA-256 values, in the same order:

```text
2f4577f81f451d4f49a5253970861bb83da32525a2fde13207a402d286560b27
44788d8ad998e16821117733ab0143a503adf418a5fb41e505df5e17f734f90b
7760360d10d01de9c3804f3a126a350edd0a9bdca11d03e35d747ee1596e3ea4
7e5177544193938b56630bf996d7f6bebbe22b053843d0c6cfec89fb02fec1fc
ff24be3f14a714096489df8a4741355a23b2f53de6911ff187d56a031c2783f2
```

The actual enqueue's three accepted native stores occur at device clocks
`365880212`, `365880213`, `365880216`; its commit remains in kernel1894,
absolute SHERIF cursor55650. The real dequeue commits at device366029193,
kernel1894, cursor55654. Callback7 uses the original copied-frame caller,
native function/argument, AM7/7, flags `0001000000000000` and wrapped
register queue5/4 containing zero/FF/zero/FF.

The fresh prefix is:

| Address | Value | Native store PC |
| --- | --- | --- |
| `580003F8` | `2` | `08184B68` |
| `580003FA` | `40` | `08184B6A` |
| `580003FC` | `20` | `08184B6E` |
| `58000400` | `360` | `08184B74` |
| `58000246` | `8000` | `08184B7A` |
| `5800020C` | `A` | `080DA2E6` |
| `5800020E` | `A` | `080DA2EC` |
| `58000210` | `424F` | `080DA2F0` |
| `58000218` | `0` | `080DA2F4` |

These are actual continuous stores55655..55663, each with its real device
clock, following the native frame-control read. The213 fully known MCU
words hash to
`183a02e59c102eba29437bb5470e9c8db155ad00dc00adc4c468f379f28d6666`.
Other partially known words remain excluded from that map. Identical data
does not establish freshness; the accepted stores, absolute cursor and
fresh callback tokens do. The native838 is captured at device366029280,
kernel1894/cursor55663. By the following idle boundary the continuous
observed cursor is55698; the publication proof retains its original55663.

## Finite owner and archive contract

`NativeAudioProgrammingCycle` owns only serial4. Its FIR and operation
leaves reuse the exact already tested copy and opaque-register algorithms.
The first accepted FIR store establishes the new request. The request,
three enqueue stores, actual enqueue/dequeue commits, OP records, prefix
stores and838 proof are distinct histories. Missing stores or cursor gaps
remain diagnostic; neither queue RAM nor an existing coefficient/map value
can reconstruct a token.

Admission binds the actual third-stop native state2, third confined37E
clear, completed analogue shutdown serial3 and ledger3 representative1C
with known mask1F/unknown`FFE0`. It preserves earlier3FIR/2MED/2OP/3VBI
records and all spent initial/stop/tone inputs. Only the older MED owners'
derived view of their shared configuration latch is normalized for hashing;
their captured transactions remain unchanged. Native Wood_mid asset84,
null channels, MED/callback frames, source bytes, copied caller and code
windows remain mandatory.

The snapshot exposes fixed `cycle_serial`, `phase`, `completed`,
`captured_native_request`, `fir`, `med`, `operation`,
`captured_am_enqueue`, `captured_am_dequeue`, `prefix_stores` and
`captured_notification` fields. All stage fields exist from construction.
The838 proof binds request/enqueue/dequeue/FIR/MED/OP hashes, immutable
predecessor/analogue/third-stop hashes, actual prefix/cursor/full-known-map
proof, retained authored MCUcontrol3 and real publication clocks.

The complete archive restores the shared AFE backing alias for both leaves,
the operation's owning aggregate reference, hooks, absolute cursor and all
earlier native histories together. An archive missing a stage field is
rejected. Normal loading does not execute firmware or create a request.
Future tone input remains disabled in these historical archives.

## Validation and remaining boundary

The implementation's initial complete-stage suite ran **102 passed,
0 skipped** using the external unlocked image and the four genuine source
archives. It includes original native FIR/MED, enqueue, OP and838 opcode
execution; strict defaults; cold-bus filtering; accepted-write gaps; wrong
width/caller/frame/code; stale/missing/transposed queue and prefix history;
retained prior records; and no ordinary-memory or unknown-mask promotion.
The final suite, including normal prefix loading and completed-job archive
roundtrip/alias/missing-stage checks, ran **109 passed, 0 skipped** in53.92s.
The roundtrip executes no firmware and verifies the entire CPU/device/history
comparison as well as both AFE aliases and the operation's aggregate link.

The integrated final boundary is the firmware's next idle read. Strict
continuation diagnoses that read through the retired previous owner;
this CPU-only job provides no idle0, start2, request age, sleep event,
fourth stop or later programming credit. A separate freshly observed and
explicitly selected input owner is required to proceed. Firmware-generated
Home is subsequently confirmed by the separate
[actual End-return capture](native-end-home-return.md), after native queued
outputs and the independently guarded first Sleep2 return/start2. That later
GUI result supplies no physical audio or DSP completion.

Firmware, reference C, archives and runtime captures stay external. The
reference C is not compiled. All work remains uncommitted under the user's
commit pause.
