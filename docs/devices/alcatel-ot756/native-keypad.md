# Native keypad input and source 2

The virtual keypad now carries a physical Select press and release through
the original source-2 handler, matrix scan, client routing and selected GUI
family-28 callback. Native125 reaches that callback's return and a later
menu-table fault. The [guarded leaf input](menu-leaf-type.md) passes that fault:
native126 opens the icon menu, and127 proves Right/Down selection changes and
C/back returning to standby. Full repeat/application coverage remains limited.
The keypad model supplies contacts and a status latch; scans, messages,
allocations, callbacks and display writes remain original firmware execution.

## Explicit virtual status policy

`ot756-matrix-contact-edge-irq2-v2` keeps the existing active-low contact matrix
and adds no profile switch or clock observer. The known STATUS halfword is
`06004014`; access has no caller, task, stack-pointer or R10 restriction.
SENSE remains `06000820` and DRIVE remains `06000824`.

| Effective contact transition | STATUS mask or result |
| --- | --- |
| Empty to held | Latch `0002` (press) |
| Held to empty | Latch `0001` (release) |
| Both occur before consumption | Retain `0003` |
| No latched transition | Return `8000` |

The controller uses **source 2 / mask `0004`**, distinct from the STATUS masks.
Masked or inhibited delivery retains the latch and peripheral cause. Reading
the controller's pending bits does not acknowledge the keypad. A valid STATUS
read snapshots and consumes only the keypad latch/cause, without advancing
time or calling native code. STATUS writes remain unsupported.

Aggregate edge detection and read consumption are **virtual board policy**.
Physical edge detection, electrical debounce, ghosting/diodes and peripheral
acknowledgement remain unknown. The original handler contains no STATUS store;
its software wake helper does not establish physical acknowledgement.

A fresh effective edge can arm source 2 only after supported-image,
original-code, remap, slot and controller proofs succeed: slot
`0003C310=03B47E1B`, source-2 configuration `000D`, initialized controller and
ordinary owned memory. Arming changes no vector, mask or inhibit depth.
Installation, unmasking, load, idle STATUS reads and pre-existing held contacts
do not arm or replay an edge. Foreign ownership, incoherent cause/latch state,
modified protected code or a live foreign bus lease fails before mutation.


## Cold-reset default vector is uninstalled

**CONFIRMED — BINARY and native reset observation:** the original kernel
initializer fills all 28 IRQ slots with diagnostic pointer
`03C00529` before individual peripherals install their handlers. This pointer
is **not** the keypad handler and grants no interrupt permission. A passive
fresh-reset probe139 preserves the original failure when native startup
admission releases its initial contact: source 2 still has that default slot,
is masked and unowned, and has no cause or latch. The observed boundary is
original `03B48F5C`, before any keypad IRQ has run.

The existing v2 **virtual policy** now recognizes this proved uninstalled state. It requires
exact supported-image/reset/kernel/stub code, remap enabled, default slot,
source-2 configuration `000D`, control zero, FIQ selection zero, mask set,
no owner, unarmed state and zero latch/cause. It returns **UNREADY**; a contact
change updates only the contact matrix. No source is registered, IRQ generated,
edge replayed or guest result supplied. The later real handler installation
and a fresh effective contact edge are still required to arm source 2. An
already armed keypad whose handler changes back to the diagnostic stub rejects
before consuming its actual pending cause.

| Original half-open span | Confirmed role |
| --- | --- |
| `[03BB9270,03BB92E0)` | Kernel setup and 28-slot fill, including literals |
| `[03BB929C,03BB92B2)` | Declared controlled fill tail and original return |
| `[03C00528,03C00530)` | Default diagnostic entry bytes |
| `[00000000,000004F4)` | Original relocated reset/exception prefix proof |

The first fresh-original-storage run137 retains **FAIL1** at PC `03B48F5C`,
LR `03B483DB`, SP `00002A2C`, after 1439 completed opportunities, 1431540
instruction entries and zero IRQ entries, with no finalization error. It
starts at actual PC zero/CPSR `D3`, writes no prior-state repair and saves its
constructor boundary. Its ignored manifest is
`fresh-original-sim-reset-137/run-manifest.json`, SHA-256
`d78724e2b4ded8dcb318281968595072f5efa3199d0f775e80a08092dc110b3b`.
This failed first attempt remains preserved.

Probe139 reproduces that original diagnostic with 1439 returned opportunities,
1431540 instruction entries and zero IRQ entries. The passive capture leaves
its examined context unchanged. The ignored capture is
`fresh-keypad-wiring-probe-139/capture.json`, SHA-256
`9782fc6f9f27551d145e79955636dd11b6c1f46e98101dbae8e2cb1639fd1b0e`.
This observed cold-reset failure is distinct from the earlier saved-state menu
successes. A subsequent fresh run needs its own acceptance evidence.

