# Unlocked firmware continuation

The user has selected the external ALNL1 unlocked package for further milestones
and approved supplying its exact clear SECRO input through an explicit
compatibility policy. Locked-image development is shelved at the authentic logo.
Hardware encryption/decryption remains UNKNOWN; this approval does not establish
or replace arbitrary Security Engine outputs.

Use the checked-in explicit configuration for active continuation:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles\ot208-unlocked.toml --window
```

It enables the approved provisioning/storage and virtual revision policies,
plus the explicitly labelled guarded DSP boot peer described below. The package
remains external; strict profiles stop on unsupported Security Engine outputs.

## Approved clear provisioning policy

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --set variant=alnl1-unlocked --set ram_size=0xa000 --set mode=ui-first --set secro_policy=provided-clear --window
```

This explicit policy validates the complete image/SECRO hashes, native wrapper
and ABI, mode, seed and every ordered source word. It supplies exactly514 words
from the external package, then disarms. Guest instructions perform all stores
to1E5A8 and return normally. No ROM or RAM task/global table is patched.
Diagnostics label supplied provisioning compatibility and the still-unknown
hardware cipher. Every other operation remains diagnostic in this profile.

Validation:46 provisioning/component/native-copy checks pass. The actual native
return at080D691E is observed only after every guest destination store; the full
2056-byte destination exactly matches the external SECURE_RO input. An actual
continuation performs76,642 native NOR program halfwords before the following
new NVRAM-encryption boundary.

## RTC alarm fields

The first approved provisioning probe completes514 ordered SECRO data pairs,
then stops on a new native read16 at80210030, PC081A6A86. Raw reader
081A6A84..081A6AA4 loads second/minute/hour/day/month/weekday/year alarm fields
at30/34/38/3C/44/40/48 into a guest-owned seven-byte structure. Supporting original
C is FBF0C, lines272455 onward. The corresponding setter1A72AC writes and checks
these fields. The [manufacturer RTC register definitions](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=173)
agree on these exact halfword registers.

The model retains those alarm settings independently of the calendar, with its
existing zero-reset/immediate-write/frozen-clock policy. It does not fabricate
alarm interrupts. Thirty RTC tests pass, including alarm/calendar isolation,
exact widths and still-unsupported holes.

The clear-only continuation reaches a second native Security Engine call: encrypt1,
source/destination1D55C, length76C, seedBB13BE00 at62D08, mode14. This operation is
outside the approved SECRO block and remains diagnostic. Its higher-level purpose
was identified as protected native NVRAM creation; the earlier514 supplied words
alone do not justify returning unknown encryption results. External capture:
`runs/approved-unlocked-alarm-fields`.

## Approved virtual runtime storage

The user separately approved a virtual reversible encoding for firmware-created
NVRAM records. `nvram_policy=virtual` requires unlocked/ui-first/provided-clear.
This public emulator format is not the physical chip cipher. Imported ciphertext
is rejected before outputs; only completed records issued by this runtime for
the same path/seed can be decoded. State is volatile and the registry is bounded.

Before a call, the read-only context guard verifies native code fingerprints,
caller/frame layout, file pathname, encryption flags, seed pointer, packed size,
live source hash, checksum and padding. The transport validates every source
word and the correct output port. An odd word count requires both native
source-only zero writes before registry enrollment. Native instructions perform
all checksum/preprocessing, output stores and filesystem calls.

CONFIRMED actual run: both ST33A000 and ST33B000 records complete475 virtual
encoding words and two source-only trailer writes. The next stop is an exact
halfword zero write at80000314, PC081AC6F8. External capture:
`runs/virtual-unlocked-nvram-first`. This is progression past provisioning and
initial protected storage, not yet native tasking or a key/frame transition.

Validation:116 codec/context/transport/native-provisioning checks pass;
compileall and whitespace checks pass. No arbitrary SE operation is enabled.

## UART gate no-op

