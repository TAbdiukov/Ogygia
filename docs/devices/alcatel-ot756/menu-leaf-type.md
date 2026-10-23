# Native menu construction and physical navigation

Native126 renders the original icon menu with Phonebook selected after public
Select input. Native127 subsequently routes physical directional and Back
contacts, changes selection and returns to the standby/Home view. Native128
admits the Games request and enters its native initializer; native129 completes
another 10000 ordinary opportunities without a trap, but initialization and
Java/game execution remain unverified. No second Select is supplied. The 59 new
and 68 historical selected checks pass; full regression remains deferred.

## Observed boundary and evidence classification

Native125 receives a physical Select contact through original source 2,
scan/client messages `1680`/`1684`, logical key `12`, UI key `0D`, and the
selected family-28 callback's actual return. It later stops at original
`03E10508`, reading halfword `033D0D38`. The captured PC/LR/SP are
`03E10508`/`03E105D3`/`00036B18`. That completed run establishes the native
fault, not a physical RAM boundary or a successful menu transition.

**CONFIRMED instruction behavior:** the current record's first-child field
is `FFFF`. The original code multiplies it by 16, adds the table base and reads
the computed record's type at offset 8 without first rejecting the sentinel.
The effective address is `032D0D40 + FFFF*16 + 8 = 033D0D38`.

**TENTATIVE physical interpretation:** the value returned by a real handset
for that out-of-table lookahead is unknown. Larger RAM, an address alias, bus
open value, undocumented padding and a firmware assumption have not been
established. No physical memory size or electrical behavior is inferred from
this fault.

**Explicit virtual policy:** `ot756-native-menu-leaf-child-type-zero-v1`
returns type zero only for the guarded native no-child lookahead. This is a
bounded compatibility guess. It supplies neither a function result nor an
application flag, callback, return address, menu tree or GUI event.

## Original code, mappings and static lifetime

The supported raw image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses and instruction operands below are hexadecimal unless stated
otherwise. Menu positions, item/action indices and work counts are decimal. The pinned code/pool spans below lie in ROM mapping
`[03800000,04000000)`, backed by raw offset `800000`; each span is translated
through that mapping. This does not establish a general `03xxxxxx` alias.

| Original bytes/site | Established role |
| --- | --- |
| Runtime `[03E10030,03E1009E)`, raw `[E10030,E1009E)` | In-place resource-table setup |
| `[03E10058,03E10066)` | Set byte count to decimal 6400, resource `6304+6=630A`, destination `032D0D40`, call `03E14CEC` |
| Literal pool `[03E103E8,03E10408)` | Resource/count/destination constants, including fixed menu-table base |
| Resource `630A`, raw `[817B2C,81942C)` | Initial 6400-byte table, 400 records of 16 bytes |
| `[03E14CEC,03E14CF4)` | Original PUSH/BL `03B35E70`/POP resource-copy bridge |
| Reset pair `[03B6ADF0,03B6ADF8)` | Static clear interval `[032A680C,033C12E0)` contains the whole table |
| Reset ARM loop `[03B6AE60,03B6AEB4)` | Subtract end/start and invoke the existing copied zero helper |

The table occupies `[032D0D40,032D2640)` in existing ordinary writable RAM.
It is a fixed reset-cleared resource-filled buffer, not an allocator-owned
pointer. Native records may change, so the endpoint does not compare the
entire live table against the initial resource bytes. `static-buffer-proof.json`
records the exact raw bytes and hashes; its initial resource-table SHA-256 is
`b0942e3c64a19fc237437d747f91329da7b37d9dfbd0dafbae8afd7c68bcc1f7`.
These 400 sixteen-byte menu items are distinct from the native pool of 50
twenty-byte resource-handle descriptors at `031635A0`.

Original `03E104A2` pushes five registers and subtracts `44`, creating an
inner frame of `0x58` bytes. `03E104E4` initializes `[SP+40]` with the selected
record pointer. `03E104E6/E8` load its qualifier/type into R6/R5.
`[03E104FE,03E1050A)` reloads that pointer, reads child at `+2`, shifts by four,
adds the table and issues the faulting `LDRH`.

`[03E1050A,03E10514)` recognizes child types `36` or `10` and may replace R5.
Virtual zero avoids both cases. `FFFF` would take the same local path:
`03E10514` reloads R1 and `03E10516` replaces comparison flags. This is a
binary argument for local prefix convergence, not evidence of a physical
read value. The separate native126 result below establishes the observed UI
progress under the selected virtual policy.

## Bounded endpoint and rejected alternatives

