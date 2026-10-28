# OT-756 serial transmit-completion evidence

## Retired-controller status reads after a task switch

**CONFIRMED — binary and native diagnostic replay:** corrected-clock native244
stops at copied `164DA`, reading halfword STATUS at `06009804`. Probe247
reproduces the original failure from healthy241p15. Its R3 instruction journal
ends with the original architectural exception return and then `164DA`.
At that point the clock request is clear, both descriptor stack pointers and
the shared selected-descriptor word are zero, and the FIFO and ADC are idle
and empty. The original failure and refused final save remain preserved.

Original `164D0/D2` checks the shared owner before the separate STATUS reads
at `164D4` and `164DA`. A task switch after that check can let another native
call retire the controller before either read resumes. The original loop
checks arbitration again afterward. This is a read of current empty STATUS,
not ownership of the retired transfer.

The additional admission is limited to those two original halfword reads.
It requires the exact image/copied code, native descriptor templates and saved
channel, cleared ownership words, original register/frame inputs, a live
current task stack and sentinel, no IRQ or architectural transaction, and
independently validated idle, empty endpoints. It returns empty occupancy;
it creates no received byte, transfer, completion, clock request or owner.
Active transfers and pre-queue/data accesses keep their existing guards.
Saved fields and policy identities are unchanged.

The new controlled cases execute original `16410`, complete its actual queued
write, execute another original zero-count `16410` cleanup, then restore the
declared first task context and execute its original poll/arbitration/return.
Task interleaving is an explicit fixture input, not execution of the complete
RTOS scheduler. Both STATUS sites also pass public archive replacement,
resave and native continuation. Seventeen atomic negative cases retain the
type, code, frame, current-task, byte, active-transfer and lease boundaries.

Focused106 passes all **21 new and 98 retained serial cases** across
`test_ot756_serial_retired_poll.py`, `test_ot756_serial_fifo.py`,
`test_ot756_serial_two_descriptors.py`, `test_ot756_spi_slot2.py` and
`test_ot756_serial_state.py`, with no failures, errors or skips in those files.
The joint batch is **416 PASS / 2 FAIL**; its two catalogue fixture failures
are separate from this serial result. The catalogue repair's focused107 run
passes52 cases. These are focused checks, not a full regression or successful
corrected-clock boot replay.

Ignored evidence:

- `native-serial-context-247-r3/original-serial-context-trap.json`, SHA-256
  `1f33a91f880112e18805389546ea9fda4195f5feb1bead2849d0e5e15f4a7af0`.
- `hle-investigation/serial-retired-status-2026-10-25/repair-pins.json`, SHA-256
  `f9357e309453f825102b4f25d940144ffa689fd6949743b2d0e4ca122642fd72`.
- `artifacts/shared/ot756-port/focused-106-bank2-serial-host-20261025.xml`,
  SHA-256 `8e40fd9274741e57bba3f83ede5799e91d2c7751af2ee2f198a92780c2ee1877`.

## Full-battery routing and native147 blocker

**CONFIRMED — binary and native saved-state execution:** native147 reaches
original copied `000164B4` with channel2, descriptor `03168324`, count1 and
byte `C0`. Original `B27828` sends the changed byte through `B6B03C` without
consuming a peripheral reply. Callbacks `B2BC10`/`B2BC08` assert
`06008020=8003` and deassert it to3. This is a distinct selected lane on the
shared controller. The last healthy checkpoint is147p16,53 opportunities
before the trap.

The previous full-battery dispatcher interpreted every transfer as an ADC
command. The fix routes the actual second descriptor to the existing counted,
discard-only transport. Slot1 `C0` still requires its payload. Slot2 bytes
remain opaque; their meaning and physical peripheral remain **UNKNOWN**.
No audio, response packet or Boolean function result is synthesized.

**Virtual policy:** existing seven-byte capacity and later device-epoch
completion apply. Native instructions own queueing, polling, chunking, cleanup
and return. Descriptor/frame/copied-code identity, CS and transaction ownership
remain checked. The active owner survives native CS deassertion through final
reset. ADC conversion progresses independently; simultaneous wire owners reject.
Quiet ADC epochs avoid scanning historical transaction journals.

Real common `0200` reset initializes both controller views. Older full-ADC
archives retain their original parent metadata on load. Only an actual
validated queue store may recover a pristine uninitialized parent from proved
completed ADC cleanup history. No load-time command, guest write, event or time
advance is supplied. State fields, adapter version and policy identities are
unchanged. Semantic wire/CS validation precedes returning a replacement; it is
not a new pre-memory validation fence.

Focused checks use external `OT756_FIRMWARE`, `python -m pytest -p no:faulthandler`
and these six files: `tests/test_ot756_spi_slot2.py`, `test_ot756_serial_adc.py`,
`test_ot756_serial_two_descriptors.py`, `test_ot756_serial_fifo.py`,
`test_ot756_serial_state.py`, `test_ot756_battery_state.py`.

| Report under `artifacts/shared/ot756-port/` | Result |
| --- | --- |
| `spi-slot2-focused-20261023-057` | 55PASS/35FAIL/76ERROR/0SKIP; caught an invalid dormant-endpoint lease check and old fixtures using the battery-enabled default |
| `spi-slot2-smoke-20261023-057-r2` | 7PASS/0FAIL/0ERROR/0SKIP after source and explicit historical-profile repairs |
| `spi-slot2-focused-20261023-057-r3` | 165PASS/1FAIL/0ERROR/0SKIP; only the earlier foreign-owner diagnostic differed from the old expectation |
| `spi-slot2-state-repair-20261023-057-r4` | All13 affected state cases PASS/0FAIL/0ERROR/0SKIP after correcting that exact expectation |

The30 new controlled cases cover native transfers, pending/complete/cleanup
save/load, independent deadlines, old queue recovery and conflicting owners.
Two historical fixtures now explicitly select `virtual_full_battery=False`;
their data/state assertions remain. Both fixture failures were independently
reproduced with the preceding SerialFIFO implementation.

