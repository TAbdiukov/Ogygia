# OT-208 complete save states

The OT-208 adapter uses the shared `phoneemu-savestate` container and five-slot
store. It requires the same external firmware, backend version and complete
OT-208 policy configuration. Firmware/reference inputs remain external. A
diagnostic JSON, RAM dump or framebuffer is not a resumable archive.

The [state adapter](../../../src/ot208/state.py) owns the accepted policy
identities and migration rules. It validates a replacement phone before the
session swaps it in. Failed loading retains the active phone. The shared
host session manages replacement and external slot paths.

Exact older schemas can add only independently unissued owners and nullable
fields declared by their migration. Current archives must preserve every
required field, including explicit nulls. Future fields in an old schema
and missing history in a current schema are rejected. The loader cannot
derive a past native request, interrupt receipt, hardware output or finite
input credit from later memory or register values.

| History | Complete archive behavior |
| --- | --- |
| Voice and shutdown | Retains the native shutdown zero, VAPDN queue/output, scoped virtual full-zero input and subsequent native AFE clear as distinct receipts. A prior receipt cannot replace either accepted store of the later clear. Unknown lanes remain guarded. [Final cleanup](shutdown-final-cleanup.md) |
| SIM and DMA | Retains the boot-only idle fences and the local-card native DMA-status read and completed-transfer IDLE fence. An old pre-fence archive requires native execution before it can contain the missing status receipt. [Completed DMA fence](sim-dma-completed-emi-fence.md) |
| Headset and voice routes | Retains independent headset edge/debounce, voice/limiter, microphone bias, tone descriptor, queued routes, voice-DAC and accessory ADC records. The accessory ADC uses its own provider alias, conversion epoch and sample-read history. [Headset ADC](headset-adc-input.md) · [Voice-DAC output](voice-dac-route-requests.md) |
| Native audio programming | Retains the nonzero-read observer, coefficient-copy ledgers and independently authored VLB receipts. First-profile views bind to their historical source; later copy and VLB records require their own completed native token. Retired tone receipts retain their seals without claiming later shared-register state. [Retired tone history](retired-tone-shared-registers.md) |

Final storage and RTC power-off receipts round-trip with the selected virtual
board cut. A powered-off state returns `POWER_OFF` without advancing CPU or
device time. Its shared window keeps **Reboot phone** and state controls and suppresses
guest contacts, audio service and serial polling. Native persisted reboot
and English setting durability have separate complete boot evidence.
[Virtual board cut](virtual-rtc-power-off.md) · [Cold reboot](post-shutdown-cold-home.md) · [Language setting](native-menu-settings.md)

The trusted graph limit is 500,000 nodes. The ZIP-member and uncompressed
byte limits remain 100,000 and 256 MiB. A complete cold Star archive restores
all 354,133 objects and continues with its actual saved budgets.
[Graph capacity](save-state-graph-capacity.md) · [Cold Star archive](persisted-cold-star-archive.md)

BPI's immediate-output latch is guest state. Archives which include the latch
save its known low ten bits or explicit unknown `None` and reject missing,
Boolean or out-of-range values. Exact older archives that omitted the latch
restore it as unknown. Subsequent functional reads require native evidence.

## Run and controls

Create a genuine standby archive once, with firmware and outputs kept external:

```powershell
$env:PYTHONPATH = 'src'
$firmware = 'C:\firmware\OT208_ALNL1_Unlocked'
$state = "$env:LOCALAPPDATA\ogygia\ot208\states\standby.ppst"
.\.venv\Scripts\python.exe -m ot208 $firmware --config profiles\ot208-unlocked.toml `
  --headless --max-quanta 0 --stop-at no-sim-ready --save-state $state `
  --output "$env:LOCALAPPDATA\ogygia\ot208\runs\save-standby"

.\.venv\Scripts\python.exe -m ot208 $firmware --config profiles\ot208-unlocked.toml `
  --load-state $state --window `
  --host-set "save_state_directory=$env:LOCALAPPDATA\ogygia\ot208\states" `
  --output "$env:LOCALAPPDATA\ogygia\ot208\runs\resumed-phone"
