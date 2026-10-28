# Historical startup lookahead

This preserves the shortlist at native049. Its "current" and "remaining"
descriptions apply to that early investigation, rather than the implemented
runtime. Later [Home acceptance](home-acceptance.md), [local SIM](sim-card.md)
and [compatibility status](OT756_STATUS.md) document subsequent coverage.

This is one bounded look-ahead from restored031/native032, updated through
native049. It is not a complete reachability proof or a fixed number of fixes.
The supported image is the16MiB image identified in the [evidence ledger](evidence-ledger.json).
No-SIM/Home and SIM insertion had not been observed at that checkpoint. Full
regression was explicitly deferred for those runs.

| Family | Evidence and current decision |
| --- | --- |
| Record-C NOR writer | **Resolved within scope:** all21 original call sites have controlled coverage; native035-039 execute original programming and reach4526 completed NOR operations. This does not prove settings durability. See [NOR evidence](nor-byte-tail.md#record-c-native-parent-and-first-consumed-byte). |
| Pin/reset configuration and mixed input | **Correction:** initialized80xx fields already have Board stored-register support; they were overstated as a missing endpoint in the initial shortlist. Conditional mixed-input semantics still need evidence if reached. No ready input is authorized. |
| Secondary serial channel | **Resolved within scope:**039's A818 stop is preserved. Native043 now executes original open/configure/close with an explicit disconnected [A800 endpoint](a800-serial.md); receive data and hardware IRQs remain unavailable. |

The practical remaining shortlist is **one observed hardware-completion
failure and one unresolved GUI handoff before No-SIM**, followed by a separate
SIM-transport implementation. The two pre-screen areas may share a cause;
their independence and the total remaining fix count are **UNKNOWN**. The
second descriptor on9800 is resolved separately and is not A800.

## Current completion failure

**CONFIRMED — restored native049 with HLE:** the ordinary-task logger now
accepts its original primary/ring timestamp reads, retaining event11/tag9025,
native publication, gate release and subsequent policy decisions. This removes
the timestamp admission stop and exposes an earlier native wait timeout.

Original B2544C configures802C/8028, then B24F46 waits for event mask0x1 and
schedules a timeout with native parameters300/3. B24F32 runs in task1006 at
Q103009, setting byte0315F700. At Q103010 the original kernel wait returns0
to task1007; the timeout byte is1. B7EB14 forwards flags9025, whose bit15 is
set, and the enabled native logging policy enters B5CC40's error path.
Whole049 then **FAILS exit1** on error cleanup's halfword write0 to0600601C,
PC0001BD1E/LR03B7E175/SP0314C0A4/CPSR60000033. The queued-timer model rejects
this task-origin disable. Extending that error path would not resolve the
missing normal completion.

**CONFIRMED — binary and048p4 archive inspection:** external IRQ10 would
dispatch through B24CE6/B24BC0 and an indexed02100000/02180000 interface.
Its callback table distinguishes readiness event1/B24EBB from event63/B253C0;
the latter can signal this wait's event group. Under the current unavailable
startup route, source10 was never installed: its vector is still C00529 and
its mask bit is set. Device identity, required completion packet and the
correct available/disconnected policy remain **UNKNOWN**. Stored80xx fields
alone do not implement the protocol. No additional DSP reply or host event
signal is justified. The virtual32-tick work ratio could affect timing, but
no comparison establishes that it caused this timeout or recovers a physical
CPU/peripheral rate.

Native049 ends at103012Q/53082993 instruction entries/3296384 virtual ticks,
with16404 completed NOR operations and none pending. Its passive observer has
zero errors and unchanged CPU/work checks at all captured sites. There are no
new LCD samples or notice/text hits. Latest safe state remains048p4; see
[saved progress](saved-boot-progress.md#task1007-timeout-and-public-logger).

## GUI handoff and later SIM work

The GUI is inside original startup callback DD7AEC, suspended while waiting for
message5001/property01870024. **Correction:**5001 at DF51A4 is an expected reply
message ID; it does not establish a destination task. The request uses message
5000 and native endpoint5003. Two owned request clones remain in class1's
deferred FIFO while that object's state is3. Original D11474 responds to native
message1003 by moving class1 to state2 and scheduling deferred replay through
CE763C/CF00EE. CF0134 replays later and can stop if state3 is reentered.
Joining the current hardware wait to that1003 publication, then
the native class12/event01BB notice, remains unresolved software work.
It is not evidence for supplying a GUI flag, task return or DSP reply. The
inspected text decoder, LCD and memory primitives already execute or have
their documented model contracts.

SIM insertion later needs C300/source8/ATR/byte transport and native acceptance,
beyond the implemented stored C300 bank. A bounded contract/test plan is retained
as investigation input; no SIM transport or host insertion option is enabled.

Native032 now transmits035E/0300/0000 with header0305, wire6 and strobe0101,
retiring ready3 while retaining exactly two A8 replies. Native code owns its
countdown2/flag08 and later192A message; no third response or extra countdown
interrupt is supplied. Completed NOR operations advance154→178 before the
new writer-parent stop. These are runtime observations, not settings durability
or visible No-SIM acceptance.

Much of the elapsed work has been original filesystem/resource initialization
and service waits. Several stops also came from narrow helper/caller coverage,
including the finite TX catalog. A bounded general transmit contract could
remove those artificial stops; it would still need live producer/queue,
instruction, width, publication and ACK proofs. Receive success remains a
separate evidence-gated contract. Save-state progression retains executed work;
it does not repair guest state or count as a new cold boot.

Saved037p3-p10 retain the same1881-byte native relocation, with remaining bytes
1760 -> 448. By038p6 it has completed and the original request has advanced.
Thus tiny requests can trigger kilobytes of copying; NOR operations are not
request counts. No total startup-work estimate is established. See
[diagnostic volume](performance.md#storage-initialization-diagnostics).

ZIP-only ownership checks of ordinary saved states show accepted queue counts
18 ->16 ->13 ->9 ->5 ->3 through048p4. The last state still owns an active
request and two queued requests. These are saved-checkpoint counts, not the
later fault's exact count or an estimate of future producers. LCD unchanged-pixel
caching is already present; these runs have emitted only the startup logo, so
seconds between new frames cannot yet be treated as a measured UI frame rate.

## Static SIM notification producer

**CONFIRMED — original binary, static inspection only (2026-10-21):** image
SHA256 `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The reference C was used for navigation; the producer, dispatch and publication
instructions were checked in the original Thumb code. D480AC initializes native
class0x12 object033BD714 with vtableD496E8. CE5CA0 handles SIM-service replies
12A9/12AB/12AD/12AF, whose status is decoded by CE622E. Two paths must remain
distinct:

| Native result path | Publication |
| --- | --- |
| Initial12A9 failure | CE6468(operation1, status1) publishes5163; this is not the No-SIM notification. |
| Later12AF error/default branch | CE6468(operation3, status1) publishes510A with one status byte through CE49DE. |

D27580 accepts510A only while class0x12 is active, then calls
D2D57A/D2D21E. The latter also requires native interface033BD7D0's bytes+0xE
and+0x11 both equal1 before publishing subtype83/status at message+0x14 through
D273D4/CEFEE4; it clears the notification byte afterward. The known GUI mapping
then selects event01BB/class0x12/sub83, whose DDAC9C consumer requests text
resource1663 for status1, or2532 for status2.

**UNKNOWN — native reachability:** no new runtime observation establishes that
the current absent-card path reaches510A with these interface flags armed.
The E0/A8 virtual status0 replies do not prove that join. The stored C300 bank
and one discarded C314 read do not implement consumed C314/C320 status, card
bytes or IRQ8 transport. Whether original timeout/error processing suffices
before another register boundary remains unobserved. No host publication of
510A, GUI callback, interface flag or byte032CC680 is supplied by this analysis;
No-SIM rendering and later SIM insertion remain unobserved.

## Initial SIM failure reply and native066 saved state

**CONFIRMED — original binary, static inspection:** for the same supported
image above, initial failure5163 has a system startup consumer. CE49DE sends
to the cached halfword033BB6C4; CF057E/CF0584 resolve native endpoint5002
and retain its handle at033BB44C. CF0706's receive loop routes51xx messages
through CF0766 to CEC84A. The5163 switch entry at CEC9AA is07AC, selecting
CED838. That case retains system byte033BB8F3 as1 only when it was already
nonzero and the reply's first byte is0; a failure byte1 clears it at CED834.
It does not directly choose a text resource or issue12AE.

This case can still resume native startup work. Its common tail runs through
CEDD5E and checks the callback FIFO at033BBAAC. If nonempty, CEDE84 through
CEDF26 removes the first callback record and invokes it through B6AD94.
The original callback `[CF06A0,CF06BE)` sets033BC4D1 to1 and, if033BC4D0
is0, calls CE783A with mask0x2000 for framework reevaluation. This is an
indirect continuation, not proof that5163 itself renders a No-SIM notice.

**CONFIRMED — ZIP-only ordinary saved-state inspection:** native066 progress0005 at
Q36992 contains manager event1A02/status7, SIM-service state2 at033BB7F0,
mode4 at033BB6C3 and cached destination005A at033BB6C4. The resolved5002
handle033BB44C is also005A. System byte033BB8F3 is0; the callback FIFO
contains one record whose callback is03CF06A1. Class0x12 object's byte+5
and the interface notification bytes+0xE/+0x11 are still0. The stored C300
bank is now initialized, so native reset/timeout processing has progressed
beyond native064's pristine bank. These values are a checkpoint observation;
they do not establish that a particular5163 delivery or callback has retired.

Evidence is the ignored archive
`artifacts/devices/alcatel-ot756/native-mailbox-enqueue-resume-066/progress-0005.ppst`
(SHA256 `6510e5b9f11f10b347c3351bbf1a2d3b9f84b0c1634a03fb4327c4e3746fc99d`)
and its ordinary-save metadata
`progress-0005.json` (SHA256
`ad5ddbadcff70d8e13d61ebdb191b91b61dd354fc2e5a2b62a4e9ab1a64fd6a7`).
The inspected `memory/03000000.bin` is3992504 bytes, mapped as ordinary
read/write RAM, SHA256
`ca2ab998c69d9c26bf4b637a1432816a327118b2160609ae2634527e5ec9d38e`.
No emulator load, CPU execution or guest mutation was used for this check.

**UNKNOWN — later request and display join:** the native path from this
initial failure/startup continuation to SIM-service state5 and12AF, or to
another notice with identifiable text, has not been established. In
particular, the observed GUI event27/popup-builder call does not identify
resource1663/2532 or prove No-SIM rendering. No extra card status, IRQ8,
message, flag or GUI callback is supplied to bridge that gap.