The final affected-check fingerprint is
`58391a9ceed53fc0331452193f029567fcd7688b74d284dcd51776a6677eb209`;
the six-file run is `aa6f5a4c23d826d4bd6fc10b3ae8d14ee31d547f5e7c531c5a9dc2870d3306f2`.
Only the affected test's expected diagnostic differs. SerialFIFO SHA-256 is
`8ebf60723570bfdd873674a62ff9437a2d16131b357ecd616c71b77ae67e44ec`.
These checks are not boot/game acceptance or a full regression. Native replay149
is **NOT_RUN** at the user's requested stopping point; the last native game run
remains FAIL147. Full regression stays deferred.

Ignored `hle-investigation/native147-semantic-audit/slot2-spi-blocker-proof.json`
has SHA-256 `490dd1fce63f2b2db0dbccfe18c2992c636dbfcfef93dee269a9206df1e98ab9`.
It retains original instruction spans, registers, descriptor/bytes and source
archive identity.

This endpoint concerns the supported external 16 MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
It models a bounded transmit FIFO, discard-only completion tokens and the finite
native query-error routes described below. Physical
protocol, attached peer, electrical timing and actual received bytes remain
**UNKNOWN**. The register pattern alone does not establish SPI or a slave reply.
`ot756.serial_fifo.SerialFIFO` owns policy
`ot756-tx-token-fifo-owned-material-task-query-replies-v9`. Its separate query-error component
uses `ot756-finite-startup-and-owned-native-query-error-v7`; both identities participate
in save-state compatibility.

## Task1008 finite E0 tail extension

The current helper adds only two ordered E0 queries after the existing
fourteen-query platform prefix and two proven queued jobs. Their typed route
names are `task1008-e0-first` and `task1008-e0-second`; they occupy the existing
supplemental journal. The class/field graph is unchanged, but the new helper
policy rejects v6 archives before replacement construction. It does not reset
the finite counters, remove the cap or admit arbitrary later queries.

Both require current native task1008 entryB476DD/profileB8492C,
stack0314C524/3E8h, exact image/copied receiver/wrapper code and original sparse
callers. First receiver SP=end−C0h; the second is10h higher. The first follows
B499EC→B4A8EE; the second B4A822 from the same original B4A24A parent. The first
wrapper's output byte is initialized by native instructions; the second's
uninitialized output and opaque reply scratch are not admission inputs.

**TENTATIVE — virtual error policy:** these queries reuse the existing causal
receive-error path after a later existing epoch, with no RX payload. Native
request, poll, discard, cleanup and negative wrapper returns execute. No serial
reply, generic readiness or SIM result is supplied. Active leases retain their
own live task/frame; retired route/generation/TCB chronology is scalar-only and
must not reopen expired task RAM. Saved native pending/error contexts restore
returned replacement machines; malformed owner/type/policy states reject.

`m4-task1008-error-tail-focused-001` passes **12/0FAIL/0SKIP**,26.866 JUnit
seconds/27.6453267 host seconds:8 new controlled tail cases plus4 selected
unchanged serial-risk checks. The same8 new cases are then rerun in
`m4-task1008-error-tail-explicit-seed-001`: **8/0FAIL/0SKIP**,6.690 JUnit
seconds/7.558039 host seconds. Both reports pin the same9c1ddd23… test file,
which already declares synthetic handle publication/idle descriptor inputs,
and the same production hashes. No intervening fixture change or failed run is
established; these are not20 distinct cases or a full regression. The recorded
fingerprint is `280c5d3cefda80d375eb13a09d9e01e3c4f14dd857cb605f4269023ef8da3a5f`.
See [the controlled cases](../../../tests/test_ot756_serial_task1008_tail.py).

The preceding restored native004 remains wholeFAIL at the first new task1008
query. Fresh `first-boot-serial-v7-checkpoint-001` now saves a diagnostic
checkpoint; its resume001 completes **only the first** new tail, with
attempts/errors/cleanups17 and route`task1008-e0-first`, then FAILS at a new
logger timestamp caller. The second tail is **NOT_REACHED**. No successful
reply, Home, No-SIM or SIM insertion follows. [Day-wrap](day-wrap.md) keeps the
native blocker and single full-suite result separate. The older v6 sections retain their original
validation and runtime scope.

## Virtual revision selection

**CONFIRMED — BINARY:** halfword reads of `0x0600403C` at original
Thumb sites `0x03B4A7B2` and `0x03B46868` compare whole values rather than
independent input bits. The former recognizes `0x1043` or `0x20C3` and selects
native serial packet `DE 15`; other values select `DE 0F`. The latter selects
a separate timing-window path for `0x1043`. A chip/board revision identifier is
**STRONG INFERENCE**; physical register identity and factory value are **UNKNOWN**.

The profile selects `virtual_revision_id=0x20C3` by default as **virtual policy**,
with `0x1043` as another explicit candidate and `null` for a strict stop.
Both recognized candidates and a generic zero were tested in counterfactual
original-reset runs. All reached the same later halfword configuration read
at `0x06000004`, PC `0x03B38C30`, after six completed virtual transmissions.
Only the expected `DE 15`/`DE 0F` packet differed. No second identity consumer
was reached in those probes; they establish neither a factory ID nor a boot pass.
Ignored manifests are under `artifacts/devices/alcatel-ot756/hardware-identity-probes/`.

## Original instructions and ownership

**CONFIRMED — BINARY:** raw `0xFD596C` is copied by native scatterload to
Thumb entry `0x16410`. Its arguments are channel `r0`, byte-buffer `r1` and
byte-count `r2`. It selects descriptor `0x03168314 + 16*(channel-1)` for
channels 1 and 2, manages its original stack transaction and calls the installed
pin-selection callbacks. The observed channel-1 descriptor contains odd callback
pointers `0x03BBA965` and `0x03BBA983`, with control value `1`.
The native routine continues to own admission, queuing, polling and its byte
count/status return; the host does not call a replacement transmit function.

