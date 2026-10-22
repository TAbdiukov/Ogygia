# Native nested IRQ frames

**CONFIRMED — binary and native saved continuation:** the original dispatcher
supports nested IRQs. Native102 reaches Source0 FIRST at16BD8 with SP3C294,
LR214 and native IRQ depth2. Its previous fixed-stack service check rejects.
This is a service-frame limitation, not evidence for changing timer rates or
delaying an eligible IRQ until a host slice or outer return.

The supported16MiB image SHA256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Dispatcher runtime `[0,0x4F4)` is copied from raw `[0xC00000,0xC004F4)`;
Source0 Thumb handler `[0x16BD4,0x16E34)` comes from raw
`[0xFD6130,0xFD6390)`. These are separately verified copied ranges, not a global
address alias. Reset/remap remains the documented virtual board policy.

## Original entry and frame evidence

ARM040..078 saves a0x34-byte SVC frame.094..0A4 increments native byte2D35.
Only an outer entry executes0A8/0AC, saving the root task-frame pointer and
switching SP to R8-4. A nested entry branches to0C8 and keeps the current stack.
The common native dispatcher masks sources according to its table and calls
the chosen handler through020C. Source0's original PUSH saves16 bytes.

The passive103-r2 run observes040 at depth1,0A4 at depth2,0C8,020C,16BD4 and
16BD8.0AC is not taken. The local handler frame `[0x3C294,0x3C2A4)` has original
saved R4=2D35, R5=1 and LR214. Its immediate ARM save frame is
`[0x3C2A4,0x3C2D8)`, with saved CPSR13 and return PC123A8. The root task frame,
current TCB and dispatcher pointer remain separately intact. Clock, snapshot,
deadline, queued-counter and free-counter handler leases are all empty here.

The old fixed frame also happened to contain214; that coincidence is not
ownership proof. The actual original instructions and depth transition explain
the lower stack. Source19 deferred work was active; its configuration word is1
and Source0's is11. Native mask transitions support the priority-preemption
interpretation. The emulator must preserve the observed nesting.

103-r2 stops diagnostically before the original LDRH, without supplying its
value or changing CPU, work, RAM or device state. It then normally saves
`artifacts/devices/alcatel-ot756/native-source0-entry-103-r2/pre-source0.ppst`,
SHA256 `e92f432698770406923c58dc8ddae9c5b9f81f0542841e407b6d74c6caee3811`.
This is STOPPED0, not completed boot. The first103 attempt retained a host-only
JSON deque-formatting error; the corrected observer reruns the same99Q input.
No firmware, frame, time, task or interrupt cause is repaired by the observer.

## Implementation boundary

Source0v9 derives local frames from captured handler SP and retains all52 bytes
of the immediate ARM save plus the separate root task-frame identity. It checks
native depth, original PUSH provenance and aligned mapped return state. Saved
R8 is opaque preserved caller data: the dispatcher saves it before loading its
own live R8. The live service still proves the actual dispatcher register.
The conservative workspace extent is **virtual validation policy**, anchored to
the native reset SVC top/IRQ top; it is not a recovered physical RAM capacity.

Body, header, timestamps, Deadline-v3 collector and mailbox tail use offsets
within this verified frame. This creates no global memory alias. Retired
receipts retain bounded scalar geometry and never reopen reused IRQ stacks.
Depth1 captures keep their exact earlier field shape. The state adapter admits
the new Source0v9/Deadline-v3 pair jointly, preserves all previous20/9 complete
identities in order and appends only the previous pair, giving21/10. Old policy
labels cannot carry extended nested geometry; no fields or guest data are
synthesized on load. Concurrent active service leases still reject.

**CONFIRMED — native saved continuation:**104 normally restores103-r2, runs the
nested Source0 body and native header reads, then stops at a separate original
command10 store,03B4294E/LR03CD2423/SP3C22C. Its work is71452Q/17138363 instruction
entries/1422 IRQ entries. It has not yet completed this service's final ACK or
architectural exception return. The passive105 run stops before that store and
normally saves an active nested owner without CPU/frame/time repair:
`native-power10-entry-105/pre-power10.ppst`, SHA256
`fd1bc8704b5a624e90e03dd8cf844ca726e3c835ef92df2f45394e36f1030372`;
sidecar `91863544c5f7687362f7268e69de69465dc7e6a9ec0ac91792470223d70858ec`.

## Focused validation

Exact commands are recorded as argument arrays with explicit external
`OT756_FIRMWARE` in reports under `artifacts/shared/ot756-port/`. All use
`.venv/Scripts/python.exe -m pytest -p no:faulthandler` and explicit selected
files/nodes. The final intended XML union has230 distinct passing cases across
these selections, not one unchanged-tree run:

| Selection | Result and scope |
| --- | --- |
|source0-nested-focused-20261023-013|72PASS at R3;27 new plus45 retained.|
|source0-nested-opaque-r8-focused-20261023-013-r2|14 affected PASS at final R4; the saved-R8 constant check is removed and two preservation positives replace its obsolete negative. Intended Source0 coverage73.|
|nested-mailbox-tail-focused-20261023-010|62PASS, including9 new nested TX/RX counter/POLL/POP, opaque LR, returned archives and retired-stack cases; final R4 global/scoped hashes unchanged.|
|deadline-nested-collector-focused-20261023-012-r4|30PASS,13 new and17 retained; global/scoped hashes unchanged.|
|nested-irq-state-focused-20261023-011 and -legacy-focused-20261023-011-r4 and -deadline-focused-20261023-011-r5|65 distinct PASS:21 new plus44 retained catalog/archive checks, combined across the recorded revisions.|

All selected owned source/test pins remain stable within their respective
successful runs. Concurrent global-tree changes remain recorded where present.
The earlier Deadline fixture failures are preserved: its native insertion needed
the explicitly declared selected-head cache at03167C5C and an inactive free-slot
link sentinel. Those are controlled fixture inputs, not manufactured constructor
results; native17384 creates the future record. One state retry omitted the
firmware environment and produced19PASS/27SKIP; those skips are not native
coverage. The corrected failed/remaining cases pass after the fixture repair.
Original failures and superseded unexecuted fixture drafts remain in ignored
audits; no production Deadline repair was needed after its reviewed candidate.

These fragments prove their native handler/body/collector/POP boundaries, not
a reset-to-No-SIM run. No No-SIM, Home, inserted-SIM or complete boot claim
follows. Full regression remains deferred.