```

F2 saves the selected slot, F3 selects one of five slots and F4 loads it.
Star is F7 in the unified window. A native no-SIM readiness archive captures
the phone with released contacts and preserves every finite audio budget.
Use a matching profile and backend to reload it. An explicit prospective
upgrade can select a later policy at a supported boundary; diagnostic RAM
and JSON dumps cannot substitute for an archive.

## Captured state and reconstruction

The archive retains all ARM register banks/SPSRs and supported CP15 state;
mapped ordinary memory, writable NOR array and command phase; the live board
configuration dictionary and its aliases; UART queues, GPIO, interrupt state,
keypad contacts/edge history, GPT fractions, TDMA positions, pulse deadlines
and validation history. Captured LCD state includes the existing native canvas,
so a later partial transfer retains the actual preceding pixels.

All source-defined request/provenance data is retained, including SHERIF words
and known masks, BSI/BPI ledgers, native receive command records, receive input
cursors, frame-marker barriers and counts, SIM retry epochs and invalidations.
Initial playback, first WT-stop and keytone-start input records keep their
original finite budgets. Loading a coherent state resumes those histories;
it neither fabricates a missing observation nor resets spent inputs. The
virtual NVRAM registry retains the native-created record data required to
decode firmware-created virtual records; imported unknown ciphertext remains
unsupported.

The native instruction-admission meter is exported as validated scalars and
restored before peripheral clock checks. Its preinstruction phase is retained,
as is elapsed virtual sleep time. Native-meter and Python-meter configurations
have different state identities until cross-mode continuation is established.
Time spent compressing or away from the process is not added to guest clocks.

Unicorn handles, native pointers, code/memory hooks, callback functions and host
windows/trace streams are never loaded from archive data. Fresh constructors
rebuild those resources around hydrated model objects. The adapter explicitly
rebinds the original DRR mode callback identity, BSI timing binding and current
SIM diagnostic activation callback. Persistent BFE uncertainty guards are
reinstalled only when their captured issued/binding history agrees. Native
gate dispatch control is not serialized.

The shared graph normally omits fields named `config`; OT-208 explicitly
includes its board, keypad, external-interrupt and UART guest configurations.
Every owner using the authoritative board backing must retain that same
dictionary identity. Repeated immutable `_image` references are reconstructed
from the verified external firmware rather than emitted dozens of times.

## Supported boundaries and refusal

Save only while execution is stopped outside a callback. Reset, remap and
ordinary architectural boundaries are represented directly; memory topology
is reconstructed without executing or claiming another native bootstrap.
Ordinary host milestone stops may be resumed. Diagnostic traps, pending host
retries, partial architectural MMIO stores, temporary flash overlays, CPU
compatibility transactions, active opaque instruction sequences and armed
transition gates are refused rather than cleared.

Missing required fields are rejected instead of taking fresh-constructor
defaults. Validation checks component/policy identities, shared backing
aliases, uncertainty masks, clock order, timer fractions, pending native
request order, finite input cursors, SIM ownership and NVRAM record identities.
Source-defined optional records have explicit null scaffolds before their
first native invocation; the loader does not create observations for them.

Host key ownership belongs to the session. Releasing host sources for a save
must use the normal contact path and preserve its actual edge/IRQ history;
loading must not silently clear the archived guest matrix or reuse a host
contact from the retired machine. Archive loading itself does not flush a
retired future NOR state to persistent storage.

## Validation scope

[Native state tests](../../../tests/test_ot208_savestates.py) execute the external
ALNL1 image from reset and restore a new CPU from reset and early remapped
archives. Matching continuations verify full banked CPU state, ordinary
memory/NOR, clocks, IRQ and GPT state and admission phase. Negative cases
verify that incomplete transactions, missing histories and incoherent
identity or data are refused, and that rejected data-record hydration leaves
module constants shared with the active phone intact.

The serializer inspects retained opaque boot-word bytes through the optional
archive-inspection hook, bounded to declared ordinary regions. The archive
preserves the separate uncertainty owner. Functional reads and actual native
LDRH still enforce the issued guard. The adapter tests verify round trips and
refusal of MMIO or partial inspection.

## Accepted warm NoSIM and internal Star continuation

A cold run of the selected profile reaches native no-SIM key setup at
`0x0801C642` after 194,613,970 admissions. At this boundary the only boot input
is the normal power contact down and release. The complete standby archive
matches its restored machine across all 18,041 canonical guest-graph nodes
and aliases, CPU banks/CP15, ordinary RAM/NOR, clock counts and admission phase.
It retains pending DSP/receive history, the spent initial playback input and
the unspent first-stop and first-keytone budgets.

Original and restored machines execute the same internal Star probe and
reach the native editor at 196,608,230 admissions and frame 19. The UTF-16
`*`, original LCD pixels and all 18,232 canonical guest nodes agree. The
visible frame's canvas SHA-256 is
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
The second MMI dispatch is the editor's native replay of the key.

The [warm-state tests](../../../tests/test_ot208_warm_savestates.py) use the
normal loader, compare uninterrupted and restored archives, and rerun the
standby-to-editor transition. The shared window separately verifies an actual
on-screen Star press. Acceptance of a physical keyboard event and additional
application/audio routes requires its own evidence.
[Shared-window scope](shared-host-window.md)

## Additive models and explicit policy changes

The second-stop slice adds a separate, intrinsically disabled owner. Its first
state identity uses `coherent-native-boundary-second-stop-histories-v2`, while
retaining container/adapter version1. Later CPU-output confinement components
have further explicit schema identities. Exact preceding configurations are
accepted only for their declared independently unissued additions. Existing
firmware, backend and hardware policy settings must still match. An earlier
schema can omit only a component or field that did not yet exist in it. A fresh
second observer has no pre-store observation,
request, notification or input credit. It cannot infer a request from a saved
stop flag, an old invalidation record or a poll already in progress.

New archives must contain the complete new owner and all its source-defined
fields. Dropping its token or finite-input history is an incomplete archive,
not a migration. Constructors rebuild callbacks against the restored first-stop
and keytone owners. Their old budgets remain untouched. A genuine pre-store
archive can resume the actual byte store and record its commit; an archive
already after that store has no new token until an eligible producer really
executes. Schema migration itself enables no additional hardware input. Adding
an empty optional history must also leave existing public snapshot shapes and
their bound hashes unchanged until an actual new native operation records it.

A hardware input policy change is a separate prospective operation. The
upgrade tool accepts a genuine no-SIM, Star or pre-store archive at the
verified boundaries and writes a new external archive.

```powershell
.\.venv\Scripts\python.exe scripts\upgrade_ot208_second_stop_state.py $firmware `
  --input C:\captures\ot208\standby.ppst `
  --output "$env:LOCALAPPDATA\ogygia\ot208\states\standby-second-stop.ppst"