Focused056 passes **155 checks, zero failures, errors or skips**, on its first
attempt: 19 new pre-install cases, 35 IRQ2 cases, 59 polling/matrix cases and
42 keypad-state cases. The new controlled fixtures execute the actual 28-slot
fill/return, native startup `STRH`/`POP`, real installer tail and later contact
edge, with two replacement archives and 14 atomic unsafe-state negatives.
Earlier initializer prerequisites are declared; these fixtures are not a
complete reset or architectural IRQ-return claim. Existing assertions remain.
Report `artifacts/shared/ot756-port/keypad-preinstall-focused-20261023-056.json`
has SHA-256
`e07d2aca38302194562ce0ce3c6dd85c501ddd863156f4b793d22c555f134cff`.
Its executable/test fingerprint is unchanged before and after:
`2d19f3d898775be11569488c6eb450d4100c992c31606b27a39f5646b7a5a9c2`.

The keypad source SHA-256 is
`9f27043dbf08ba04c42af2c9fe163865088ab6bc33d13ac7bc3f2dd5216079af`.
Policy `ot756-matrix-contact-edge-irq2-v2`, saved fields, profile and archive
identity are unchanged; there is no migration, new event or load-time arming.
Physical acknowledgement and fresh-storage full-boot acceptance remain
separate. Full regression remains deferred.

**CONFIRMED — native fresh-reset run140 with virtual board policies:** the
tested fix passes the earlier startup-release stop from actual PC zero/CPSR
`D3`, with original NOR baseline, a pristine inserted test SIM and no loaded
archive or prior storage. Native admission releases the initial contact;
source 2 remains unarmed with no latch or held contact. Native card work
completes113 commands and reads14 file IDs. The run stops at its predefined
host observation boundary after129054 requested opportunities,129046 completed
quanta,31882531 instruction entries and5165 IRQ entries, with no trap or
finalization error. Its executable/test fingerprint remains `2d19f3d8...`.

This is **STOPPED0**, not a full-boot pass. The active identifier28 invokes
original initializer `03D91C31`, but the saved LCD still shows the camera
startup image. Final PC `0001019C` is in the original ARM pixel transform;
visual Home acceptance requires a subsequent capture. The ignored manifest
`fresh-original-sim-reset-140/run-manifest.json` has SHA-256
`4e0986ec04cbf58afe7c2fcb1a9d4dbac49bf03dcb8b50aa9a1d851e7823b86f`;
final archive `progress-0013.ppst` has SHA-256
`a25fa306f195b7deb9a72e3bee3abb956fca69ddb631b067578001d6795559c9`.
This new reset lineage does not retroactively turn the earlier saved-state
menu/game route into fresh-boot evidence.

Normal no-input continuation142 loads that exact140p13 checkpoint and completes
another20000 opportunities without a firmware trap or finalization error,
endingQ149046/42476419 instruction entries/5790 IRQ entries. By142p4 the original
LCD output shows Home wallpaper, date/time and softkeys instead of the camera
image.142p8/p13/final retain the same visible Home; native pixel writes advance
after the first Home capture. All observations use ordinary saved backing,
not a reconstructed surface or a host-painted screen. SIM113 commands/14 file
IDs remain intact; native storage work continues to4003 completed operations,
not a user-settings durability test.

Whole result remains **BUDGET_EXHAUSTED2**, stable `2d19f3d8...`, with final
PNG SHA-256 `cafa41b6e456faba45307c3ceffb3c21b78923d1331a2954724e6cf55c6658cf`.
The ignored manifest `fresh-sim-no-input-resume-142/run-manifest.json` has
SHA-256 `7aa3d4cf63d3ba29e48f9212f0b5a56a7ac5bc351abc580d8afbda04258234ab`.
The bounded offline display proof is
`hle-investigation/fresh142-checkpoint-audit-2026-10-23/display-transition-summary.json`,
SHA-256 `8d1cd92af08a41f064262d0acb2c3eeca56dc6e1cf757518743beeb17f40cb41`.
This proves visible Home in a cold-start lineage with a normal archive boundary;
it is not an uninterrupted fresh-reset acceptance or fresh-lineage keypad claim.

## Original instruction evidence

The external raw 16 MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Its matrix table occupies raw `[B86F88,B86FAB)`. Logical codes and contact
positions are recovered from this OT-756 image, independently of OT-715.
Addresses and register values below are hexadecimal unless stated otherwise.