Only the exact halfword read at `033D0D38` is available, at original
`03E10508` in Thumb SVC state with no halt, pending operation or bus lease.
The whole page `[033D0000,033D1000)` is a strict Board device mapping so every
other access remains diagnostic. It has no ordinary RAM descriptor, writable
storage, backing blob or added scatter region.

Admission reproves the supported image and four original code/pool ranges,
the fixed table's ordinary RAM extent, native TCB-pool geometry, current TCB
and complete aligned `0x58`-byte stack frame. `[SP+40]` must be an aligned member
of the 400-row table, disjoint from that stack and TCB. Its live child must
be `FFFF`; already-loaded R5/R6 must match the current record. R1/R2/R3 must
match the exact computed address/index/base. Caller LR, live R10, application
identity, saved register contents and historical stack depths are opaque.

Wrong site/state/width, other children, changed operands, foreign ownership,
modified code/literals/image, invalid table permissions or aliased frame/row
fail before a value is supplied. No write protocol exists. The original
architectural store bridge owns failed-write pending/transaction diagnostics;
the endpoint does not clear or replace them. The endpoint itself changes no
guest memory, registers, flags, clocks, IRQs or persistent component state;
the original LDRH consumes its returned operand.

## State and focused validation

There is no new saved component, field, default or migration marker. One
configuration-policy key identifies the virtual response. The exact preceding
27/16 historical prefixes remain intact and one complete preceding core is
appended, giving 28/17. A replacement maps the device normally; save/load must
not read it or serialize it as RAM. Old and current identity tests retain
unrelated keypad/SIM ownership and reject a forged page blob before writes.

The new controlled endpoint fixtures use original prologue/LDRH/comparisons,
declared table/TCB/stack/action-selector inputs, opaque R10 values, sparse
proof reads, local zero/FFFF comparison, state boundaries and real
architectural write-bridge rejection. They do not replace callbacks or alone
establish a complete menu traversal. The two selected reports below contain
127 distinct passing identities with zero failures, errors or skips, on their
first attempts. This is focused coverage; full regression remains deferred.

| Report under `artifacts/shared/ot756-port/` | Scope/result | Host seconds | SHA-256 |
| --- | --- | ---: | --- |
| `ui-leaf-focused-20261023-053.json` | 42 endpoint + 17 state: 59 PASS | 53.033348 | `fc273797842273632491f27f13e969e73a90b2806c3c115931e04721c43c745e` |
| `ui-leaf-historical-20261023-054.json` | Explicit historical catalog/archive selection: 68 PASS | 87.867421 | `6779b1f88ed25cfb6b86bba944d1bc0ea0f7116399d4421427b3fec9c2fcdfbd` |

Both reports preserve exact commands/selectors, external image path, source
pins and XML identities. Their executable/test fingerprints are unchanged
before and after each run:
`9adbf9d38dba5eb554411f61405195d0f5a6a306dfc9284c388e42785484de85`.

## Native126 input: original icon menu

Both legs normally load the same inserted-SIM native124p12 checkpoint used
for native125, with no reset or presence change. The input uses the existing
public Select contact API before opportunity 1 and releases before opportunity
7 after an actual native press-router witness. No guest event, menu flag,
callback result or LCD pixel is injected.

Native126 input completes all 3000 requested opportunities with recorded
`BUDGET_EXHAUSTED` / budget exit 2, no trap and no finalization error. The
PowerShell execution wrapper reports outer exit 1; this is not described as a
full-boot process PASS. Final work is opportunity 144992, 145000000 requested
instructions,
44766059 instruction entries, 5655 IRQ entries and 4639744 board ticks. Its
executable/test fingerprint remains the same `9adbf9d3...` value as the
focused reports. Two actual source-2 handlers, press/release routing and the
selected family-28 event-0D handler/consumer remain observed.

The assessed 128-by-160 native GRAM projection shows a new icon grid, with
Phonebook as its title and its center icon selected. This is
original menu rendering reached after physical contact input under the
virtual leaf-type policy. This native126 result alone does not establish that
Phonebook has opened or that navigation/Back works; the separate native127
results below assess navigation. Physical panel wiring remains unknown.

| Ignored artifact under `artifacts/devices/alcatel-ot756/` | SHA-256 |
| --- | --- |
| `native-physical-select-input-126/run-manifest.json` | `9bc83578cc79dd91c802820ee04b1345eba259ca70bbb3d3f94e4a6c2e8e4628` |
| `native-physical-select-input-126/lcd.png` | `68139ba9536d7071df129ab9655039c83a60bd2af83ea1f8853b4ec8db9db437` |
| `native-physical-select-control-126/run-manifest.json` | `c12746f001573f705e95367a718d5e1c72b5d0eb390bac22d1cb60db40b45b42` |
| `native-physical-select-control-126/lcd.png` | `22c4478bf557421c471ea8f7ca7811f846e95410006bf1279043fc4c46c0ca6b` |