```

The tool normally loads and validates the input, keeps its old policies and
histories, then selects only the requested future capability. It verifies
banked CPU/CP15, RAM/NOR, clocks, keypad, SHERIF uncertainty and earlier budgets
on a normal reload. The tool executes no guest instructions or contacts.
A state after a producer cannot be upgraded to reconstruct a missing proof.

Explicit targets are `second-wt-stop`, `second-keytone-start`,
`third-wt-stop` and `keytone-cycle3`. The third-stop selection requires
the exact pre-store or a verified earlier released boundary with matching old
budgets, a drained contact ring and a fresh owner. Third-tone selection also
supports the verified released standby state and the actual E6 boundary
after fourth programming. The native producer and wait must still qualify.
See [tool usage and guards](../../../scripts/upgrade_ot208_second_stop_state.py).

Schema identities distinguish changes in output ownership and request history.
V13 through V18 cover the third stop, third DSP masked clear, two-phase analog
shutdown, fourth programming, third tone start and native zero/FF publication.
These additions preserve earlier request records. Current archives retain all
source fields, and completed low2 publication must agree with both accepted
native stores. Only exact legacy identities may omit fields they predate.
Load the resumable [native `*1` state](native-star-one-transition.md) with
its saved policies or use the explicit prospective upgrade.

## Native End return to Home

The [verified End return](native-end-home-return.md) has two complete external
archives in `native-home-return-20261103-202222`:

| Archive | Native state | SHA256 |
| --- | --- | --- |
| `home-return.ppst` | No-SIM Home frame31, setup complete, CPU199735093; released End-up remains in ring5/6 | `b55d8201d4e2673861d946db7e07161f87db08c9454aa16a3e860ab185356cda` |
| `home-stable.ppst` | One million further admissions, frame32, CPU200735093; Home remains, ring6/6 drained | `5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af` |

Both retain five actual callbacks and eight released contact edges. Old
initial/stop/start budgets1/7/2/7/2/7/2 are spent; both new native power writes
are retained. They are matching-profile development states, not a promise of
unbounded subsequent audio/key cycles or physical DSP operation. Firmware and
captures remain external.

## Current-profile reset regression

A fresh reset with unchanged source, fresh runtime storage and the selected
profile reaches no-SIM readiness at 194,613,970 admissions and device tick
221,121,969. It then reaches the native Star editor at 196,608,230 admissions,
device tick 226,715,639 and frame 19 with two callbacks. Normal save/load
matches the complete graph, CPU banks/CP15, ordinary memory, NOR, clocks and
aliases. Restored native execution reaches the same continuation.

The legacy-Star regression accepts three passive cursor owners absent from
the older schema only when independently unissued. It projects the relevant
old null counters and the current counts of actual accepted stores in
detached comparison results. Current archives require exact complete-state
equality, including those counters.
