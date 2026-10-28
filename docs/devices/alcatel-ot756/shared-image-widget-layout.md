# Shared image-widget layout

The original image-layout helper can reach its image-only block with a NULL
local image descriptor while the shared image singleton remains nonzero. The
resulting dimension reads and coordinate writes use low ARM-vector memory.
The stateless virtual policy
`ot756-shared-null-image-descriptor-no-image-v1` instead takes this same
helper's existing no-image branch when its local descriptor is absent. It
applies to the shared helper, independently of the application or caller.

This is a layout safety rule. It does not manufacture a descriptor, clear a
busy/ownership flag, release a native resource, repair a failed stop request,
or establish that an animated image remains playable. The reproduced native
Home/Menu/Back continuation preserves the low vectors through 2,000 settled
epochs at each checked stage and survives an exact archive load/resave. The
absent image area retains its native magenta placeholder; the separate native
stop/release timeout below remains unresolved.

The rule is implemented in [image_widget.py](../../../src/ot756/image_widget.py).
The detailed runs below retain their captured source, profile and archive
identities. Their work counts and test totals describe those recorded checks;
they are not a standing full-regression result for later revisions.

## Native contract and unsafe operation

All addresses below refer to the external OT-756 image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Supplied reference C was used only to navigate the corresponding original
Thumb instructions; it was not compiled or embedded.

The widget context pointer is at032A6960. Its first word is that widget's
local image descriptor. The separate shared singleton pointer is at032D30E0.
The native constructor03E58608 calls03E3C134, stores its returned descriptor
in the local context, and returns whether that descriptor is NULL.
03E3C134 calls03B33DA2 and publishes its result as the singleton.
03B33DA2 admits the static descriptor03160B78 only when its ownership byte
03160C70 is clear; an already-owned service returns NULL.

Original03E588D8 loads the widget context into R4, calls the global singleton
getter03E3C12E, and tests that global result. A zero global result branches
directly to03E5891A. A nonzero global result enters03E588E6 and loads the
*local* descriptor from `[R4]`. This is a different value from the global
result that the native condition tested. The block reads descriptor+0x40/+0x44,
calculates centered coordinates, writes descriptor+0x18/+0x1C, and invokes the
image-start wrapper03E3C156. The rest of the helper begins at03E5891A and
handles the native widget's own flag/property/timer work and original return.

