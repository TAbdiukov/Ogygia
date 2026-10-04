# OT-715 bounded missing sound parameters

The supplied image's erased factory tail omits field1706. After the action
timer and DSP selector fixes, the original sound service reaches this getter
at tick7301 while consuming native event1907.

**CONFIRMED from the original binary:** routine `03C046F0` reads the current
channel byte from `0307EB88` and saves it at stack+0C. Its resource7104 record
can require an additional setting: `03C04774..4778` tests that record's byte5,
then `03C0477A` loads identifier1706 and calls wrapper `03C21880`. The original
getter returns a pointer; `03C04780` reloads the channel, and `03C04782` reads
one unsigned byte at pointer+channel. The observed channel is zero.

The byte is passed as R1 into `03C0447C`. Its zero branch reads the original
channel/routing table; a nonzero byte selects a separate fixed-value25 branch
at `03C044A2`. Its physical meaning and real factory values are **UNKNOWN**.
The C representation helps identify the sound handler but incorrectly renders
some dynamic indices as constants. It does not establish a table length.

**PROVISIONAL compatibility data:** supply exactly one zero byte, for the
observed channel-zero call only. This chooses the original table path. It does
not assert that zero means mute, emulate a sample, force a service result,
publish a reply or bypass a native timer. Other indices and other callers
remain explicit blockers until their contracts are established.

`SoundResourceGuard` verifies the exact image through the existing factory
adapter, original wrapper/consumer instructions and literal pools, the entire
synthetic tag17 record, the unchanged provisional byte, the native getter's
stack return and output pointer, and the eventual channel-zero LDRB. It adds
no CPU return or guest-state patch. Trace category `hle` records accepted reads.
Strict diagnostics install no adapter. LG W5200 does not use this module.

Regression tests execute the original resource wrapper, getter and LDRB with
external firmware. The isolated ABI fixture retains its documented mutex
stand-ins because no RTOS is initialized there; no sound-function result or
instruction is replaced. Tests cover the one-byte length, actual native load,
wrong caller/pointer/index, altered code/literals/data, and unknown neighboring
fields. Full-reset continuation is checked separately and is not inferred
from this fixture.

## Mode10/11 mask1702 and parameter rows1700

The full-reset run consumes1706 and advances to native event1921 at tick7312,
344 context switches. It requests1702 at `03C05220`. Binary `03C05224` loads a
32-bit word, shifts it by the current sound mode in R4, and uses that bit as
bit0 of native configuration word `0307EBFA`. The observed mode is ten.

The same basic block then requests1700 at `03C05248`, multiplies the mode by
eleven and uses the selected row. `03C0525A` reads its byte9; `03C05284` reads
a runtime index. The function also has a signed-byte read at `03C052C4`.
The original ROM kind table gives mode ten value zero. Continuing through that
row reaches mode eleven at tick7398/395 context switches. Its ROM kind is three:
the observed native flags select unsigned row byte8, and the signed read uses
byte7. Both modes read byte9 for the original halfword RMW of register060068C0.
Neither takes the mode-below-ten1703/1704/1705 calibration branch. Those other
factory fields remain unknown.

**PROVISIONAL data:** zero for mask bits10/11 and eleven-byte zero rows for modes
ten and eleven. These values are not recovered gain or electrical calibration.
Storage before row10 is zero padding, never authorized data for other modes.
The getter requires the exact native caller and R4=10/11; subsequent row and byte
loads require the exact base, offset110/121 and index0..10. Unknown modes, shifted
row pointers and out-of-range indices stop before consumption. The mask word
is aligned using two inaccessible padding bytes in field1701, which remains
rejected by both getter and length APIs.

Tests run the original getters, word/byte loads and bitfield packing without
replacing any sound result. They also check alignment, neighboring fields,
other modes, storage-prefix access and both valid and invalid row indices.

## Signed DSP parameter0243

**CONFIRMED:** original `03C052C4` loads the signed row parameter, `03C052C6`
sets R0=1 and `03C052C8` calls `03C029E2`. That producer forms word1 by ORing
R0 with E0, shifting eight bits, then adding the low byte of R1. It loads
command0243 from literal `03C02B64`, and queues two halfwords through `03C413D0`
and original copied routine5754. A provisional zero row therefore produces
exactly `(0243,E100)`. Native `03C052CC..52DA` immediately schedules event1922
through `03C02CE0`; this continuation consumes no DSP acknowledgement.

**PROVISIONAL silent DSP model:** retain that exact parameter after the normal
mailbox delay and preceding8300/0000 configuration. Generate no reply or IRQ.
Acoustic behavior and wider DSP reactions remain unknown. All neighboring
commands, parameter values and unsupported sound modes still stop explicitly.

At tick7400/397 switches, the full-reset trace shows the native sender combining
the preceding configuration and parameter into one transfer:
`035E,8300,0000,0243,E100`. That exact five-word batch is also supported, in
that order and under the same per-parameter authorization. Its configuration
is applied before its parameter at delayed completion. This is a native
transport grouping, not permission for arbitrary command concatenation.
The original `63B8..63C2` publish strobe combines bit8 with the **command**
count. This transfer writes0102; its separate header counts five halfwords.
The strobe must match the modeled transfer, rather than accepting any count.