| Register | Confirmed original access | Interpretation and limit |
| --- | --- | --- |
| `0x06009800` | Halfword writes: zero before draining/filling, descriptor control before waiting, `0x0200` at cleanup | Control sequencing is **CONFIRMED — BINARY**. General mode/command meanings remain **UNKNOWN**. |
| `0x06009804` | Halfword reads; low three bits are compared with the number just queued | Receive occupancy is **STRONG INFERENCE — BINARY**. Bit 15 prevents more TX writes; bit 11 breaks the wait. Their full/abort meanings are **TENTATIVE** physical interpretations. |
| `0x06009808` | `STRH` using an immediately preceding buffer `LDRB` | TX data is a byte carried in a halfword transaction, **CONFIRMED — BINARY**. Wider payloads are unproved. |
| `0x06009814` | Byte read at copied PC `0x16486`, followed immediately by a status read overwriting its result | Old receive content is discarded at this exact site, **CONFIRMED — BINARY**; it is not published as a response. |

The initial zero-control loop drains old receive entries until low-three-bit
occupancy is zero. It then fills TX until no bytes remain or status bit 15 is
set, writes the descriptor control and waits for receive occupancy to equal
the queued count. Native timeout and abort handling remain instructions.

The C search anchor `sub_307E74F2` describes a related loop but is not the raw
source or copied execution address above. Its navigation label does not justify
a global address translation. The executable widths and discard operation come
from the supplied binary, including the byte read lost by that C representation.

## Bounded configuration preceding the FIFO

**CONFIRMED — BINARY / NATIVE_RUN UNDER MEMORY HLE:** the preceding platform
path reaches clock-request stores at `0x03BB904A` and `0x03BB9066`, using
halfwords at `0x06000010` and `0x06000014`. Original wrappers set/clear the
same bit in their RAM shadow. The board records requested bits as **virtual
policy**; this establishes neither an oscillator frequency nor completion.

Pin callbacks read halfword `0x06002024`, initialized by original reset to
`0x8A6A`, and select bounded pin-configuration writes from its fields. The
observed low field selects `0x060080AC`, written with `3` and `0x8003` by
the two callbacks. Readback is limited to initialized configuration and original
supported consumer contexts. It supplies stored configuration, not ready bits
or evidence for an unrestricted readable aperture.

## Virtual FIFO policy and unavailable receive service

The modeled capacity of **seven bytes** and delay of **one virtual raw board
tick** are explicit **virtual policy**, not recovered factory capacity or timing.
Positive device-time advancement after CPU return starts a new epoch and
completes a due transfer; status polling does not advance it. Accepted TX bytes
belong to a bounded pending transfer. Completion publishes only a
matching number of discardable receive tokens so the original transmit routine
can observe completion and drain them. No token represents a decoded reply or
an invented peripheral packet.

Only the observed channel-1 descriptor is supported. Access guards require
Thumb SVC, the exact image, requested clock bit 4, original access sites and
the complete copied routine/pool `[0x16410,0x16524)`, backed by raw
`[0xFD596C,0xFD5A80)`. The descriptor's callbacks, control `1`, flags `7`,
active stack/global owner and ordinary-RAM source extents must match. Each TX
write must match the native source byte and advanced source pointer.

Control `0x0200`, accepted only at original initialization/cleanup sites, cancels
pending work and clears TX/RX ownership into initialized idle state. Control
zero at `0x16480` begins queuing while retaining old tokens for native draining;
control one at `0x164B4` starts a nonempty owned transfer without immediate
completion. The modeled status reports RX count and TX-full bit; other bits
are virtual zero. No abort/IRQ cause is invented.

The transmit-only endpoint admits RX reads only at its original copied discard site. An empty
discard returns a virtual zero; native code immediately overwrites it.
Ordinary receive paths at `0x03B75548` and `0x03B755CC` instead copy received
bytes into RAM. Those payload-producing paths remain unsupported and must stop;
the transmit-only discard policy cannot authorize them. The narrowly bounded
E0 failure path below does not provide an ordinary receive service. Unknown widths, controls, contexts
and protocol services remain diagnostic.

Pending TX, remaining ticks, owner, queues, control phase, clocks and bounded
history belong to OT-756 state. Their shape, bounds and ownership relations are
validated before restoration; loading does not complete a pending transfer or
invent a response. Ordinary reset creates fresh FIFO state; the original
`0x0200` command also cancels unfinished transfers. This endpoint establishes
no receive IRQ, audio, modem, SIM, AT or radio service.

The original-reset investigation under the
[memory-import HLE policy](rom-library.md) first stopped at the exact byte drain
`0x16486`, then at cleanup ownership after that drain was modeled. The scratch
`hle-fifo-probe/probe.json` was reused during those experiments and is not an
immutable record of the first stop. The named `hle-fifo-resume/` and
`hle-fifo-cleanup-resume/` run folders retain their individual manifests. Controlled endpoint checks,
later native continuation and their remaining stops are recorded in
[status](OT756_STATUS.md); neither a FIFO fixture nor this probe passes Home or
scheduler acceptance.

## Exact platform E0 unavailable transaction

**CONFIRMED — BINARY:** original Thumb helper `0x03B4A8EE` writes request
`E0` into a stack scratch byte and initializes its output byte to zero. The
helper at `0x03B4A59C` requests one transmitted byte and one received byte.
Its mixed-state bridge `0x03B6B1BC` enters copied Thumb routine `0x162D8`,
individually backed by raw `[0xFD5834,0xFD596C)`. That routine queues `E0`
plus a dummy zero using halfword stores, then waits on the same FIFO status.
This is a native software request schema; the attached peer and the meaning
of the requested bit remain **UNKNOWN**.

The exact initial platform call returns through `0x03B48D10`. Let `S` be
the copied transport's SP. Its live descriptor pointer is `S+0x04`, not the
transmit-only routine's `S`. The request/reply scratch bytes are at
`S+0x40`/`S+0x41`, saved wrapper returns are at `S+0x34=0x03B4A5B3`,
`S+0x3C=0x03B4A905` and `S+0x4C=0x03B48D11`, and the initialized output
is `S+0x88`. The complete owned caller frame is `[S,S+0xA0)`. Guarded
code includes the full copied routine/pool, original wrappers, the handle
literal at `0x03B4A66C`, platform prologue/call, callbacks and clock bridges.
The image check hashes actual raw bytes; a host cache pins the exact immutable
image and both backing references. A changed image/reference, copied-code
lifetime, caller, mode, request, frame, descriptor, handle, pin or native clock
request fails diagnostically.