Raw unlocked081AC6F8 corresponds to original1ACDE0: the UART gate helper
selects bits8/100 for channels0/1 and leaves the selected mask zero for channel2.
The documented PDN_SET1 write-one-to-set register80000314 therefore treats that
exact halfword zero store as a no-op. Existing retained state is preserved;
other widths remain diagnostic. Two focused configuration checks pass.

An actual fresh unlocked run then reaches50,498,540 admitted instructions and
108,045 native program halfwords before a new NOR AA/55/88 sequence at00002A80.
External research capture: `runs/live-unlocked-20261101`. Further diagnostic
continuation can reuse the paused guest while models are refined; milestone
acceptance still requires an independent clean-start verification.

## Security-sector identity and native validation

The native AA/55/88 sequence enters the selected flash driver's SecSi view;
byte loads read exactly offsets100..109 and AA/55/90/00 exits. This is the
ten-byte NVRAM LID0050 `IMEI IMEISV` request. Its logical-to-physical sector
mapping and the handset's factory identity remain UNKNOWN. Strict models supply
no data; the explicit virtual-storage profile supplies a labelled virtual slot.

Disproved policies: erasedFF bytes complete transport but fail the native
seven-byte checksum; copying the image's unmodified identity default also fails.
Descriptor5234 selects external native default082321B6, ten bytes with SHA-256
`161b0b20a90c8e9b9d3437317d97ce2a5d05014b5908995d112c3da59915be21`.
Its stored check byte is0 while actual native080CBB2C computes2.

The virtual slot now preserves that external default's first seven bytes and
last two bytes, deriving byte7 by the proved native rule: for each packed byte,
add its low nibble and the decimal digit sum of twice its high nibble; the
check digit is the negative total modulo10. Independent raw execution confirms
100 vectors. Identity bytes are read from the external runtime image, never
bundled; the guest's validator, resource flags, globals and instructions are
unchanged. This virtual test identity is not a recovered factory IMEI.

A new clean boot passes SecSi and the native identity check, reaching60,723,406
admitted instructions and124,025 native program halfwords. The next actual stop
is a sector-relative AA/55/80 erase-setup command at00002800. The nine-sector
native allocation remains the mutation boundary. Validation:113 configured
NOR/variant checks pass, including native-default identity and checksum guards.
The user's seven-minute commit hold was observed before committing this slice.

## Native interrupts, timing and task dispatch

The unlocked board now wires the bounded nine-sector erase model, shared-width
DMA/ACIF configuration, native clock table pairs, documented DSP clock selectors
and the IRQ handler's sleep-request clear. Sleep requests, DMA transfers and
unvisited completion behavior remain diagnostic. Word/halfword ACIF writes
share one retained value and preserve untouched bits.

The IRQ profiling timer reads the documented TDMA quarter-bit counter, not the
separate RTC-domain24-bit count. `tdma_divisor=32` and a zero construction phase
are explicit virtual timing policies. It advances with admitted instructions
through0..4999 inclusive. The native disable sequence programs out-of-frame
10000 positions for three interrupt events, reasserts wrap4999, sets EVTVAL4939
and waits for the counter to return to the old validation position+2. That real
wait completes; active events and changed/deferred wraps remain unsupported.
See [TDMA evidence](tdma-evidence.md).

Read-only exact-image task observers independently confirm24 native creation
returns before the strict security boundary. Controlled unlocked continuation
then reaches two scheduler entries and a fully validated L1 task dispatch, with
its native TCB, stack and exception frame. The keypad worker, task message
exchange and host-key UI transition remain unaccepted. No host scheduler or task
state is installed.

L1 reads the retained BSI D0 data word at80220008 as boot/debug context; it is
not an arithmetic result or RF measurement. `bsi_boot_data`/`bsi_boot_aux` are
explicit virtual cold-latch inputs, default0; physical reset values are UNKNOWN.
Immediate RF-transfer commands remain diagnostic. See [BSI evidence](bsi-evidence.md).
The continuation reaches62,525,217 admissions and124,812 program halfwords, then
stops on a halfword DSP patch descriptor at80310000. This address is PATCH1,
not the neighboring MCU/DSP shared-register bank. Configuration work is separate
from execution of the DSP. Validation:259 configured board/component/task checks
pass, with no claim of a new interactive frame.

