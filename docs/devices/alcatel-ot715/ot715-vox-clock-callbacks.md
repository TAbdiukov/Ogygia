# Killer shooting and source-zero VOX clock ownership

## Report and native reproduction

**VERIFIED OBSERVATION (2026-10-07):** shooting toward Killer Expo's
looping gate on the right exposed the client5 clock trap at `03C02482`.
The external OT image SHA256 was
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The reproduction used original keypad contacts and unchanged firmware code.
No game coordinates, gate state, dispatcher returns or DSP responses were
written by the replay harness.

The earlier short `6,5,2,5` capture covered one accepted VOX request. It did
not establish repeated firing or right-gate collision coverage. In the wider
mixed-contact replay, a native clock request at tick17576 retained task17E0
in `25D4`, a valid pending descriptor and an idle VOX endpoint. The old guard
required task1A20 for a request and trapped. A replay waiting500 board ticks
at the initial game checkpoint reproduced the same rejected task17E0 request
at tick13984 on its first physical5 contact. Thus the failure is not exclusive
to a gate collision: the interrupted task can vary before a projectile arrives.

Private evidence is in `killer-clock-20261007/`: the original
`callback-contract-original/` capture, `gate-clock-fixed/` and
`mixed-clock-fixed2/` retain traces, clock contexts, committed LCD captures
and transport/PCM evidence. These use the current v3 layout and unchanged
client5 virtual-board clock policy.

## Callback ownership

**VERIFIED OBSERVATION:** client5 activation is reached through the native
source-zero action6 dispatcher while `25D4` still names the interrupted TCB.
The source-one frame-depth counter is zero here and cannot identify this
owner. The original source-zero snapshot remains open, its cached IRQ word
at `03080906` has bit2 set, and the original dispatcher has cleared the
pending-action flag at `03093DA4` and selected action6 at `03093DA8`.

The guard binds this observed stack instead of granting more TCBs direct
clock ownership:

| Native return | Meaning |
| --- | --- |
| `03CD84F9` | Action6 callback's indirect VOX driver call |
| `0000CB7F` | Original action dispatcher |
| `0000632B` | Source-zero worker's dispatcher call |
| `0000640D` | Source-zero service handler |

At client5 lookup SP, these returns occur at offsets52,60,108,140 for a
request and36,44,92,124 for a release. The different offsets come from the
original activation/release pushes. The entire stack extent must remain in
writable mapped memory and aligned. The copied handler, worker, dispatcher
and ROM action callback must match their original external-image bytes.

An open source-zero snapshot or any retained return marker identifies a
callback candidate. Every candidate requires the complete callback proof;
an altered flag, IRQ cache, snapshot or return cannot fall through to the
legacy task check, even when the interrupted task happens to be1A20.
Direct request/release and task16E0 owned-cancellation contexts retain their
existing checks when neither callback marker is present.

Both routes still require the original activation-index4/client5 map,
activation flag, wrapper registers/returns, unchanged driver code, stream1,
selector/state, mode12 ownership and descriptor plan. Requests require an
idle endpoint with its pending descriptor. Releases require its owned
stopped/released generation with balanced START/STOP counts. The original
instructions update clock reference counts; the host does not insert a
clock request, skip a routine or fabricate playback completion.

## Retired EOF and queued cancellation