**CONFIRMED — BINARY:** bit 11 of a halfword status read at `0x16394`
breaks the original wait. With the native countdown still nonzero, the routine
acquires its gate and discards its one TX token at byte-read `0x163BE`.
If subsequent occupancy is zero at `0x163DA`, it skips every payload read/store
and retains remaining-RX count one. It invokes its pin callback, clears its
descriptor pointer, writes control `0x0200` at `0x163EE`, clears clock request
four, clears the active descriptor and releases the gate. The original
subtraction at `0x16400` returns `requested 1 - remaining 1 = 0`; both wrappers
therefore report failure, leaving the native-initialized output zero. This
endpoint writes no guest reply, result, readiness flag or return register.

`ot756.serial_rx_error.ReceiveError` implements **virtual policy** for only
this exact E0 route. After its native control-one command, a positive device
advance completes a one-raw-tick event. It latches bit 11 plus one discard-only
TX token (`0x0801`), then reports `0x0800` after the native discard. Polls do
not complete the event; no RX payload or IRQ cause is created. The error meaning,
timing and absent-peer interpretation are virtual choices, not recovered
physical status semantics. The observed platform route holds native inhibit
depth one during queuing and releases it to zero during the wait. Queue and
cleanup accesses require an owned gate; wait accesses require zero depth.
Device completion and restoration do not require a particular current CPU PC
or gate depth, allowing the CPU to be stopped elsewhere between opportunities.

Pending error timing, owner, request bytes, discard token, error observation and
bounded history are serialized independently from the existing transmit queues.
Restoration checks their code/frame/count/clock/pin ownership and chronology.
The native pre-TX interval after advancing `S+0x18` but before the first data
store is accepted only at its two original instructions with coherent registers.
Reset reconstructs both components and cancels unfinished events. Native cleanup
requires an observed error, exactly one retired TX token, remaining-RX register
one, the original cleared descriptor and deselected pin. Ordinary RX reads,
other packet helpers such as `EA`, alternate E0 callers, timeout shortcuts
and concurrent old-TX transactions remain unsupported.

The native timeout is a distinct, unsafe-to-substitute path: countdown exhaustion
returns `-3` before the normal descriptor/pin/clock cleanup. No claim that every
CPU work quantum completes before that countdown is a physical timing result.
The virtual error event is causal device time; it is not a direct function return.

**CONFIRMED — CONTROLLED NATIVE ROUTINE:** with an original-reset LCD seed,
one manual entry into original `0x03B4A8EE` executes the complete native E0
request/error/cleanup route. Original return sites `0x03B4A5B2`,
`0x03B4A904` and `0x03B48D10` all observe zero. Native output becomes zero,
reply scratch remains `0x22`, descriptor/global owner retire, the pin returns to
`0x8003` and clock request four clears. Existing six TXs/13 bytes and all NOR
data/transaction fields remain unchanged; device time advances normally. This
is a controlled routine fixture after a real reset prefix, not a reset-to-E0
boot milestone or scheduler/Home acceptance.

The focused command (with `OT756_FIRMWARE` pointing to the supported external image)
was `.venv/Scripts/python.exe -m pytest -p no:faulthandler
tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py
tests/test_ot756_serial_state.py --junitxml=artifacts/shared/ot756-port/serial-e0-v2-focused-001.xml -q`:
**122 passed, one fixture assertion failed, zero skipped, 92.30 s** on frozen
code/test fingerprint `3822c0b38fe479ed9c087f2fefb4fa67cffe551d9231d43d7e03321c3779ef04`.
The sole failure compared NOR elapsed ticks despite legitimate time advancement.
After correcting only that assertion, the one affected native case passed in
**42.00 s** on frozen fingerprint
`14a9c5f9d87ccf8e2db5edd8b06db242ac18026258b0e69a141521485f3b1e04`,
with identical production source hashes. Its exact command is the same pytest
invocation restricted to
`tests/test_ot756_serial_rx_error.py::test_original_e0_routine_uses_delayed_error_and_native_cleanup`,
with XML `artifacts/shared/ot756-port/serial-e0-v2-repair-002.xml`.
The two validation manifests and hashed logs/XML retain those distinct trees.
This is 123 distinct focused cases with one fixture-only repair; no full
repository suite was run for this change.

## Initial F0 following completed E0

**CONFIRMED — BINARY / NATIVE RESET-TO-ENTRY UNDER VIRTUAL POLICIES:** after
the original E0 failure/cleanup, run `m3-context-observation-007` reaches the
original F0 transport queue command. Its copied SP is `0x29D4`, exactly `0x20`
below the preceding E0 SP. Original `0x03B4A652` initializes a four-byte output
to zero; `0x03B4A5D0` constructs request `0xF0` and requests TX1/RX1 through
the same copied transport. This observed entry is not a completed F0 transaction
or a boot/Home result.

For this F0 contract, the scratch bytes are at `S+0x38`/`S+0x39`, the initialized
output word is at `S+0x50`, and the complete live caller frame is `[S,S+0xC0)`.
Saved returns at offsets `0x34/0x44/0x4C/0x54/0x6C` must respectively be
`0x03B4A5EB/0x03B4A661/0x03B395D3/0x03B47CFB/0x03B48D33`.
The copied saved r4 at `S+0x24` points to the output word. The original caller's
preserved resource-offset word at `S+0x58` is `0x12`; the shared platform E0
output at `S+0xA8` remains zero. These relative fields identify the observed
initial platform route; other F0 callers remain unsupported.

Admission additionally requires exactly one completed, discarded and cleaned E0
transaction at `F0 S+0x20`, with idle transport and no tokens. The F0 owner and
history capture a typed copy of that retired E0 event's stack and timing proof.
Restoration validates the proof against retained history and chronology, without
requiring the overwritten historical E0 frame to retain old bytes. Current F0
frame, descriptor, clock, pins, original routines and relevant literals still
have their own live guards. Parent and helper policy identities were both
advanced for this expanded ABI/history schema.

The endpoint applies the same **virtual policy** of a delayed bit-11 error and
one discard-only TX token. It supplies no F0 reply, output word, return register
or global flag. **CONFIRMED — BINARY:** an original zero-received result makes
both F0 wrappers return zero. Original consumer `0x03B395CA` then reaches
`STRB r2,[r1]` at `0x03B395EE`, with `r2=1` and literal-derived
`r1=0x031629D5`. That guest instruction owns the fallback flag. The physical
meaning of the flag or F0 response codes remains **UNKNOWN**. Repeated F0,
other callers and the subsequent `EA` queries remain strict; this is no general
unavailable-response rule.