## Passive DSP setup and canonical clock gates

The active board wires the bounded PATCH1 and AFE configuration components.
An independent fresh boot disproved an initially too-narrow PATCH1 assumption:
early081D3270/76/80/86 uses word stores to16 descriptors, whereas later1978DC
uses halfword stores. Both retain native configuration at the architectural
width; reserved accesses and DSP completion remain diagnostic. See
[patch evidence](dsp-patch-evidence.md) and [AFE evidence](afe-config-evidence.md).
AFE configuration support does not yet establish native audio activity.

Documented power-down registers use four canonical halfword states and their
W1S/W1C aliases, preserving the existing explicit seed-trigger policy. CLR0
B800 transforms resetB04D to004D; native DSP setup clears40 to000D. PLLCON
reads return the earlier native write only, never an invented lock/ready bit.
See [power-gate evidence](power-gates-evidence.md).

CONFIRMED clean-start capture `runs/power-gates-clean-20261102`:62,563,562
admitted instructions,124,812 native program halfwords,24 confirmed task
creations, three scheduler entries and two validated L1 dispatches. One
additional dispatch is a DRVHISR boundary and is deliberately excluded from
normal task acceptance. The firmware reaches BSI control read80220000 at
0819855C. The only rendered frame remains the native startup logo; native
key events and the visible key transition remain open.

Validation for this integration:196 configured variant, power-gate, AFE and
PATCH1 checks pass, including an independent approved-profile boot that stops
only after a validated native L1 dispatch. Strict provisioning still stops at
the unsupported cipher output, and its first-frame regression passes.

The active machine also installs the read-only
[MMI FIFO observer](queue-evidence.md). It records ordinary native queue
boundaries and accepts a two-task transfer only after matching successful
native send/receive returns, FIFO provenance and distinct validated TASK
contexts. Native queue data, status and scheduling are untouched. Diagnostics
include bounded summaries and digests; the milestone remains false on strict
boot. Validation:42 configured queue/task checks pass, including fresh strict
native runs. This instrumentation is not task-message or key acceptance.

## BSI, power-control configuration and explicit DSP peer

Native L1 configures both BSI slot banks with44 inactive event20 entries,
sets the documented passive control fields and selects44 pairs. Immediate
transfer requests and active slots remain diagnostic. APC accepts only passive
mode0/2, with documented reset2; AFC accepts disabled control0 and its13-bit
power-up period, with documented resetFF. No RF, DAC samples, data-ready flag
or completion is supplied by these configuration models. See
[BSI](bsi-evidence.md), [APC](apc-evidence.md) and [AFC](afc-evidence.md).

`dsp_policy="boot-peer"` is now an explicit active-profile compatibility policy;
all other profiles default to strict. It requires the unlocked image, UI-first
mode and startup configuration. The virtual peer validates the native reset,
clear/release sequence, live code and PATCH1/table state. Its future ready and
chunk acknowledgements are emulator policy derived from the guest protocol,
not recovered DSP outputs. It consumes only validated native patch records
and the MCU's own computed trailer; unknown mailboxes/algorithm outputs remain
diagnostic. DSP ISA execution is unimplemented. See
[boot-peer evidence](dsp-boot-peer-evidence.md).

A fresh peer-enabled run reaches the validated release with zero ready reads,
then stops at AFC initialization. Controlled continuation through the passive
AFC model reaches halfword2F00 at80200188, PC08198512, after62,564,589 admissions
and124,812 native program halfwords. No DSP upload or new frame is claimed.

Validation checkpoints:1229 configured OT-208 checks pass before the new peer
integration; the peer/profile/control integration has167 focused passes and
one original-input skip, plus49 selected peer/profile checks. Six policy-guard
checks pass. These are separate checkpoints; the earlier full run does not
cover subsequent changes.

