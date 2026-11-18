# OT-208 complete save states

The OT-208 adapter uses the shared `phoneemu-savestate` container and five-slot
store. It requires the same external firmware, backend version and complete
OT-208 policy configuration. Firmware/reference inputs remain external. A
diagnostic JSON, RAM dump or framebuffer is not a resumable archive.

The current policy identity is
`coherent-native-boundary-native-voice-afe-off-clear-v65`. It retains complete
cold-tone descriptors, fresh SIM status/IDLE/wake records and earlier native
final analog-zero output, bounded input and AFE clear, together with the FM
interrupt and receive-credit histories. Legacy archives may add only unissued
prospective owners; required historical fields remain mandatory even when None.
V62 separately retains the [native voice shutdown zero](voice-dac-no-output-zero.md),
including its source, confined read, both CPU-store observations and register
clobber. Exact older states add an unissued observer and a None publication;
they cannot import a future shutdown receipt. This supplies no physical
analog readback, power result, DSP reply or interrupt.
V63 adds the native VAPDN read/queue producer and its actual queued output.
V64 retains one explicitly selected virtual full-zero input. Older profiles
load only as strict, with no supplied-input history. A prospective selection
must be saved and normally reloaded before that input; the known analog mask
remains1F/FFE0. The bounded supported post-read path cannot omit its receipt.
V65 adds a separate observer for the following native AAFEON bit0 clear.
Earlier states gain only an unissued observer and a None AFE publication;
the supplied V64 input cannot reconstruct this later CPU store. The clear
retains both store observations, its ordinary flag write and the register/flag
clobber, with upper15 still UNKNOWN. A generic full read remains diagnostic.
The local-card profile also retains a passive receipt of the actual DMA status
read and a separate completed-transfer IDLE fence. The boot-only fence keeps
its original history. Loading an old pre-fence state cannot reconstruct the
missing native status receipt; replay from an earlier complete state is needed.
An exact older archive adds only unissued new owners; current archives cannot
omit their histories. See [final cleanup evidence](shutdown-final-cleanup.md)
and [completed DMA fence evidence](sim-dma-completed-emi-fence.md). Final storage/RTC power-off
receipts and the selected [virtual board cut](virtual-rtc-power-off.md) now
roundtrip together. A powered-off state returns `POWER_OFF` without advancing
CPU/device time. Its shared window retains Reset and state controls while
blocking guest contacts, audio service and serial polling. Native persisted
reboots and English-setting durability are confirmed by the
[cold reboot](post-shutdown-cold-home.md) and
[language evidence](native-menu-settings.md).

Policies V51–V55 add the virtual wired-headset EINT/debounce/AUX transport,
native voice request, confined limiter bit, microphone-bias outputs, initial
tone descriptor and queued headset-route output. Each retains its own actual
request evidence; later metadata does not reconstruct an earlier event.
V56 separately owns the native voice-DAC route and accessory ADC conversion.
Its new nullable analog receipt and new request owners may be added to an
exact older archive only while unissued. Future fields injected into an old
schema reject, even when their value is None.

V58 adds an independently unissued native13 nonzero-read observer and one
nullable native index1 coefficient-output ledger. Exact older states add
only pristine history. A current state must retain both fields, and old
archives cannot inject either future field, even as None. Completed tone
receipts retain their original seals without claiming ownership of later
shared audio-register values; see [retired tone lifetime](retired-tone-shared-registers.md).

V59 adds one nullable profile VLB-output receipt to the existing OR8 owner.
Older states retain their original completed set and gain no new output.
Current archives require the field; old archives reject it even when None.
The new masked-set publication must match its actual native request and
independent Board/global store observations. A generic IIR bus-request count
does not by itself establish this masked-set receipt. The host publisher is
rebuilt and bound to the restored AFE owner, never loaded from the archive.

V60 adds a nullable append-only ledger for subsequent actual CPU coefficient
requests. It retains the bootstrap and first profile exactly. Earlier states
gain only an empty prospective owner; no earlier producer or store is inferred.
The VLB receipt reads an explicitly historical first-profile view, while public
snapshots, current authored words and complete states retain every later store.
This avoids rebasing a completed request onto a later profile selection.

V61 separately owns subsequent VLB requests. Each new record consumes one
actually completed later copy token and retains its native read/OR8/store
observations. Older states add only the pristine nullable ledger. Both the
historical and current-copy callbacks, and the followup publisher, are rebuilt
against the restored owners; no callback or past request is synthesized.