**CONFIRMED — CONTROLLED NATIVE ROUTINE:** one original-reset LCD seed is
followed by explicitly manual entries into the original E0 helper and original
`0x03B47CF0` caller. Native F0 return sites `0x03B4A5EA`, `0x03B4A660`,
`0x03B395D2` and `0x03B47CFA` all observe zero. The original instruction at
`0x03B395EE` receives `r1=0x031629D5`, `r2=1`; the next instruction observes
the global byte one. Native output remains a zero word, reply scratch retains
`0x22`, and descriptor/pin/clock cleanup completes. Existing TX history/counts
and every non-time NOR field remain equal; NOR elapsed ticks increase. The
fixture's scratch `0x22` comes from its controlled E0 incoming register value;
natural run 007 instead captured F0 scratch `0x2A`. The endpoint captures either
unchanged byte as ownership metadata and never supplies a response. These
manual entries are routine evidence, not original-reset-to-F0 completion or
Home/task-dispatch acceptance.

The focused command was `.venv/Scripts/python.exe -m pytest -p no:faulthandler
tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py
tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py
-k 'not test_original_e0_routine_uses_delayed_error_and_native_cleanup'
--junitxml=artifacts/shared/ot756-port/serial-f0-v3-focused-001.xml -q`,
with the supported external image in `OT756_FIRMWARE`:
**165 passed, one deselected, zero skipped, 103.42 s**. This includes 43 new
F0 checks, 71 existing E0 checks, 38 TX checks and 13 serial-state checks.
Only the older standalone E0 native case is deselected; the new native case
executes both E0 and F0 on one seed. Source/test fingerprint
`4084089a0e133a527dc9516b7f900d611f429114be930ec0ebc84b8195d2d38a`
matches before and after collection/execution. The exact command, file hashes,
scope and XML/log hashes are retained in
`artifacts/shared/ot756-port/serial-f0-v3-validation-001.json`.
This is a focused component batch, not the repository's full suite.

## Finite startup EA queries

**CONFIRMED — NATIVE RESET-TO-ENTRY UNDER VIRTUAL POLICIES:** natural run
`m3-context-observation-008` reaches the first EA queue command at copied
`0x1632A`, Thumb SVC, SP `0x29CC`. Its complete 200-byte caller frame agrees
with the independently decoded original prologues. E0 and F0 both completed
their native error returns before this entry. The intervening original TX
completed and cleaned packet `C6 1C`, source `0x0315F577`, copied TX SP
`0x29EC`; totals are seven TX transfers and 15 bytes. This observes the first
EA entry, not its completion or any later EA caller.

The validated fourteen-query checkpoint admits a finite prefix: one initial E0, one initial F0,
ten EA calls from `0x03B39578`, then two distinct EA calls in `0x03B47CF0`.
All use the same **virtual policy** of a one-raw-tick delayed bit-11 error and
one discarded TX token. No peer byte, native output, global, return register,
loop counter or PC is supplied. Other callers, packets, repeated F0 and an
additional EA attempt remain diagnostic. The preceding E0/F0-only sections
describe their earlier validation checkpoints; this section expands that scope.

For the first ten EA calls, scratch is `S+0x40`, the preserved output word is
`[S+0x54]=0x0315F460`, and the live caller extent is `[S,S+0xC8)`. Original
normal TX cleanup calls `0x03BB9050`, which loads that value into r3; the
consumer's PUSH owns the output word. No intervening instruction replaces r3.
Saved returns at offsets `0x34/0x3C/0x4C/0x5C/0x74` are respectively
`0x03B4A5B3/0x03B4ABA5/0x03B39583/0x03B47D19/0x03B48D33`.
The saved native counter is exactly `10 - ordinal`; ordinals zero through nine
must follow the completed E0/F0 history. The preserved output byte `0x60`
has bit zero clear, so ten native failures skip the consumer's conditional
additional queries. **CONFIRMED — BINARY:** this is the original failure path,
not a synthesized false reply. The physical EA byte schema remains unknown.

The later calls are individually identified by saved returns `0x03B47D25`
and `0x03B47D2B`, with extent `[S,S+0xB8)`. Their output word is the native
saved resource-offset argument `0x12` at `S+0x50`; both failures preserve it.
Its bit three is clear, so original code skips `0x03B47D32..0x03B47D40`
and retains r4 equal to one. Admission requires all ten earlier EA errors and
exactly one intervening original TX packet `CE E0` from `0x0315F57B`.
These later frames and packet are also validated by the controlled original
routine case below; no later original-reset milestone is claimed here.

EA owners and history retain a typed caller family, ordinal, shared platform
SP and a copy of the specific completed TX record. Normal TX history now stores
nullable cleanup ticks/epoch, stamped only at its original `0x16504` controller
reset after a completed final chunk. This stamp alone does not prove a guest
return: EA admission also checks the complete original TX/clock-clear code,
current native frame and preserved words, idle empty transport, packet/source/SP,
and chronology. Extra, missing, changed or uncleaned intervening TXs fail.
Historical E0/F0 frames are already reused and are never reread as old frames.

At that checkpoint, parent policy is `ot756-tx-token-fifo-platform-finite-ea-error-v5`; the helper
policy is `ot756-platform-finite-e0-f0-ea-serial-virtual-error-v4`. These identities
separate the new finite ABI and TX cleanup-history schema from older archives.
Queue, pending, error, drained and native cleanup intervals retain their own
state validation. Reset discards unfinished events and finite lineage. Focused
guard/state and controlled original multi-query cases are in
`tests/test_ot756_serial_ea_error.py`; their results follow below. No full
regression or original-reset-to-EA completion is asserted by these fixtures.