The passive TDMA window fields BDLCON/BULCON1/BULCON2/DTXCON now retain only
their documented masks after native writes, with no invented reset or active
event. Actual halfword values2F00/971E/0035/0000 complete at08198512..8520;
the continuation next reaches BFE read80410010 at080EC180. A separate fresh
native regression validates DSP release without any ready response or patch
records. Its first expectation of bank0=000D was disproved: this fresh native
path also clears DMA bit0, producing000C. The isolated B04D→004D→000D unit
sequence remains valid but does not summarize all intervening native writes.
The corrected fresh release regression passes; the component's277 TDMA/AFC/APC
checks pass separately.

## Analog initialization and revision policy

Documented passive BFE/MIXED configuration reaches a read of80500404 whose
CALRCOUT high3 bits have no documented reset. The exact helper only echoes
those bits to their own read-only lane and a freed stack local. The optional
raw-code regression executes30 configurations with all8 possible lanes, proving
identical branches, final registers and writable outputs. An exact-PC/live-code
guard therefore permits opaque representative0 for this nonessential lane in
unlocked UI-first mode; general reads and calibration commands stay diagnostic.

The next essential unknown is analog revision80500004 at080EC38E. Manufacturer
documentation and family sources establish no handset value. Legacy8C01/8D00
workarounds do not identify MT6223, so they were not selected. The user approved
explicit virtual analog-board revision0: `analog_revision=0` appears in the
active profile and CLI. The general default isNone/diagnostic; only three
verified native readers may consume a configured input. See
[analog revision evidence](analog-revision-evidence.md). The physical revision
remains UNKNOWN, and this input supplies no algorithm/calibration result.

Controlled continuation reaches native FIR configuration H16FFFF at80410020,
PC080EC40E, after62,564,870 admissions. Validation:111 focused revision, raw-code
noninterference, profile and board checks pass; one original-image check skips
because that invocation did not configure it. Home and key/UI acceptance remain
open.

## Digital output initialization and guarded unused DSP data

The coefficient model preserves native halfword payloads while retaining the
documented ten-bit fields. The native22 writes include012A (298), disproving
the detailed manual prose's nine-bit signed range; its diagrams and overview
instead specify ten bits. The contradiction remains recorded in
[BFE evidence](bfe-config-evidence.md), without claiming a tested FIR response.

The AFC immediate-mode command now copies the native DAT0 word into its
documented digital output buffer, only after that word is known. This records
a force-power request, not a voltage, elapsed analog power-up, RF result or
ready flag. BPI likewise retains only MCU-authored configuration and digital
output. A guarded paired CON2→CON4 write records the exact native echo; its
MT6223 reset/readback/layout and TDMA-alignment effects remain UNKNOWN.

CONFIRMED clean-start capture `runs/native-dsp-boot-clean-20261102`:62,565,085
admissions,124,812 program halfwords,24 task creations, two validated L1
dispatches and one paired CON4 write. It reaches BSI D0_CON halfword177F at
080E5838. This verifies the current sequence from reset, independently of
development continuations that upgraded host models while paused.

The DSP boot-word guard is installed only with the explicit boot-peer policy.
It has not issued any representative in that native capture. All65536 possible
source halfwords execute through the unchanged return tail with identical final
registers; only an otherwise-unused two-byte RAM slot differs. The policy may
use an opaque representative there only after the complete guarded peer/table
exchange. It verifies register discard instruction by instruction, traps on
divergence, and retains byte-level guards against guest reads, instruction
fetches and functional model reads until known overwrites replace the bytes.
Named diagnostic reads may inspect the stored state. Unknown DSP algorithms
and any later consumption remain unsupported. See
[opaque-word evidence](opaque-dsp-word-evidence.md).

Validation:98 focused component/board/launch checks pass with one original-input
skip;17 CPU integration checks separately pass. The opaque-word checks include
the exhaustive raw return-tail proof. Native patch-upload, two-task message,
new-frame and physical-key transition acceptance are still open.