The accessory ADC owner is distinct from the existing battery/temperature
inputs. A native selector must create its own fresh conversion epoch and
timing baseline. Publication and sample-read history, when selected, belong
to that request; loading an old archive cannot create them. Strict profiles
retain unknown sensor data. Both model ownership and rebuilt host callback
bindings are checked, including the ADC's exact accessory provider alias.
See [headset ADC evidence](headset-adc-input.md) and
[voice-DAC outputs](voice-dac-route-requests.md).

V57 adds one nullable second headset-route output receipt. Exact V56 and
earlier archives retain only an unissued None; even a None field injected into
an older schema rejects. Current archives must declare the field. The first
route, ADC input and microphone-bias histories retain their original records.
The second native FF output supplies no new analog authority or sensor value.

The trusted graph limit is500000 nodes with the ordinary100000 ZIP-member
and256MiB byte bounds unchanged. A
[complete cold Star state](persisted-cold-star-archive.md) now restores all354133
objects and continues identically. It preserves spent input budgets and provides
a development resume point at the native editor.

Policy V27 explicitly saves `BPIRegisters.output`, a guest immediate-output
latch whose name was previously mistaken for a host output destination by the
shared serializer. New archives preserve either its actual H16-authored low10
value or explicit unknown `None`; missing/bool/out-of-range values reject.
Older exact-policy archives omitted this scalar. They retain unknown `None`
and functional reads stay diagnostic; logs or diagnostic zeros never repair
it. A new cold run is required wherever that old loss matters. Seven configured
latch/migration checks pass with zero skips. This corrects a real earlier limit
of the complete-state claim.

The adapter is `ot208.state`, version1. Device registration selects it through
`ot208.state:state_adapter`. It constructs a new phone and validates the archive
before the caller adopts that replacement. Failed loading retains the old
phone. The shared UI/session owns replacement and external slot paths.

## Run and controls

Create a genuine standby archive once, with firmware and outputs kept external:

```powershell
$env:PYTHONPATH = 'src'
$firmware = 'C:\firmware\OT208_ALNL1_Unlocked'
$state = "$env:LOCALAPPDATA\w5200emu\ot208\states\standby.ppst"
.\.venv\Scripts\python.exe -m ot208 $firmware --config profiles\ot208-unlocked.toml `
  --headless --max-quanta 0 --stop-at no-sim-ready --save-state $state `
  --output "$env:LOCALAPPDATA\w5200emu\ot208\runs\save-standby"

.\.venv\Scripts\python.exe -m ot208 $firmware --config profiles\ot208-unlocked.toml `
  --load-state $state --window `
  --host-set "save_state_directory=$env:LOCALAPPDATA\w5200emu\ot208\states" `
  --output "$env:LOCALAPPDATA\w5200emu\ot208\runs\resumed-phone"