The first combined focused run on frozen source/test fingerprint
`e9cc448443ca7a4d96b8b29e6f65fe07b8a95e37f28f41bd4e1891fcaffdc4d9`
reported **623 passed, one failed, zero skipped, 369.62 s**.
The failure occurred after all ten initial EA errors completed: the later TX
proof incorrectly used neighboring literal `0x03B4AC50` and packet `CC FF`.
Original LDR at `0x03B4AAFE` uses aligned PC `0x03B4AB00 + 0x14C`, selecting
**`0x03B4AC4C = 0x0315F57B`**. Original `0x03B4A55E/560` initializes command
`CE`; cumulative pointer stores in `0x03BB9358` initialize its second byte to
`A0`. The later original `(old & 0x3F) | 0xC0` yields `E0`. This corrects the
static neighboring-buffer assumption while preserving the TX SP, count, cleanup
and chronology guards. Exact wrapper, bridge, source-initializer and relevant
literal identities are now guarded. The affected native case passes in the
repair batch below.

That frozen implementation also required every captured TX proof to remain in
the parent's 32-record history, so enough later TXs could evict a completed
startup proof and reject an otherwise valid state. The repair retains the exact
retained-record requirement for all active admissions. Only a fully retired EA
event may use its independently captured typed copy after its global TX index
strictly predates the retained window. Its complete packet/source/SP, family,
ordinal and chronology remain checked, including retirement before the oldest
retained TX starts. A retained-window mismatch is still rejected. This cannot
reopen the finite sequence or admit a new EA with an expired proof. Focused
eviction, pending ordinary TX and negative archive/lineage cases pass in that
repair batch. This remains a scoped startup contract, not a
claim of general host lifecycle completion.

The exact initial focused command, with the supported external firmware in
`OT756_FIRMWARE`, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py tests/test_ot756_platform_services.py tests/test_ot756_power.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py tests/test_ot756_signal_config.py tests/test_ot756_machine.py tests/test_ot756_machine_selection.py tests/test_machine_selection.py tests/test_device_definitions.py --junitxml=artifacts/shared/ot756-port/startup-services-v4-focused-001.xml -q
```

The affected serial repair command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py --junitxml=artifacts/shared/ot756-port/startup-services-v5-serial-repair-002.xml -q
```

It reports **245 passed, zero skipped, 241.63 s** on unchanged frozen
source/test fingerprint
`8bf6648b56a0fc82b81869e685fbd65137d25027ca271e46a65f559c6ea4f483`:
79 EA cases, 43 F0 cases, 72 E0 cases, 38 TX cases and 13 serial-state cases.
The two named shared manifests retain exact argv, environment identities,
before/after fingerprints, per-file SHA-256 values, totals and hashed logs/XML.
This is the initial batch followed by its affected repair batch; neither is the
repository's full regression suite. Full regressions remain postponed for this
and the next milestone at the user's instruction.

**CONFIRMED — CONTROLLED ORIGINAL ROUTINES:** the repaired multi-query case
starts with original reset to the LCD seed, then explicitly enters original E0
and `0x03B47CF0` manually. All 14 native queries take original zero-received
returns and cleanup. Ten EA helper returns preserve byte `0x60`; the two later
returns preserve `0x12`. Reply scratch bytes remain unchanged. Original branch
`0x03B47D42` is reached with r4 one; the fixture stops there before the next
unexecuted calls. Native normal TX history records `C6 1C` and corrected
`CE E0`, both cleaned, increasing six/13 seed totals to eight/17. Descriptor and
global owner clear, pins deselect and clock four clears at true service returns.
Non-time NOR fields remain equal while elapsed device time increases. No host
query result or global write is injected. This validates the original routines
and bounded error ABI, not a full boot, regular task dispatch, Home or the
separate fresh reset run.

**CONFIRMED — NATIVE RESET RUN WITH HLE:** independent runs 009/010 on the
same frozen final code complete these fourteen query errors naturally. Run 010
has no observer errors, and separately records all twelve EA cleanup/transport/
wrapper/consumer returns, the original loop return and bit-three-clear branch.
The next deeper queued EA caller remains strict at `0x1632A`, SP `0x2984`.
Its preceding packet is `CE F2`; it is outside this finite ABI. Run 009 retains
two observer-bound diagnostics at that new context; the corrected passive
capture in 010 confirms identical observable summaries except storage path.
Neither run completes the outer platform call or reaches E2/sample service.
See [the native timeline](native-contexts.md) for complete scope and counters.

## First queued EA query after the finite startup prefix

**CONFIRMED — BINARY / NATIVE RESET-TO-ENTRY WITH HLE:** run 010 reaches
one further EA call through `0x03B47D46 -> 0x03B3EA90 -> 0x03B41522 ->
0x03B4AD70`. At the copied queue command, `S=0x2984`; the complete owned
caller extent is `[S,S+0x110)`, with shared platform SP `P=S+0xC0`.
The preceding ninth normal TX is `CE F2`, source `0x0315F57B`, TX SP
`P-0xD0=0x2974`. Original instructions at `0x03B4AC14..0x03B4AC1C`
subsequently restore the live second source byte to `E2`. Completed-history
`CE F2` and current-RAM `CE E2` therefore have distinct guards. This is not
another instance of the earlier `CE E0` packet contract.

That checkpoint's **virtual policy** admits only this fifteenth query, after all fourteen
earlier errors have retired and exactly one further completed, cleaned normal
TX. It retains the same delayed bit-11 error and single discard token. It
supplies no payload, result, flag, queue mutation, register return or PC change.
Another poll, repeated queued job, different pending job or unrelated EA caller
remains diagnostic in that historical policy. The focused verification below establishes its controlled
original-routine cleanup; reset-to-entry observation 010 alone does not
establish native continuation.

The saved returns at `S+0x34/0x3C/0x4C/0x64/0x94/0xA4/0xBC` are respectively
`0x03B4A5B3/0x03B4ABA5/0x03B4AD7F/0x03B415FF/0x03B3EA9D/0x03B47D4B/0x03B48D33`.
The saved poll
counter is `0x7FF`; the query output word at `S+0x50` retains original callback
pointer `0x03B4AC85`. The saved result pointer is `S+0x98`, whose low halfword
was explicitly initialized to `0x03FF`; its upper halfword is not an ABI value.
The flag pointer is `S+0x80`. Its initial byte is uninitialized native stack
content, captured unchanged during transport ownership without assigning the
observed incidental `0x71` any semantic meaning. The earlier shared E0 output
at `S+0xF8` remains zero.