Control also completes all 3000 opportunities normally, without a trap or
finalization error, and stays on the standby/Home display. Both legs finish
at opportunity 144992 with 145000000 requested instructions, epoch 144992
and 4639744 board ticks. Native work differs: control has 45233349 instruction
entries / 5653 IRQ entries; input has 44766059 / 5655. Both have stable
`9adbf9d3...` fingerprints. Equal requested work/device epochs do not establish
CPU, graph or trace equivalence; there is no FPS claim.

## Native127: directional selection and return to standby

Both legs normally load the same native126 input checkpoint and request 5000
ordinary opportunities. Both complete the budget without a device trap or
finalization error, at opportunity 149992, 150000000 requested instructions,
4799744 board ticks and epoch 149992. Their executable/test fingerprint remains
`9adbf9d3...`. Input and control have different native instruction/IRQ counts;
this is equal requested work, not a full-state or speed comparison.

The input uses public Right (`14`), Down (`0D`) and Back (`10`) contacts. Each
has actual native `1680` press and `1684` release routing. Original translation
maps these logical contacts to UI `13`, `11` and `0E`. Closed checkpoints show
selection `4 -> 5 -> 8`, with original callbacks `03DA507B` and `03DA4FE9`.
At checkpoint p8 (opportunity 146992), the root stack has changed from
`[0,1,2,5]` to `[0,1,2]`: root 5 has popped and top root 2 again owns descriptor
28/family 28. Retained menu selection/depth values are not active-root proof.
The final input LCD shows standby/Home; control remains on the icon menu.

The runner's 750 quiet opportunities after each release are an input-schedule
wait, not a GUI-settled predicate. Intermediate captures labeled after-right,
after-down and after-back still show Phonebook, Messages and Quick access;
selection/root changes precede these LCD updates. Those images must not be
attributed directly to the immediately preceding key, or interpreted as proof
of one-key-late admission. The final root and LCD witnesses establish return.

| Ignored artifact under `artifacts/devices/alcatel-ot756/` | SHA-256 |
| --- | --- |
| `native-navigation-input-127/run-manifest.json` | `8c592f7d7ab79b05ae694dc460207edabdcbe6985591ff6458b0cfe04ec4d114` |
| `native-navigation-input-127/lcd.png` | `4d9871009ad787f3be6273e67e521ab69ae9f1c00b51e03ade5a191949c1b4bb` |
| `native-navigation-control-127/run-manifest.json` | `45193f3f8398bccca384ff8c5b882f2fe6b5d9b891458c6088b6739d20a97aab` |

Input ends with 47802583 instruction entries / 5815 IRQ entries; control has
49485645 / 5811. Both recorded results are budget exit 2, not completed-boot
process PASS. The original matrix scanner, key messages, callbacks and LCD
updates remain native. This does not establish opening Phonebook, durable
settings, fresh-storage boot or game acceptance.

## Native128/129: Games request admitted, initialization unfinished

A separate physical Up/Left/Select continuation from the native126 menu selects
Games. The current 12-item table maps menu index 0 to item 1, resource `630A`
action 63 (decimal) and action-kind 2. Original code publishes request `(4,17 decimal)`
through `03E11812` / `03E11C96` / `03DF4BB0`; this is not a direct VM launch.
The action title and graphic fields are separate inputs: original getters read
title `+4` at `[03E10EB0,03E10ECC)`, graphic token `+C` at
`[03E10ECC,03E10EE8)`, glyph/widget input `+6` at `[03E10EE8,03E10F04)` and an
auxiliary `+8` field at `[03E10F04,03E10F20)`. A graphic token is not a callback.

Native128 Select is **admitted**. The retained root stack becomes
`[0,1,2,5,4]`, with root 4 descriptor `FFF`, subtype `11` and callback pointer
`03AFB39F` (instruction entry `03AFB39E`), and mode `032C8D14=3`. The observed
`R0=8, R1=8011, R2=032A692C, R3=8000` is the native request publication, not a
busy rejection. The retained initializer path runs through
`03AFB39E -> 03AFB0A4 -> 03AFFDBC -> 03E210D8 -> 03E70A14` storage enumeration.
The final Games-selected icon-menu image lags this native request state.