```

F2 saves the selected slot, F3 selects one of five slots and F4 loads it. Star
is F7 in the unified window. The current approved-profile development state is
external `%LOCALAPPDATA%\w5200emu\ot208\states\standby-cycle3-20261103.ppst`.
It retains194,613,970 admissions and consumes no new notification. Its earlier
three-policy predecessor loaded in4.007s on a recorded run. The earlier second-stop-policy state
is preserved separately with its measured2.314237s load. The original `standby.ppst` in
`cold-unified-nosim-state-v2-20261103` is preserved with its earlier strict
second-stop configuration. Use new capture directories for experiments. A
policy/backend mismatch is rejected; diagnostic dumps cannot substitute for
an archive. First GUI/keytone budgets retain their saved consumption, so
loading a Star checkpoint does not authorize another audio stop.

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

`tests/test_ot208_savestates.py` executes the external ALNL1 image from reset,
saves reset and early remapped states, restores a new CPU and compares full
banked CPU state, ordinary memory/NOR, clocks, IRQ and GPT state through equal
native continuations. The tests exercise configuration aliases and refusal of
incomplete transactions, missing histories and incoherent identity/data.

The configured adapter/routing group passed **51 checks, zero skips**, with
both supplied external images available. Native continuation checkpoints were
reset,100,000 and8,000,000 admissions; resumed banked CPU/memory/NOR, IRQ/GPT and
meter phase matched. The group also verifies that rejected data-record
hydration cannot mutate module constants shared with the active phone.
Compilation and whitespace checks passed. This is focused validation, not a
full OT-208 regression result.

The first fresh normal-profile NoSIM attempt reached native readiness at
194,613,970 admissions, then correctly refused the generic archive reader's
functional read across the retained opaque boot-word slot. The serializer now
uses an optional model archive-inspection hook, bounded to exact declared
ordinary regions. It reads representative bytes diagnostically while retaining
the separate uncertainty owner; ordinary functional and native reads remain
guarded. Eight affected checks passed with zero skips: the issued-guard
archive round trip still rejects a functional read and an actual native LDRH,
five negative cases reject MMIO/partial inspection, and the two early native
continuations still match. The issued-guard fixture is explicitly isolated;
it does not claim a new native boot admission.

## Accepted warm NoSIM and internal Star continuation

The external `cold-unified-nosim-state-v2-20261103` run executes the normal
selected profile from reset with unchanged execution-source hashes, no class
upgrades, guest patches or reused NVRAM. It reaches the original NoSIM key
setup at `0801C642`,194,613,970 admissions, and saves the complete live phone.
Its boot includes only the normal contact6 down/release; there is no postboot
contact or native MMI key dispatch at this checkpoint.

Cold readiness took448.307534s. The genuine `standby.ppst` is6,710,612bytes;
SHA256 is
`584d54d85174cfeda080318f31dd63992dbd268759a1ee62bc5b1bc2e32d1300`.
Loading took1.701502s. Original and restored phones matched all18,041 canonical
guest-graph nodes and aliases, all CPU banks/CP15, ordinary RAM/NOR, clock
counts and native admission phase. The state retains2740 pending DSP command
records,8208 whole-job receive words, one spent initial playback input, and
unspent first-stop/keytone budgets. Existing unknown boot-word bytes retain
their functional-read guards.

The original and restored phones then execute the same internal-contact Star
probe. Each reaches the visible editor glyph at196,608,230 admissions and
native frame19, with1632changed pixels,64dark glyph pixels and UTF-16 `*` in
the native editor. Canvas SHA256:
`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
All18,232 canonical guest nodes, CPU/RAM/NOR and timing fields match again.
Both genuine final archives are retained externally. The second native MMI
dispatch is the editor's own replay; it is not labelled a physical release
callback.

`tests/test_ot208_warm_savestates.py` passed **three checks, zero skips** in
30.42s with `OT208_WARM_STATE_RUN` and `OT208_UNLOCKED_FIRMWARE` configured.
The checks load genuine archives through the regular fresh-machine loader,
verify NoSIM positions/budgets, compare the actual uninterrupted/restored Star
archives, and rerun unchanged native execution from the standby archive to
the same visible glyph. They never import diagnostic RAM or synthesize saved
request histories. `tests/ot208_state_comparison.py` supplies the pure graph,
alias and architectural-state comparison; stale save-time clock/binding caches
are normalized to live observations without modifying either phone.

This establishes the warm **internal-contact** GUI transition, not physical
keyboard acceptance or general audio completion. Subsequent work separately
selects the user-approved second-stop policy and reaches its native state2;
that new scope is not retroactively attributed to these first-Star captures.
Loading alone never adds input credit or bypasses an assertion. Further
application lifecycle and physical-key coverage remain separate work.

The subsequent normal shared-window run confirms the user's on-screen Star
button reaching the same native editor; it has no raw physical keyboard
records. The final focused window/CLI/original-launch, actual shared capture,
current-source reset acceptance and real-archive continuation group passes
**131 checks, zero skips** in44.14s. This is focused validation, not the full
repository suite. A separate dummy-SDL preview of the real saved Star archive
matches every scaled native LCD pixel without executing the CPU or publishing
host input. See [shared-window scope](shared-host-window.md).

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

Selecting a different hardware input policy is a separate prospective action.
The user approved the second-stop7/42 policy; a reproducible tool upgrades an
earlier genuine NoSIM/Star/pre-store archive without executing the CPU:

```powershell
.\.venv\Scripts\python.exe scripts\upgrade_ot208_second_stop_state.py $firmware `
  --input C:\captures\ot208\standby.ppst `
  --output "$env:LOCALAPPDATA\w5200emu\ot208\states\standby-second-stop.ppst"
```

