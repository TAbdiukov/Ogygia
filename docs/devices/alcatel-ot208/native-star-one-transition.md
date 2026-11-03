# Native `*1` editor transition

## Current evidence — 2026-11-03

**CONFIRMED:** the external ALNL1 unlocked firmware rendered the native editor
text `*1` during the headless run `native-star-one-20261103-181521`. The run
finished without a trap at CPU admission **199,019,062**, device tick
**365,609,198**, native frame **30**. UTF-16 RAM at `0000735C` contains
`2A 00 31 00 00 00`; both native screen-history halfwords at `000712C6` are
`36ED`.

This is a firmware-generated visible transition. It is **not physical host-key
acceptance**. The final continuation injected no new contact: a released digit1
contact from the earlier headless experiment was already pending in its genuine
saved state. No desktop input, guest patch, fabricated message, direct callback
or missing-history reconstruction was used.

## Native input and pixels

The released matrix history has exactly six edges: boot contact6 down/up, Star
contact7 down/up, digit1 contact11 down/up. All contacts are released, the three
cached matrix banks are `FFFF`, keypad status is0, and no contact IRQ remains
pending. The two new callbacks execute through the original native dispatch:

| Native code | Kind | Handler | CPU admission |
| --- | --- | --- | --- |
| 1 | 0 | `08031C65` | 198,658,447 |
| 1 | 1 | `08031C71` | 198,747,353 |

The earlier Star/editor-replay callbacks remain code18/kind1 at `08027EC1` and
code18/kind0 at `08065C6D`. They do not describe the new digit callbacks. The
`08031A65`/`08031A71` addresses in the initial progress summary were transcription
errors; the actual diagnostic and trace contain `08031C65`/`08031C71`.

Frames28/29 retain the prior Star canvas. Frame30 follows both new callbacks and
contains `*1`. Its 32,768 RGB565 bytes exactly match RAM
`00059CE0..00061CDF`; decoding that RAM matches the exported PNG. The native
descriptor uses a128×128 source, byte stride256, control0 and a128×110 transfer
ROI. The full native canvas has:

| Artifact | SHA-256 |
| --- | --- |
| RGB565 | `e6f19a1e1b4c69730e8483e353c724a1d8f409e73527eb2a1f6dee715306cf8d` |
| RGB888 | `814362ade4a7e7d9d971a7b40783bfb3ca89abf81c1abbcd7e5f1f49a3cc8b2a` |
| PNG | `5120d7d8ee4ae9e3e6d0f2024225abc636365866243e347ad71e381f6655e396` |

The body-region dark-pixel count changes from64 to148, with new bounds
`[93,80,118,102]`. These metrics supplement the native text, callback and pixel
evidence; they are not a replacement for them.

## Finite inputs and preserved ownership

The separately selected second-keytone policy supplies its one idle0, observes
the actual MCU1 store at SHERIF write ordinal55033 and its retained1 poll, and
observes native Sleep2 from kernel1868 to1870 before its single test2. The queued
analog zero and later FF are actual H16 MCU outputs at `080D8EAA`; both bind the
same request and sleep-call hashes. The FF additionally binds the accepted zero
record and the actual later SHERIF cursor55060. Their source histories remain
preserved. Current analog low5 control bits are known `1F`; the upper11 remain
unknown (`FFE0`). No full-word analog readback or physical power completion is
established.

Earlier spent budgets remain initial-audio1, first-WT7, first-keytone2 and
second-WT7. The receive-job provider remains at8208 words, and all2740 captured
DSP commands remain pending. This transition establishes no physical sound,
DSP algorithm execution, recovered timing, new hardware result or later-input
authorization.

## Coherent archive and validation

External artifacts remain under
`C:\Users\Tim\AppData\Local\w5200emu\ot208\runs\native-star-one-20261103-181521`.
The final run resumed the complete archive from
`second-keytone-zero-20261103-175828/next-boundary.ppst` (SHA-256
`90aceb5921b698e543f0f08a956e0ee6cf2dc4ab4b40fcbc9f884df06840e1da`).
The resulting `star-one.ppst` is6,719,938 bytes, SHA-256
`18191168fe1d1dea7aa37c24ed89ae6d1b2229c51bf0bd7d7f1d6777f9003973`.
Its source manifest records `source_changes=[]`, no guest patches, no history
reconstruction and no new injected contacts. Historical source identities are
retained in that manifest; later implementation changes need not match those
old source hashes.

`tests/test_ot208_native_star_one.py` checks the artifact hash chain, native text
and callbacks, released matrix, pixel source/decoding, exact request/wait proofs
and spent budgets. It loads the real archive through the normal loader using
the diagnostic's historical profile settings, compares CPU and captured RAM,
then saves/reloads and compares the complete state with the shared state
comparison helper. Both copies execute the same short256-instruction native
continuation with equal CPU, ordinary memory, device clocks, ownership graph,
callback bindings and budgets. No contact is introduced by that regression.

Configure `OT208_UNLOCKED_FIRMWARE` and `OT208_NATIVE_STAR_ONE_RUN` to the external
inputs, then run:

```powershell
.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot208_native_star_one.py -q
```

Validation: **15 passed, 0 skipped**. Firmware, runtime pixels and archives remain
external. The commit hold and prohibition on desktop automation remain in force.