Native128 completes all 5000 opportunities without a trap or finalization
error: opportunity 149992, 48518395 instruction entries, 5815 IRQ entries.
Its manifest SHA-256 is
`079cf7508ae67eb697b65f442063fe26b658c95f403925373ef653905d6ff729`
under `native-games-entry-input-128/`. The measured profile is documented in
[performance.md](performance.md#native128-measured-validation-cost).

Native129 normally loads native128p20 and supplies **no input or second Select**.
It completes all 10000 opportunities without a device trap or finalization
error, ending opportunity 159992 with 55245676 instruction entries, 6128 IRQ
entries, 5119744 board ticks and epoch 159992. The manifest under
`native-games-initializer-resume-129/` has SHA-256
`531dfefb1fb72ceb7166741dcc8ccbcdb2db05b863f87feabf32cef8d60c3956`.
Both manifests record budget exit 2 and unchanged `9adbf9d3...` fingerprints.
The closed native129 checkpoints show finite progress: by p19, root 5 has
popped, root 4 has descriptor `003E` (decimal 62), subtype `11` and family 3,
and the original initializer has created handle `0C1A`. This establishes
progress beyond enumeration, not the installed game's identity or VM entry.
The p18/opportunity 158992 to p19/opportunity 159492 boundary is pinned by
`hle-investigation/game-native-launch/native129-progress.json`, SHA-256
`23fe4364a5630c3845de83a40f412a8cf9e8257f8588fa92fa4ce3f2ac148659`.
Initialization is still unfinished: there is no established native join to
VM launch, MIDlet `startApp`, Gulos Tale rendering or gameplay. The bundled JAR
and launch-chain evidence in [games-evidence.md](games-evidence.md) is separate
static evidence. A request/root entry is not application completion.

Reviewed source pins: endpoint `b0fd262389ff4d45f7c2fa760dc55c997fc02024a72190cd869b1c8814c25a61`,
Board `3bba83930fe7f458def41bf523c81a865a2ac454e86f13573038c9507e2f4efd`,
Machine `4cb2114dfb8a7bbd773d10d843ab0305fdc3ed1a0be3f67eaa689489ab22c21d`.

## Native131: JBlend loading and continuing compaction

Native131 subsequently resumes129p20 with the validated history-loop change.
All10000 opportunities complete without a trap or finalization error, ending
Q169992/64414455 instruction entries/6440 IRQ entries. The native GRAM now
shows the JBlend loading logo. Root4 remains identifier62 (decimal), and
compaction progresses through successive2KiB chunks with source-target delta
`20000`; completed NOR operations rise3729 to11773. This is continuing native
work, not an established lost request or RPC deadlock. Identifier63, the
installed-title list and game execution remain unobserved.

The ignored131 manifest SHA256 is
`d91995e8980d192b879779ce648b2593f378751814e5cd8a958f921cb6db29b5`;
its JBlend PNG is
`c0a2bc6986c352f51fd3d1016793cba5ebf8fc65ae88c69d2a88ae62cb5d2cfa`.
The executable/test fingerprint is
`524ec7496130265a9f24ee5a7f006507cf9c904d1621362c7fe1bd4b31d14ec9`.
The normal131p20 archive is the latest saved Games progress. Its own whole
result is BUDGET_EXHAUSTED2; the logo alone does not establish VM/gameplay.

## Reproduce the saved menu route

Supply the supported external image through `$env:OT756_FIRMWARE`. The local
investigation runners and archives below are ignored evidence inputs, not
packaged launchers. The [native keypad command](native-keypad.md) reproduces
menu opening with the reviewed125 runner on the new endpoint. Navigation uses:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/navigation-127-plan-2026-10-23/run_native_navigation_127.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-physical-select-input-126/progress-0012.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-physical-select-input-126/progress-0012.json --navigation --max-quanta 5000 --progress-every 250 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel,keypad --output artifacts/devices/alcatel-ot756/navigation-reproduction-new
```

Use `--no-navigation` and another new output directory for its control. The
runner is `2c49d75a08f51786359ff2344088a6c635e4fd1f0ff9b68f22cd302428f206c6`,
observer `da046d14be8aafe0b8a5de2f4657299cd001e9cc4dbb2e19374f7c9b63f086ca`,
and source contract `cefb35ee67f86e6a06fa30d793088f0df30e5b91f8c1070312f8f1d8f709c6e6`.
The contract pins the archive, sidecar, profile, CPU, work and backing metadata.

This route retains the inserted synthetic SIM and starts isolated `ot756.nv`
storage from the archive's completed NOR state. It is not a fresh boot or an
independent settings-persistence check. That later check must retire a native
settings change, close the process, and restart with only completed NOR deltas
and the same image/profile, without a CPU/RAM archive. M7 remains NOT_RUN.