Authorization observes the unchanged mode-eleven producer and the successful
native queue copy at57C6. The actual queue slot becomes a one-use token. A full
queue returns10003800 without reaching that copy and grants no token. Before
header publication6022, the actual source halfwords observed at sparse mailbox
store03C39136 (R1 minus two) must match that slot. This also handles the native
sender's wrap path, which resets consumer0307EF94 before publishing. Staging reserves the token,
and completion consumes it. The original queue, source-copy instructions and
literals are checked. Subsequent sound-state changes cannot invalidate a
legitimately queued packet; they also cannot authorize another one.

Tests execute the original signed-byte load and producer on both hook backends.
Separate native queue success/full cases run original enqueue, critical-section
and copy instructions with isolated RAM/disabled IRQ-gate fixtures. Guard tests
cover wrong queue slot, modified packet/code, replay, and state changes between
staging and completion. No queue result is replaced in those tests.

## Optional feature mask100E

Static analysis of the native event1922 handler `03C0531C` identifies
`03C054D6 -> 03C03808(1)` with sound mode11. **CONFIRMED from the binary:**
compiled tag10 metadata assigns100E a four-byte field at offset868. The
wrapper `03C21838` supplies its pointer; `03C03824` loads a word, and
`03C03826..382A` tests `1 << mode`. The observed mode11 kind is five.

**PROVISIONAL:** expose a zero bit11 only to that exact caller while its cached
feature flag `0307EB94` is already zero. Original `03C0388C..38A8` then returns
without a DSP packet or cached-state change. This is an optional-feature
selection, not a fabricated completion. Its physical function and factory
default remain unknown. A nonzero cached flag would instead require a native
0248 disable command, which is not authorized by this adapter.

`SoundFeatureGuard` checks the original compiled field offset/length/alignment,
whole synthetic tag10 record, original wrapper/consumer/kind table and outer
caller, mode and cached state, returned pointer, and the actual LDR/AND/BEQ.
Twenty isolated external-image cases cover the native no-change return,
wrong modes/callers/pointers/data/metadata, and the original mode10 path that
does not request this field. They retain only the shared resource mutex
stand-ins, not a replacement sound function. Full-reset acceptance is checked
separately; these fixtures do not establish UI boot.

## Native1918 update during rapid menu scrolling

An October4 run reproduced the reported1700 blocker with original Home→OK,
then two physical Down contacts. Each contact was held64 and released120
board phases, about9.4 presses per emulated second under the existing virtual
timebase. Host-time contacts can disappear between native scans when CPU
work falls behind, so no UI shortcut or per-key capture delay was used for
this reproduction. The checkpoint came from a previously verified cold reset
with the local SIM inserted; no guest register, instruction or UI state was
injected. Evidence is under ignored
`artifacts/devices/alcatel-ot715/menu-sound-guard-20261004/carousel-fixed-burst-release-fixed`.

**CONFIRMED:** native sound task19A0 consumes event1918 in `03C04574` while
an earlier generated key tone is stopped but its release/cleanup has not
finished. Its format3 branch calls `03C02ED4` at `03C045C2`, returning to
`03C045C6`. The original wrapper at `03C02EE8` requests1700 with mode11,
column0 and ROM kind3 (`03C46605[11]`). `03C02EF2` reads signed row byte0;
the kind3/index0 path then reads signed byte10 at `03C02F72`. The earlier
guard admitted only the initialization caller `03C0524D`, so it incorrectly
stopped this separately established consumer of the same supplied row.

The compatibility layer exposes the **existing provisional mode11 zero row**
to this exact caller only. It checks the native wrapper/output pointer,
supervisor Thumb context, current sound task, saved outer return, original
1918 message, mode11/index0/kind3 and generated-format globals. Both signed
loads require their actual row pointer, column and order. Other callers,
modes and columns remain blockers; no new field or factory layout is added.
Expected update instructions/literals are derived again from the external
image during validation, so older compatible save-state code caches cannot
omit the new guards.

Original bit packing retains configuration `035E,8300,0000`, then the native
producer `03C029E2` forms `0243,E100` and copies it into the normal queue.
Its actual successful queue slot becomes the same one-use transport token
used by initialization. A full queue receives no token. The observer also
requires the original consumer return after both signed reads and the real
enqueue result. No firmware function result, CPU register, queue entry or
DSP reply is manufactured for this update.

For an existing generated key tone, the copied slot also retains its actual
request ID/generation. Only this producer's stack can attach the1918 token;
an independently recognized initialization producer cannot take ownership
while a task is suspended. After both native return and delayed E100 transfer,
the prior generation is superseded without fabricating a1919 cleanup.
The real release still completes independently. See the [key-tone lifecycle](ot715-key-sound-stream.md)
for pre-DATA callback STOP, retained FIFO and complete-state restoration.

Focused external-image regressions execute the original caller, getter,
signed loads, configuration/parameter producers, copied queue and return.
They cover mode/index/task/event rejection, altered code/literals,
row/column/stack changes and successful/full queue outcomes. Full physical-key
continuation is validated separately; unit fixture state alone is not a UI
milestone.

## Earlier full-reset result

The latest run completes the five-word batch at tick7402 and reaches tick7427
with409 native context switches. It has13 completed DSP transactions and four
replies/acknowledgements, with signed parameterE100 retained. It then stops on
missing resource1401 in the native frame/IRQ callback chain. Protected NOR is
unchanged; no GUI pixel writes are observed. The optional100E consumer has not
yet executed in this run. Evidence remains external in the ignored
`artifacts/devices/alcatel-ot715/ot715-sound-feature-probe` directory.