The0x0018–0x001F vector change observed after Camera's Deny-to-Home route is one
instance of this shared mismatch. Trials022/023 established the first writer:
03E58900 stores71276FC2 to00000018 and03E58914 stores72C6F04A to0000001C,
with R1 equal to the NULL local descriptor. The computed values come from
dimension reads in low ARM words. The later resource traversal at0001712C is
downstream of those writes. Trial023 reproduces the same writer without any
new input, after478 ordinary epochs and616,213 completed instructions from
the healthy Home checkpoint. [Camera evidence](camera-evidence.md#visible-native-review-and-actual-deny-exit-post-exit-redraw-blocker)
retains that route and its original failure records.

The layout policy intercepts only original Thumb03E588E6. It validates the
supported firmware, unchanged helper/getter instructions and literals, the
native R4 context and ordinary RAM extent, and the native stack frame. A
nonzero local descriptor executes the original instructions. A NULL local
descriptor resumes at03E5891A, the existing no-image target, with registers,
flags, RAM, ownership, IRQ state, LCD and virtual clock preserved. The native
remaining widget logic and POP/return still execute. An invalid widget context
continues to be an error; it is not treated as an absent image.

R4 is the context captured by the original helper before its singleton getter.
The working-row value at032A6960 need not still match the context captured in
R4. The rule validates that bounded captured context, original code/literal
proof and native frame. It does not consult an application or caller allowlist.
Commit `0febb07` records removal of the earlier extra working-row equality check.

## Stop and release ancestry

The singleton already exists in the pre-camera012 menu checkpoint, so its
origin is not assigned to JPEG decoding or Camera teardown. Earlier healthy
Home archives contain03160B78 in both the global and Home's local descriptor.
The pre-camera menu instead contains the global value with a zero local
descriptor. Native cleanup can produce this difference; status codes in the
table are hexadecimal:

| Native operation | Actual contract |
| --- | --- |
| 03E5849C widget initialization | Clears its local descriptor, requests stop when descriptor state+0x24 is3, then invokes wait/cancel and release wrappers if the singleton exists. It ignores their failure results. |
| 03E58620 widget destruction | Calls the singleton release wrapper if present, then unconditionally clears its local descriptor. |
| 03E3C140 singleton release wrapper | Clears032D30E0 only if03B33DD0 returns0. |
| 03B33DD0 resource release | Requires03160B78 and ownership03160C70. Busy03160C68 returns13000808; successful native release clears ownership and returns0. |
| 03B3350C wait/cancel wrapper | Waits through03B3344C and03B332C2; it does not independently initiate cancellation. A failed wait returns13000808. Success clears descriptor state+0x24 and busy03160C68. |
| 03B3344C stop poll | Waits for descriptor state+0x24 to become0,1,4 or7, with up to16 native50-unit sleeps; otherwise returns10003C00. |
| 03B332C2 worker poll | Waits for03160C98 to become1, with at most4 native50-unit sleeps; otherwise returns10003C00. |

For active state03160C68=2, original03B33334(6) sets descriptor state+0x24 to5
and cancellation byte03160C69 to1, then signals the native image-worker
object. The worker's original completion/cancel paths must perform the
remaining transition; the virtual layout policy leaves them unchanged.

## Passive teardown observations028–031

These runs start from healthy archives, retain each archive's captured clock
profile, and use native input only where stated. No failed CPU is resumed and
no guest pointer, flag, clock, register or return value is edited. Their runtime
manifest SHA-256 is
`a18fd3a0cb6438efca27d2eb33676cbde8a43e8600e68e0ad0c9ac0cc553507f`.

Trial028 loads `warm-home-feed-sleep-q16000-003/initial.ppst` using its actual
8,000-instruction/32-tick profile; the older folder name does not determine
its configuration. Physical Select begins at Q32974 and is released at
Q33038. Original stop state5 is observed at Q33049; the native worker clears
busy2→0 at Q33065. Wait/cancel and release return0; destruction clears the
global/local descriptors and ownership by Q33069. The ordinary stop at Q33070
has unchanged low vectors. This demonstrates that the native cleanup contract
can complete without an emulator ownership substitute.

Trial029 loads the healthy accepted
`context-checkpoint-home-q16000-005/final.ppst` with its captured16,000/32
profile and repeats physical Select. Original stop polls time out across
Q15054→16238 and Q16238→17418. The wait/cancel and release paths return
13000808; busy remains2, state+0x24 remains5, and03160C98 remains1. Native
destruction nevertheless clears its local descriptor, leaving the singleton
and ownership in place. The observer stops at Q17419 before any vector change.
Its healthy Q16239 stop-wait archive supports further bounded investigation.

Trial030 sends no input and executes no guest instructions: its proposed
source is already a top Menu placeholder rather than the required Home
source, so the observer rejects admission. It is not a successful teardown
test.

Trial031 normally continues the healthy029 Q16239 stop-wait archive with no
contacts, using the same16,000/32 profile. Fifteen observed UI sleeps through
03B34AD2(50)/03B7C0E8 have both low critical bytes002D34/002D35 equal0 and
return status0 after2,272–2,432 ticks. Nine observed background100-unit sleeps
also enter with both bytes0 and return0; one further background sleep is
pending at the observer stop. This excludes the proposed immediate
critical-section sleep rejection for these observed polls. The native busy
timeout and local/global divergence still occur at Q17419. The bounded
critical-write history retains1,024 of1,567 writes explicitly; it is not
claimed as a complete earlier critical-section history.

Trials028,029 and031 preserve the original low-vector bytes and healthy
replacement archives with full CPU, graph and every memory blob checked.
They establish the ownership mismatch and its timeout ancestry, rather than
a general image-worker liveness repair.

## Recorded native helper checks

The recorded guard selection covered28 distinct checks with external firmware
and no skips. Original helper instructions run with three different ordinary-RAM
widget contexts and SVC, IRQ or System mode, execute their genuine return and
preserve the low vectors and media ownership bytes. Separate checks retain the
flagged widget's original timer/text branch, leave all non-NULL descriptors
untouched, preserve complete CPU/banks/CP15 and clocks across the assist, and
reject changed code, context or completion tickets before effects.

`image-widget-layout-focused-20261029-001.xml` passes the initial26 cases.
The stronger bank-identity fixture initially treats User/System's shared bank
as separate (`-002.xml`:23 passes/3 fixture failures). Its affected rerun passes
all3 in `image-widget-layout-affected-20261029-003.xml`, with no production
change. The additional original flagged-remainder case passes in
`image-widget-native-remainder-20261029-004.xml`. The captured-context follow-up
adds a working-row race case; its five affected/race checks pass in
`image-widget-captured-context-20261029-005.xml`. These reports remain under
`artifacts/shared/ot756-port/`; overlapping selections are not added together.

The consolidated helper sweep on the recorded integrated tree passed all28
checks with0 failures and0 skips. Its report is
`artifacts/devices/alcatel-ot756/image-widget-helper-final-20261029-006.xml`.

## State compatibility checks

The layout rule has no serialized runtime object or mutable session. Its
policy identity retains the exact preceding JPEG-v2 configuration catalog and hashes for all eight combinations
of external-port, sound and corrected-clock options. Old archives adopt the
rule without changing their CPU, adapter, graph or memory bytes. An unfinished
layout-assist ticket cannot be saved or loaded; incoming tickets reject before
memory preparation.

The selected layout-state, JPEG-abort-state and JPEG-state tests pass51 checks,
with0 failures and0 skips, using the external firmware. The report is
`artifacts/shared/ot756-port/image-widget-state-focused-20261029-002.xml`.
These state checks do not themselves establish a stable Home continuation or
repair the native image worker.
The initial state selection had35 skips because the OT-756 fixture input was
unset; those are not passes. The configured002 rerun supplies the required
external image and has no skips.

## Native Home controls and exact replacement033/035

Trial033 normally loads the intact021 Home source used by the original023
no-input failure, retaining its2,000-instruction/4-tick profile. It starts at
Q99498/T397992 and runs2,000 ordinary epochs with no input through the former
fault. The shared guard executes at Q99975. The original low vectors remain
unchanged and the native Home28/root11 remains active at Q101498/T405992.
Its passive before snapshot is taken at original untaken BEQ03E588E4, and the
after snapshot at03E5891A, avoiding an observer-order gap at the intercepted
instruction. This matched-context route is unchanged by the later0febb07
availability refinement.

Physical Select then opens the actual Menu264/root81 at Q102522, followed by
2,000 ordinary settled epochs through Q104522. Physical C/Back returns to the
actual Home28/root11 at Q105546. A second guard executes during this return at
Q105302. Another2,000 ordinary epochs finish at Q107546/T430184. Both observed
assists preserve the full CPU state except PC, every RAM region, IRQ and
ownership state, and the virtual clock. The entire continuation completes
11,398,197 native instructions with no guest Trap, vector change, dropped
receipt or cleanup error. Its frozen runtime remains unchanged.

The inspected settled LCD shows native Home date/time, status, shortcuts and
softkeys. The absent image area remains the native magenta F81F placeholder;
the rule does not recover wallpaper or an image-service descriptor. This
accepts bounded Home/Menu/Back control and memory safety for the reproduced
source. It does not establish an arbitrary duration of Home stability or a
successful native stop/release for the earlier029 source.

Trial035 loads and resaves the final033 healthy archive with zero guest run
calls and zero contacts. Full CPU/banks/CP15, CPU adapter, identity, graph,
memory descriptors and all51 memory blobs remain exact; Q107546/T430184 does
not advance. Contacts are released and JPEG, camera wire and adapter services
are inactive at the replacement boundary. The resaved archive has SHA-256
`bed0b2bb7b99e7bf5ea86928e6152c4b04266f315b1445f8f0a5bba63d4cd7f9`.

The preceding032 run also reaches2,000 safe Home epochs, unchanged vectors
and one guard receipt, but its host evidence predicate fails: prepare/emu_stop
prevents the later observer at the intercepted instruction from recording a
before snapshot. Its healthy archive and original report remain preserved;
this is not a guest Trap or a failed CPU continuation. Trial034 independently
checks an exact zero-work replacement of033's initial Home+2,000 checkpoint.
It adds no Menu/Back execution credit;035 verifies the final settled result.

## Preserved evidence

All captures remain ignored under
`artifacts/devices/alcatel-ot756/camera-draft-20261026/`; no firmware,
reference input or runtime archive is committed.

| Relative evidence path | SHA-256 |
| --- | --- |
| `shared-home-widget-teardown-native-028/report.json` | `6aac678a3125fa36f5cb896327b1b6ca7c59beb59d1f476920b8ac787cdf8511` |
| `shared-home-widget-teardown-native-028/healthy-after-teardown.ppst` | `08191308f0021cacb376f428fde4fc66bcb8446c6f4aca835a533f79c4f7a71a` |
| `shared-home-widget-teardown-native-029/report.json` | `bbdae454a4c4600e825722b5c0593753871aee6a11d9cde532bf1ee71d045a72` |
| `shared-home-widget-teardown-native-029/healthy-original-stop-wait.ppst` | `880cbd08bc1187c2affe5dfa70d4241b060fd12a77174e4cdf35f69c4fbac93b` |
| `shared-home-widget-cancel-sleep-native-031/report.json` | `0f3e174c79b5189878973d013629d7d1368abbae5976b78121af82896cea4e6e` |
| `shared-home-widget-cancel-sleep-native-031/healthy-after-teardown.ppst` | `c5c29299c3e8d7745ab0f19b3426744913e0d5b4f85a9a76e78539d4e539246a` |
| `shared-home-widget-guard-native-033/report.json` | `f14f7d41706f9ec7826b17a13724743809a54f2543091fcfd5ba6e914641d079` |
| `shared-home-widget-guard-native-033/06-native-Home-returned-settled.ppst` | `aa3da444f0086af01dcae55d4e95fbe8075a0850cabf73f8d5294122a3440f83` |
| `shared-home-widget-roundtrip-native-035/report.json` | `f5b5a7dad6ebd1a59b0ae3257c8af474903b213a3ab748380000612146b470d0` |