The native ring occupies twenty eight-byte records at
`[0x03168268,0x03168308)`. Its header has u32 head/tail at
`0x03168308/0x0316830C` and byte full/busy fields at
`0x03168310/0x03168311`. Admission reads the selected tail record's u32
callback and byte control only. It requires one pending entry,
`head=(tail+1) mod 20`, full zero, busy one, callback `0x03B4AC85` and control
two. Neither padding nor unrelated callback-table entries acquire invented
values. The actual indices are captured rather than hardcoding an initial
head/tail pair. Active state validation retains this exact ring and unchanged
flag byte until transport cleanup. A completed historical event validates its
typed captured proof without rereading ring entries, flags or reused frames.

**CONFIRMED — BINARY:** on original zero-received return, `0x03B4AD70`
advances the tail and takes its failure branch. Its own `STRH` at `0x03B4ADC0`
clears the result, its `STRB` at `0x03B4ADC2` clears the flag, and `STRB` at
`0x03B4ADC8` clears busy. These are later guest operations, separate from
transport cleanup. Passive boundaries `0x03B4ADC4`, `0x03B4ADCA`,
`0x03B415FE` and `0x03B3EA9C` distinguish output stores, busy retirement
and outer returns. Their dynamic observation is required before claiming
this queued caller completed. The physical query and peer remain **UNKNOWN**.

Guards include the original callback/queue/poll code
`[0x03B4AC84,0x03B4ADCC)`, wrapper `[0x03B4ABE6,0x03B4AC22)`,
consumer `[0x03B41522,0x03B41600)`, outer wrapper
`[0x03B3EA90,0x03B3EABC)`, dispatcher and their relevant literal/table
identities. These are Thumb code and literal/data extents individually backed
by the supported image's established upper-ROM mapping; their raw intervals
are respectively `[0xB4AC84,0xB4ADCC)`, `[0xB4ABE6,0xB4AC22)`,
`[0xB41522,0xB41600)` and `[0xB3EA90,0xB3EABC)`. Literal bytes are compared
as backing identity, not executed as Thumb. Copied receive-code lifetime,
SVC state, native descriptor, clocks, pins, ordinary-RAM bounds and original
access widths retain the existing guards. Policies v6/v5 identify the added
queued owner/history schema separately from the earlier archives.

With all three external firmware variables configured, focused verification was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_queued_query.py tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py --junitxml=artifacts/shared/ot756-port/queued-query-v6-focused-001.xml -q
```

Result: **213 passed, zero skipped**, 152.15 seconds, on unchanged executable/test
fingerprint `3e896ada3691a2e7674196eca52ecdae7045cde7ce9a1c1348eb078e05f186ca`.
There are 83 new queued, 79 earlier EA, 38 TX and 13 serial-state cases. This
risk-selected batch covers both changed production modules; it is not a full
regression. The combined original-routine fixture executes all fifteen errors,
then the original tail, result, flag and busy stores and both outer returns.
It saves/restores at separate native cleanup intervals and leaves NOR fields
other than elapsed time unchanged. Its manual E0/CF0 entry after reset-to-LCD
is controlled-routine evidence, not a complete boot. Full regressions remain
postponed for this and the next milestone by user instruction.

**CONFIRMED — NATIVE RESET RUN WITH HLE:** independent run 011 records all
ten queued-entry/cleanup/return boundaries without observer errors, including
the original tail, result, flag and busy stores. All fifteen errors retire.
It then stops at another queued caller, SP `0x297C`, whose selected control
byte is zero and whose outer saved return is `0x03B4011D`. Its tenth ordinary
TX is `CE F0` from `0x0315F57B`, with live bytes subsequently restored to
`CE E0`. This second job is not admitted by the first-job contract. The run
remains overall diagnostic **FAIL**, exit 1; see [the timeline](native-contexts.md).

## Owned synchronous query API

The historical **virtual policy**, parent v7/helper v6, parameterizes the two
observed direct callers of the original `0x03B41522 -> 0x03B4AD70` API.
Saved caller `0x03B3EA9D` selects native table control two; saved caller
`0x03B4011D` selects control zero. Both original caller bodies pass their own
SP as the u16 output pointer. Their original direct Thumb BL pair must target
`0x03B41522`, and complete caller/API/queue/poll/bridge/literal identities
remain guarded. Other callers stay diagnostic. Focused validation passes in
the checkpoint below; original-reset continuation is recorded separately.

The shared inner frame is `[S,S+0x98)`, with separate result extent
`[S+0x98,S+0x9A)`. Saved flag pointer `S+0x28` must equal `S+0x80`;
saved result pointers at `S+0x2C` and `S+0x54` must both equal `S+0x98`.
Only the original low u16 result seed `0x03FF` is constrained. The flag's
incidental byte is captured unchanged, without a factory value. Stack/output
extents exclude executable copied backing, MMIO and controller ownership
RAM, including ring, descriptor and active handle, and the distinct native
TX-template interval `[0x0315F570,0x0315F580)`. Unconsumed outer platform
words and result upper half remain guest-owned.

The five selector records required by these callers occupy
runtime `[0x03B86350,0x03B86378)`, backed by raw
`[0xB86350,0xB86378)`. Controls at record offset five are `0,0,3,1,2`;
the supported immediate arguments zero and five map to indices zero and four.
This guarded prefix does not establish the complete table extent. The policy admits only the
two observed caller/control pairs, rather than inferring an original argument
uniquely from a control byte or enabling dynamic wrapper callers.

Each queued job owns one native ring entry and a new latest completed normal
TX record: count two, source `0x0315F57B`, copied TX SP `S-0x10`.
For control `c`, accepted history is `CE (0xF0|c)`, while native-restored
live bytes are `CE (0xE0|c)`. Thus the two observed variants are `CE F2/E2`
and `CE F0/E0`. Replaying a consumed TX record cannot admit a new job.
Additional ordinary transmissions before a later job do not authorize it:
its own latest record, frame, ring, empty transport and chronology must agree.
The first job retains its exact completed fourteen-query platform lineage.

The initial fourteen events remain a separate fixed prefix. Queued jobs use a
bounded journal of the latest 32 records, with monotonic job indices and a
separate immutable copy of the first retired queued transport lease. Summary history is
explicitly this prefix plus the bounded queued journal, not a complete log of
arbitrarily old jobs. Active ownership requires the retained latest TX proof;
completed transport proofs may age without rereading reused guest frames, ring entries
or outputs. This retirement is the original bus cleanup, before native queue,
result, flag and busy stores and API returns. Reset cancels both event families. Policy identities distinguish
this state schema from first-job-only archives.

No per-instance error allowance or application result is supplied. The same
causal bit-11 failure causes native `0x03B4AD90/92` to leave its poll after the
first zero-received return, independently of the untouched query byte's bit
zero. Native tail, result, flag and busy stores still execute afterward.
Repeated successful-not-ready polling, RX payloads, asynchronous API callers
and physical peer behavior remain unsupported or **UNKNOWN**.

The focused command, with all three external firmware variables configured, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_queued_query.py tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py tests/test_ot756_irq_dispatch.py tests/test_ot756_interrupts.py -k 'not test_original_e0_routine_uses_delayed_error_and_native_cleanup and not test_original_f0_consumer_sets_native_flag_after_exact_error_and_cleanup and not test_original_multi_query_startup_keeps_native_fallbacks_and_cleanup' --junitxml=artifacts/shared/ot756-port/owned-query-v7-focused-001.xml -q
```