The output must be new and external. The tool regular-loads the old state with
the second policy strict, refuses an already set stop flag or existing new
pre/request/input/invalidation history, then selects only the approved future
policy. It preserves the input and verifies full banked CPU/CP15, RAM/NOR,
clocks, keypad, SHERIF uncertainty and previous input histories through a normal
active-profile archive load. It executes no instruction or contact and creates
no request age. Fourteen configured checks pass without skips. A state already
after the second producer cannot be upgraded to repair missing observation.

The same tool now has explicit `--policy second-keytone-start` and
`--policy third-wt-stop` targets. Each changes only that future capability;
earlier targets leave later input policies strict. Third-stop selection permits
the verified pre-store boundary or genuine earlier released standby/editor
states with the matching old finite budgets, drained contact ring and no new
request/history. The later producer must still execute and pass all its guards.
Seven third-selection checks pass with external archives and no CPU execution.

`states/standby-current-20261103.ppst`, outside the repository, retains the
original194613970 admissions/device221121969 and selected the then-current three
future audio policies without changing guest memory, clocks or older budgets.
SHA256 is `08b8c2fd25e95030718a40732211d43f46cbc59f217a4003a05d2850bf1cf5b8`.
A normal matching-profile load followed by the internal Star probe takes4.007s
to load and4.706s to its visible native frame in
`current-warm-star-20261103-191921`. Instruction/device positions196608230/
226715639, frame19 and both native callbacks match the earlier uninterrupted
run exactly. Source hashes remain unchanged during this check. These are
single-run timings, not universal load or emulation rates.

The historical V18 complete model identity was
`coherent-native-boundary-keytone-power-cycle-histories-v18`; container and
adapter versions remain1. V13/V14/V15 separately add the third stop, third DSP
masked clear and two-phase analog shutdown owner/append-only publication.
V16 adds the new independently observed fourth programming job, its shared AFE
backing and fresh AM handoff history, with older programming records retained.
V17 adds the independently selected finite third tone-start history; V18 adds
its separately recorded native zero/FF output owner and append-only authority
tuple. Request, first wait, source snapshots and output records restore together.
Only exact older identities may omit their fresh additions. Current archives
must retain all source fields and correlate completed low2 publication with
both actual accepted-store observations. A malformed current archive cannot
drop a prior history by claiming an older schema.

The resumable native `*1` frame is separately documented in
[its acceptance record](native-star-one-transition.md). Its profile predates
third-stop selection; load it with that policy strict or perform the explicit
prospective upgrade. Archive profiles must match. A later checked-in policy
change does not silently grant input credit to an older archive.

The explicit `--policy keytone-cycle3` tool target selects only the new future
tone capability. It also supports the verified earlier released standby state,
where no new programming/request/wait exists, and the actual E6 boundary after
the fourth programming job. Forty-two target checks pass with no skipped
external cases, including input preservation and normal active-profile reload.
Earlier tool targets keep this later policy strict. The matching prospective
standby archive above has SHA256
`91b5456e729c5e60eb3573c75f5f39dc59141e5b1d90e8f6adaf951007711326`;
selecting it executes no CPU instruction or guest write.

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

`current-cold-reset-star-20261103-202755` starts the final profile from reset
without class upgrades, guest patches, reused NVRAM or reconstructed histories.
It reaches the original no-SIM checkpoint at194613970/device221121969, then
native Star at196608230/device226715639, frame19/two callbacks. Source hashes
stay identical. The563.967s total includes capture/roundtrip work and concurrent
development checks; it is not a matched startup performance measurement.

Its fresh `standby.ppst` has SHA256
`c00487f4650fa511a3f4ce16c85fbaef7002940ba4f7d1622955cb34ccbebed7`; all18,069
canonical model nodes, CPU banks/CP15, ordinary memory, NOR, clocks and aliases
match its normal restored machine. Its `star/star.ppst` has SHA256
`4f5bc45cddcb7ca3446b81d59b94791ac6522f667fc6da97519e016d6efa5714`.
Four configured current-source checks pass0skip, including normal Star
roundtrip and equal native continuation.

Older golden archives predate three passive cursor observers. The legacy-Star
regression requires those owners to be absent from the original schema and
independently unissued, with current counters equal to actual accepted stores
and old countersNone. Only these three scalars are projected in detached test
fingerprints for that historical comparison; phones and saved histories are
never modified. All old guest state/aliases remain exact. Current archives
continue to require strict complete-state equality, including these counters.