The wider replay independently reached an already queued1918 after all57
`shoot_1.vox` DATA frames and natural EOF/STOP. It correctly had no active
cancellation token. The cleanup now admits only this exact retired native
context, retaining EOF and the unchanged cancellation count. See the
[EOF/queued1918 evidence and negative checks](ot715-vox-resources.md#eof-and-queued1918-cleanup).

## Native replay coverage

Before the final fail-closed tightening, `gate-clock-fixed/` used500 ticks
of native waiting, ten physical5 contacts and10000 ticks of dwell. It reached
the original wall/tile test at tick15657, coordinates41,102; the following
task17E0 clock request at15672 succeeded. A later projectile reached the
original slot3 sound call at `03EE5B28`, tick23788, coordinates191,102.
The game then requested the original A608 `explode_2.vox` resource. The
capture ended idle at26514, with four START/STOP/RELEASE/cleanup cycles,
192 DATA packets, two native cancellations and no host output error.

The mixed replay used80 original movement/fire contacts and6000 ticks of
dwell, reaching40506 without trapping. It observed two original slot3 calls,
15 START/control operations,514 DATA packets,14 STOP/RELEASE/cleanup cycles
and ten cancellations. Its fifteenth request had reached EOF but remained
controlled at the bounded endpoint; this is not a claim of15 completed cycles.

These captures establish native sequencing and rendered PCM for the observed
cases. They do not establish physical handset sample-clock calibration,
amplifier response or every possible game event. Firmware, saved states,
NVRAM, traces, screenshots, decoded PCM and build outputs remain ignored.
This guard change adds no saved fields or factory-layout revision; matching
current-v3 states continue to use the existing archive contract.

## Focused checks

The final callback/activation selection passed **158 tests, zero skips**.
Positive cases execute original activation/release instructions around all
four interrupted TCBs. Negative cases damage the snapshot, cached IRQ,
action selection, each return or callback code, including legacy1A20 and
the separately admitted17E0/16E0 release tasks. The16E0 negative fixture
has a valid current cancellation token, so rejection proves that a damaged
callback cannot borrow that otherwise valid release owner. Two repeated
cycles restore the original reference counts.

An independent replay with the final fail-closed source used the unchanged
v3 checkpoint,500 native waiting ticks, twelve physical5 contacts separated
by250 ticks and11000 passive ticks. It reproduced the original right-gate
collision at23788, coordinates191,102: `03EE59F6` changed tile `030123D8`
from8C toAC and `03EE5B28` requested slot3/A608 `explode_2.vox`. The fourth
clock request at23962 succeeded. At28042 the endpoint was idle with four
balanced START/control/STOP/RELEASE/cleanup cycles,192 DATA packets, two
cancellations, natural EOF and48 decoded frames in the last explosion.
There were no output errors; protected NOR was unchanged. All190 replay
source-file hashes matched before and after. Private evidence is in
`killer-clock-20261007/shared-gate-slot3-final/` and
`killer-clock-20261007/shared-gate-final-summary.json`.

The cleanup/stream/startup-cleanup selection passed **144 tests, zero skips**;
its detailed coverage is in the resource evidence above. Before the final
callback fail-closed tightening, the related voice/resources/saved-state
integration selection passed **292 tests, zero skips**, in118.52s. These
overlapping scoped results are not a full-suite count. No full regression
suite was run for this correction.

A fresh-reset recorded Cow preview and physical Back cancellation also
passed with the final guard. At17344 the endpoint was idle after33 DATA
frames/594 bytes, one cancellation and one START/STOP/RELEASE/cleanup;
EOF stayed false and no host output error occurred. The original release
retained interrupted task16E0. Evidence is
`killer-clock-20261007/cow-direct-cancel-final/`.

Debug and Release were rebuilt with the final source and passed their
frozen CPU/VOX runtime self-tests. Both independent archive audits matched
all158 project modules and `run.py` to current source at optimization0/2,
and checked the unchanged decoder DLL, rebuildable native source, metadata,
license/launcher hashes and exclusion of supplied firmware/reference media.
Their executable SHA256 values are:

- Debug: `e07ebb6963f0178c76e39c957641d832b34e50d09fec7a5cea4b0330546014ba`.
- Release: `d9d8e98f21e2aa0aaa6cac8d78939ab8fe5f546ff4ad673b38acf05319441a7d`.

These are package runtime/archive checks. Native game and preview captures
above use source and are not claimed as packaged game runs. No new packaged
four-phone boot matrix or full regression suite was run for this correction.