| Original site | Confirmed instruction behavior |
| --- | --- |
| `03B47E86..03B47E98` | Mask `0004`, install the source-2 handler, unmask `0004` |
| `03B47E1E` | One `LDRH` captures STATUS into R4 |
| `03B47E28..03B47E54` | STATUS `8000` skips work; an existing native flag otherwise gates enqueue, followed by a native delay |
| `03B47E3E` | STATUS `0002` enqueues first-scan callback `03B47DD3` |
| `03B47E4A` | STATUS `0001` enqueues release callback `03B47D7D` |
| `03B76B1C` | Native deferred queue stores callback/argument and requests source 19 |
| `03B47DD2` | Native drive/sense scan publishes contact coordinates |
| `03B47EE0`, `03B48214` | Native repeated scan compares snapshots and routes transitions |
| `03B4C0EC` | Selected-client translation/masks determine application delivery |

STATUS `0003` takes both enqueue branches in scan-then-release order. The
source-2 handler retains its original counter delay; reads do not advance it.
The model adds no host auto-repeat, debounce timer or bank-2 completion.

Manual/startup contacts and host-held contacts retain separate ownership. A
second owner or a held-to-held matrix change creates no aggregate edge. Native
startup release cannot release a host-held contact; host release preserves an
underlying manual contact. Existing virtual bindings include Select logical
`12` at `(sense 2, drive 3)`, Down `0D` at `(0,0)` and startup `17` at `(4,2)`.
These bindings do not establish fitted handset labels or electrical wiring.

## Archives and reset

Only two saved scalars are added: boolean `irq_armed` and exact integer
`irq_latch` in `0..3`. The current five-field graph retains the machine,
drive latch and dedicated contact list; the firmware cache and transient host
owners are excluded. An armed keypad owns source 2 as `contact-matrix`; its
cause is asserted exactly when the latch is nonempty. Consuming a latch does
not remove that ownership.

Current archives require all fields and coherent ownership. Exact historical
polling-only identities may retain constructor false/zero IRQ fields only
after proving no source-2 owner or cause. Contacts and drive bits survive
unchanged. The previous 26/15 historical configuration prefixes are preserved,
with one exact preceding complete core appended to give 27/16. Hydration does
not scan, read STATUS, arm, reset or assert a cause. Reset constructs a fresh
unarmed latch. Held host contacts remain unsaveable; their final release can
leave a valid coalesced latch to save.

## Focused validation

**201 distinct selected checks pass**, with no errors, skips or unresolved
failed identity: 96 keypad/startup checks, 42 current-state checks and 63
historical catalog/archive checks. This is focused coverage; full repository
regression remains deferred. Reports under ignored
`artifacts/shared/ot756-port/` retain exact commands, external firmware path,
selectors, source pins and associated XML identities. Pytest uses
`-p no:faulthandler`.

| JSON report basename | Preserved result | Host seconds | SHA-256 |
| --- | --- | ---: | --- |
| `keypad-irq2-focused-20261023-050` | 93 PASS / 3 FAIL | 38.375217 | `a0d5afb6a855142a62d6ed6ecc9c5178a8f0faa85c7df975e6b264a4a5666cf9` |
| `keypad-irq2-focused-20261023-050-r2` | Only the three failed cases: 3 PASS | 2.449287 | `3c570022db806db126b3c7f2a632a50bba2ad859cdb01cdb96e0a305a59fd7c4` |
| `keypad-state-focused-20261023-051` | 42 PASS | 130.940516 | `c5df5a2a869722e7ed997b06dafe32882f038fe28b0d8f9b14e9b3b7e87eba8f` |
| `keypad-historical-focused-20261023-052` | 63 PASS | 110.178626 | `41ec98e97f0da07d036cb7f91509fe7c3e6302f829dd9941e516795ed25b88b6` |

050 selects all 35 new IRQ cases, 59 retained matrix/host-layer cases and two
startup lifecycle cases. Controlled native fixtures execute the installer
tail, STATUS load and complete handler with its real queue constructor,
enqueue, delay and return. Earlier provider/dispatcher prerequisites and
source-19 masking are declared; these fixtures alone do not prove exception
delivery or GUI handling. 051 covers current/legacy contact and latch archives,
normal replacement/resave, no load work and schema/ownership rejection. 052
selects historical identity and representative archive endpoints, not whole
historical modules.

The original three failures were fixture return-register expectations after
the native handler returned; their later queue assertions were not yet reached.
`03B47E1C` saves LR on the stack and
`03B47E54` pops it into PC; the last native call leaves live LR at `03B47E55`.
The repair retains PC, SP, preserved registers, callback order and all device
assertions, while expecting that actual LR. Only those three cases were rerun;
the original reports remain intact. Runtime source was unchanged.