Result: **369 passed, three deselected, zero skipped**, 340.40 seconds, on
unchanged executable/test fingerprint
`393d2494297d7f269191b838fa08c239061485877765e485695750f0b98777e7`.
The selected counts are 111 queued, 78 EA, 42 F0, 71 E0, 38 TX, 13 serial-state,
two native IRQ-dispatch and 14 interrupt-controller cases. The three older
original E0/F0/EA cases are replaced here by the combined sixteen-query native
fixture; their other guard/state cases remain selected. This is a focused
component batch, not a full repository regression.

**CONFIRMED — CONTROLLED ORIGINAL ROUTINES:** after a natural reset-to-LCD
seed, manual original E0/CF0 entry reaches both queued jobs through original
instructions. All sixteen transport errors, native F0 fallback, ten loop and
two later EA values pass. Both jobs execute the original tail/result/flag/busy
stores and public API returns, with save/load checks at distinct store intervals.
Repeated synthetic jobs, fresh-TX/replay rejection, the 32-entry journal and
older proof/anchor lifetime are separately covered. Neither these fixtures nor
the IRQ fixtures establish native Home or a complete M3 reset-to-wakeup run.
Full regressions remain postponed for this and the next milestone by the user.

**CONFIRMED — NATIVE RESET RUN WITH HLE:** independent run 012 naturally
executes both queued jobs' native cleanup/store/API-return boundaries and the
outer query routine return at `0x03B48D32`. All sixteen errors retire with no
observer diagnostics or pending token. Its next stop is a distinct halfword
board read at `0x060068C0`, before E2/sample initialization. Overall diagnostic
**FAIL** remains separate from these scoped passes; see the
[native timeline](native-contexts.md).

## Stored clock and PWM configuration

Original Thumb read/modify/write sequences use halfword `0x06000004` at
`0x03B38C30`/`0x03B2BD0E`, with writes at `0x03B38C44`/`0x03B2BD16`.
`0x06000000` is write-only at `0x03B38C4C`/`0x03B38C5C`. These are
**CONFIRMED — BINARY** access forms. Initial preserved clock fields are zero
as **virtual policy**, with bounded storage readback; no oscillator/PLL-ready
state, frequency or physical reset value is inferred.

The four halfwords `0x06008800/04/08/0C` are owned by
`ot756.pwm.PwmConfig`, policy `ot756-stored-pwm-config-virtual-reset-v1`.
Original code updates duty/period fields while retaining other register bits.
Those preserved fields start at virtual zero. Accesses require the supported
image, complete original routine/literal identity, Thumb SVC and requested
clock bit 6. No waveform, visible brightness or physical frequency is modeled.

In the original powered-startup run `hle-pwm-resume/`, native resource values
lead to stored channel-2 duty `0x03FF` and period `0x332B` (11 reads, three
writes). This is **CONFIRMED — NATIVE_RUN under memory HLE and virtual board
policies**. It stops next at unmodeled `0x0600D800`, before LCD output or Home.
Binary/resource details remain in ignored `hle-investigation/pwm-evidence.json`.

## Two native descriptors on the existing FIFO

**CONFIRMED — binary and passive native036 capture:** original16284 allocates
two 16-byte slots at03168314/03168324 on the existing06009800 FIFO. Native
B2BC18 opens slot2, callbacks B2BC11/B2BC09, control1/flags7. Original16410
PUSH/SUB saves channel2 at SP+10; the shared arbitration word selects slot2.
The guard joins saved channel and selected slot in both directions, with exact
allocation/callback/configuration code. Unknown channel3 rejects. Historical
controlled slot1 zero remains supported alongside native channel1.

Native chunking, polling, cleanup and return execute. Capacity, completion
delay, class/state fields, policy and receive contracts are unchanged. The
existing **virtual** completion supplies discarded occupancy tokens; no peer
reply is invented. Retired state never reopens expired descriptors or frames.
Native037 completes its actual byte20, retires chunk23/byte52 and returns idle.
This is distinct from the conditional A800 serial channel, now reached by039.

The corrected [68-case selection](nor-byte-tail.md#record-c-native-parent-and-first-consumed-byte)
includes17 original two-slot fragment/archive cases and six retained serial
cases; it is the same selection, not an additional68 passes. Five native
save/load boundaries use returned replacement machines. Coordinated slot
swaps, saved-channel/code/configuration/width corruption and expired reads
reject. Initial serial001 preserves15 PASS/one fixture FAIL: the existing API
can save malformed serial state, then rejects it during replacement loading.
The corrected fixture checks direct validation and restore rejection with
unchanged live state/storage. Full regression remains deferred.

The distinct [A800 byte channel](a800-serial.md) now has its own disconnected
endpoint. Native043 executes its original open/configure/close route; its
receive side remains empty. This does not extend the9800 peer-reply catalogue.
