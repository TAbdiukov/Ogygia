# Receive callback during the first queued Wood tone

The persisted cold-key path reaches another ordinary receive callback while
MED has queued the first Wood tone but has not executed its operation/VBI
helper. This differs from the original startup packet at producer1/consumer0.
The context proof supplies no word itself: the existing finite job2 provider
continues to own every deliberately virtual receive input and its budget.

The genuine pre-read archive is
`runs/persistent-cold-first-tone-med-prefix-20261104-110000/pre-pending-receive.ppst`,
SHA256 `7e7c3c37c4d1e2fed81664d3a4027fb680e1156d0c7e2a53605055f1e1a3ebb7`.
At CPU85658514/device147308660, PC0818365E precedes logical1128. The existing
provider has published3381 words;1132 actual MCU commands are pending. The
count is retained, not normalized to1128. FIR16 and the four MED configuration
accesses have completed. The new operation and second VBI owner remain
unissued; this evidence does not establish a new start reply or physical engine.

## Actual native ordering

AM at45BAC is0/0/3/2 with the original START, consumed OFF and new
`08184AF9/00020040` START packet. Current/previous flags are2/2; BB4C0 is0.
The native enqueue at080D9F48 calls080EAA64, which ORs2 and clears that byte.
Original C `sub_D9D54` and `sub_197E38` corroborate the producer. The raw
coefficient-copy return/caller supplies the queued callback and packed argument.

The queue is P1711/C1708. In-flight1707 is deferred3;1708 is main6,1709 is the
marker callback and1710 is NULL. Current timing is frame920/validation921/DTR325.
The previous stopped input1127 belongs to frame919/validation920/DTR324.
The marker count remains322: pending request737 replaced736, and superseded
count414 replaced413, while accepted barrier22739 is unchanged. No marker323
response is inferred or credited.

The new FIR and MED owners retain the same sealed cold-request descriptor:
native handle12700, primitive12820, and stack ILM28078. The saved R4 and
ILM+8 join to the primitive through the original native call chain; these
are allocation receipts, not an allowed-address list. The first WT's seven
notifications/42 reads, native839/state2 and later080E8F50 new-open append all
remain recorded. Earlier stopped and pending-OFF source hashes are unchanged.

## Fixed-address first-tone request

The 2026-12-05 no-SIM capture stopped at `0818365E` while the first tone's
START was queued. FIR16 and MED4 had completed for player `12748`.
This path used the established 24-byte packet prefix and left both
snapshots without a complete descriptor. The saved MED frame still pointed
to the full 36-byte request at `127D8` and the ILM at `28078`, whose
message halfword was `157A`.

The fixed-address path now seals the actual packet and ILM at the first
FIR store when both pointers, the whole packet, the MED frame, and the
firmware code match. FIR and MED carry one shared request record through
the existing receive checks. Older states without a descriptor retain
their existing prefix validation and do not acquire a past capture.

A headless replay from the user's earlier complete save reached the same
player, packet, and pending receive trap at logical request 756. The
revised run crossed the first pending triplet, continued through the
native keytone wait, and rendered Menu-opties with both contacts released.
The pre-FIR archive SHA-256 is
`4b0a7255a96893e0f5e84d195857cee9403820bf421ad15821676100b56f8a74`.
Set `OT208_FIXED_FIRST_TONE_FIR_STATE` to that archive with its same-name
JSON profile. The regression restores the complete descriptor and the native
menu in the resulting save.

## Closed context proof

`receive_pending_first_tone.py` requires the actual descriptor,16 exact
ROM-derived stores,900/100/100/900 MED accesses, the new-open append, exact
packet/flags/player and current normal callback ring. Its source factory
freshly validates both programming parent digests. Admission starts only
after the actually published stopped1127 ancestry; same-epoch immediate
callbacks may retain that first deferred origin. Later phases remain strict.

The proof is committed only by the ordinary provider after its existing
request, gain, job, timing and marker checks. Saved proofs retain the verified
source dictionary. Validation rereads actual immutable FIR/MED/first-WT
prefixes without rewriting source hashes or rebasing request age. Only the
previous MED snapshot's two explicitly shared backing projections may evolve;
its admitted records, descriptor and parent hash remain exact.

Fifty-one configured component cases pass, zero skipped. They check the real
pre-read context, pure/detached proof construction and source, queue, descriptor,
budget, marker and archival mutation negatives. A detached historical-metadata
test covers later shared-backing evolution; it supplies no CPU execution or
hardware result. Native installed reads/save-state acceptance is recorded
separately by the integration owner. Use external
`OT208_PENDING_FIRST_TONE_RUN` and `OT208_UNLOCKED_FIRMWARE`.