Each report has an unchanged run-local executable/test fingerprint. Initial
050/051/052 and both native125 legs use
`fc1b2c13e9b7497b8c1393aec8e8eba3d87f9f6bfd7c9553e7a755db7fa57c96`;
the test-only LR repair uses
`52aa4cdefcd1e4aa9a47ea3d7722e09f7f269344ca8cba7ef8cdcd8be462af60`.
Keypad runtime SHA-256 remains
`584593cdc77ea4f309319418a07d2f25e366385e9a388fd4efde1141a8d8f9c8`.

## Native125: Select reaches the GUI callback, menu still blocked

Both legs normally load the same inserted-SIM native124p12 checkpoint, without
reset or a presence change. The archive SHA-256 is
`67a084ab595ce9eee9563cec317a5a9bb2994f5ef0cc807ac5e2caad627a6e43`;
its sidecar is
`c2192b7e1a913f780cccfdba6ec982ae36734e21091367d637f2ac800c6b7539`.
The checkpoint is at opportunity 141992. Both request a maximum of 3000 further
opportunities with quantum 1000, but **complete unequal work** because input
reaches a fault. No final-state equivalence or performance claim follows.

| Leg | Completed opportunities | Final entries / IRQ entries | Result |
| --- | ---: | --- | --- |
| Control, no input | 3000 | 45,233,349 / 5653 | Budget exhausted normally at 144992 |
| Physical Select press/release | 114 | 42,461,870 / 5565 | Unmapped halfword read at 142106 |

The input leg presses the existing contact before its first opportunity. It
releases before opportunity 7, after ordinary execution has actually reached
`03B4C0EC` with logical `12` and press message `1680`. This is host contact
input, without guest message or GUI injection. Native observations record:

1. Two source-2 handler entries and STATUS results `0002`, then `0001`.
2. Original scan `03B47DD2`, contact admission `03B480AC`, and client router
   `03B4C0EC` with logical `12` / messages `1680` and `1684`.
3. Native translation `03E3DAB2` into UI key `0D`, followed by the callback call
   at `03DF5A60`, family-28 handler `03D92534`, consumer `03D91EEC`, and actual
   callback return at `03DF5A64`.

A separate read-only checkpoint witness joins the selected GUI root to ROM
family 28, its native date/time and shortcut widgets, and callback `03D92535`
for event `0D`. This supports the standby/Home interpretation of the visible
wallpaper, time and softkeys, while the recorded native callback establishes
key delivery. It does not establish menu entry.

The input stops at **PC `03E10508`, LR `03E105D3`, SP `00036B18`**, reading
unmapped halfword **`033D0D38`**. The address is derived from a `FFFF` first-child
sentinel; it does not establish a missing physical RAM extent. The captured
display still matches native124's frame. **Menu NOT REACHED** remains the
acceptance boundary. Both manifests have stable fingerprints and no
finalization errors; CPU-only observation has an explicit conservative limit
for exception-return chronology under nesting.

| Ignored native manifest | SHA-256 |
| --- | --- |
| `native-physical-select-control-125/run-manifest.json` | `1f03f9d9b13cae783a89870b1163743a278114673992aebf7e288bf9bfbe3de2` |
| `native-physical-select-input-125/run-manifest.json` | `552abd8919fc7cfcbbf3a5396c91ac926c79e3a4336fc53b155d3148a05c60a6` |

The manifests are under `artifacts/devices/alcatel-ot756/`. The read-only
family-28 witness is
`hle-investigation/home-transition/home-native-family28-124p12.json`, SHA-256
`2d3898a1d11c4d74c37b53d2f864e6ad026672c53f7bde51a2f551c44d6c6fc3`.
Physical timing, electrical behavior and interactive menu acceptance remain
outside the established evidence.

To reproduce the original input attempt with the reviewed ignored runner,
SHA-256`529e09adf094868ae89b5142af472fa38ca37e848b6353e8e2d125fbbcdc11be`:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/sim-production-candidate-2026-10-23/run_native_physical_select_125.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-sim-resume-124/progress-0012.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-sim-resume-124/progress-0012.json --physical-select --max-quanta 3000 --progress-every 250 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel,keypad --output artifacts/devices/alcatel-ot756/native-select-reproduction-new
```

Use`--no-physical-select` and another new output directory for the no-input leg.
The CPU-only keypad observer is independently pinned to SHA-256
`29fcd618893ba1c5bc119d0cde6e59a6716676c181a72ce79548995d8072dbfa`.
These local investigation files and firmware remain external packaging inputs.
