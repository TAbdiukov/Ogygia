# Receive callbacks while the first WT shutdown is queued

## Confirmed native state

The persisted-cold Star path executes its existing first seven WT
notifications and42 ordered H16 inputs, with native control3 retained. It then
reaches deferred receive1120 with current/previous flags2/1002, AM state10 and
queue producer/consumer2/1. The consumed first START pair is
08184AF9/00020040; the queued OFF pair is080D97F5/0. Player state is5/0.
VBI839 and native state2 have not occurred at that boundary.

The genuine archive is
`runs/persistent-cold-first-wt-pre-rf-20261104-083400/pre-receive.ppst`, SHA-256
`fea3c67cf3141b9bcf57395e5b6c0da8d15ac2da4c52aaa60061cf4577832266`.
Its first three unchanged native receive reads publish result1120. The next
main callback1121 retains the same queue/flags; its coherent pre-read archive
is `runs/persistent-cold-wt-rf-pre-main-20261104-091200/pre-main.ppst`, SHA-256
`9a3ac84e0fc43c9dcc44d0d7d18e061e9a8196f758ae756f516eacc8eb22042c`.
This disproves the deferred-only interpretation of that pending packet.

Raw080D9F48 calls080EAA64, writes the callback/argument pair, then increments
the producer. 080EAA64 ORs2 into BB544 and clears BB4C0. The copied frame code
copies/reset flags, preserving the earlier1002 while a later enqueue can OR2
again. Supplied original C `sub_D9D54`,236398–236413, and `sub_197E38`,
436371–436380, corroborate these queue/flag operations. Their function addresses
differ from the tested image. Current flag2 alone does not identify audio:
other native receive producers also set it. Actual queue, WT request/progress,
caller and code evidence are required together.

## Narrow guarded behavior

The existing deliberately virtual job2 underflow words keep their original
request, gain, FIFO, timing, marker and finite-budget guards. A separate pure
proof permits the actual queued first-OFF context. It requires the continuously
recorded first WT pre/store/commit, all seven completed notifications, actual
stop-byte clear/control3, registered startup handle/player/asset, exact2/1
queue, state10, BB4C0=0 and unchanged enqueue/copy/off code. Existing live
AFE/VBI pending-output guards still run. No new word, IRQ, notification,
physical RF result or DSP completion is supplied by the proof.

The optional host source callback is excluded from archives even when None and
rebound to the restored phone. It reads authoritative MCU metadata for the
retained word3; it never performs a functional MMIO read or claims chip
readback. Each proof retains the actual pre-store object, native caller,
request, seven-event/control3 prefix and the first admitted word's timestamp.
Later words cannot mint that timestamp. Pipeline receipt changes occur only
after all remaining request/gain/job/epoch/marker checks pass.

The following three immediate callbacks require the genuinely published
deferred ancestor and their normal immediate caller/current-batch guards.
Their proof carries one constant-size copy of that actual deferred origin;
arbitrary immediate callbacks cannot borrow it. Historical validation permits
later native839/state2/retirement metadata to append, preserving the original
request and event prefix without rebasing its pointer or MCU control value.

## Executed continuation and remaining boundary

`runs/persistent-cold-wt-rf-twelve-next-boundary-20261104-092000` executes the
three deferred and nine following immediate reads. Native firmware then
dequeues OFF, emits VBI839 and writes player state2. All1128 DSP request
records remain pending. Source changes are empty; there are no new contacts,
guest patches or reconstructed histories.

The next diagnostic is deferred1124 at0818365E,
CPU85640622/device147148661, with flags0/2, AM0/0/2/2 and a two-entry remaining
callback FIFO. This later stopped-audio/marker transition remains separate
from the queued-OFF proof. No first-tone reply or cold Star UI acceptance is
claimed by this slice.

Validation:60 configured cases passed with zero skips in281.40s. They include
source/caller/queue/code/history negatives, optional callback exclusion and
rebinding, unchanged native three- and nine-read publication, preservation of
all prior requests/WT history, and complete normal archive restoration.
