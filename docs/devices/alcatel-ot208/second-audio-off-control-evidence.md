# Second native audio-off control clear

This is a separate MCU-output confinement owner for the second native
`5800037E` masked clear. It adds no DSP reply, interrupt, sample, readiness
value or physical audio completion. The first clear and the two separately
approved seven-event WT histories remain intact.

## Actual arrival and source knowledge

**CONFIRMED runtime:** the approved second WT service executed all seven
notifications and42 guarded reads, authored its native control3 and captured
the native second `80320004=0839` output. The resulting complete capture is
`runs/second-stop-approved-20261103-163218`. Its diagnostic reaches H16 read
`5800037E` at `080D9856`, admission198629058/device361389180. The genuine
`next-boundary.ppst` archive is before that attempted read's admission:
198629057/device361389179 at the same PC. This one-admission distinction is
not a missing instruction or a reconstructed device epoch.

| Evidence | SHA256 |
| --- | --- |
| `next-boundary.ppst` | `476f4e2f71a974563402be368a11b52bc2b642fc5bcc902e4fde2e67738e22e5` |
| `boundary-diagnostic.json` | `42ce7f7f321c7a3a88cd2336b930755f6461467fe1aac62a96ec85dbc3276f4d` |
| `diagnostic.json` | `089978b0ed90ac26f5a4c72b29ec455dfa5749aa9fc2431b53f2a018775b4287` |
| `low-ram.bin` | `fb1732b103de4111bdc85f8032b438a4ef7af4904ff2e30578d0ac48002d5850` |
| `sram.bin` | `f36758d3c373cf721c5d05de83ff29ffd0cc2b695cdcc048c0302c35c4765338` |

The authoritative word already has representative0000, known mask0003 and
unknown maskFFFC from the completed [first clear](opaque-audio-off-control.md).
It is absent from the fully known word map. The new request does not establish
any of its upper14 bits. The native AM structure now contains
`state=0,countdown=0,producer=4,consumer=4`; its fourth queue packet at
`45BD4/45BD8` is callback `080D97F5`, argument0. Both earlier packets and the
second start packet remain present. The live frame is `SP=40005C34` with the
native callback/dispatcher/copied-frame return chain.

## Raw, C and matching-family evidence

The original unlocked instructions are unchanged:

- `080D9856`: H16 load intoR1.
- `080D9858/5A`: shift right2, then left2.
- `080D985C`: H16 store to the same word.
- `080D985E`: return to the native AM dispatcher.
- `080D977E`: unconditional branch to `080D9784`.
- `080D9784`: overwriteR1 from ordinary AM state0.
- `080D9786/88`: overwriteR0 and all condition flags before the conditional
  branch at `080D978A`.

Thus the upper14 bits persist only in their original device word. Their
temporary register value and flags cannot affect an ordinary-memory store,
different device, branch or caller. With source low2 already zero, this
operation is `source & FFFC == source`; it learns no additional bit.

The supplied original reference C `sub_D977C`, lines236155–236177, corroborates
the same-word shift clear and preceding AM/VBI work. Matching-family
`l1audio/am.c:3040` clears `DP_AAC_CTRL_ASP | DP_PCM_R_DIS`; its
`l1audio_def.h:1490–1496` supplies the word mapping and low-bit constants1/2.
These are **STRONG INFERENCE** about software names, not reset or DSP data.
The exact target instructions and captured state remain authoritative.

The raw helper `080D9048` writes `45B78=1`; later `081844F4` writes
`45B77=1`. Neither writes the AM countdown, which stays0. The earlier
disproved countdown1 hypothesis remains rejected.

## Separate passive contract

`OpaqueSecondDSPAudioOffControl` is intrinsically disabled and delegates early
startup/first-shutdown accesses to their existing owners. Its one read requires
the exact external image, live callback/clobber code and copied native caller,
the captured second frame, complete AM4/4 packet history, both flag bytes,
completed first-clear proof and the actual second request/seven-event/839
history. The full predecessor digest remains fixed until the clobber gate.

Both Board validation and the global store observer must see the exact H16
same-word store. `KnownMCUSherif.record_second_audio_ctrl2_clear` appends one
new partial-output event and increments the existing partial-update count.
It leaves the original stored representative, mask, earlier owner and first
history intact; no word is promoted into the fully known map. A conditional
second-clear counter rejects replay even after bounded recent-history rollover.
Generic reads, generic same-site stores, a third clear and changed contexts
remain diagnostic. Disabling an in-progress owner does not release its
exclusive register/flag confinement.

## Validation and actual continuation

The configured new component/storage union passes186 checks with zero skips
in18.64 seconds, including58 new cases. The tests cover strict defaults,
early delegation, typed/caller/frame/code/queue/parent guards, both observer
orders, missing/duplicate stores and generic-read retirement. A native proof
executes all16384 possible upper14 representatives through the unchanged
instructions: only the same-word value persists, and every execution converges
to identical registers/flags at `080D978A` with ordinary RAM/SRAM unchanged.
That exhaustive fixture is explicitly constructed software context.

A separate native regression loads the actual `next-boundary.ppst` using the
regular coherent archive loader, then executes its exact captured instruction
tail in isolation. It confirms the same store/clobber sequence, unchanged
ordinary RAM/SRAM, unchanged first-clear and second-WT histories, unchanged
fully known SHERIF hash, and persistent generic-read rejection. It introduces
no future device event, firmware-state byte patch or diagnostic-state import.

**CONFIRMED full Machine continuation:**
`runs/second-audio-off-20261103-163926` completes the second clear and lets
the firmware's own end handler reach state2. Both seven-event histories remain
spent; no further external input is supplied. The next diagnostic boundary is
the later H16 analog-control read at `080D8EE8`, admission198633639/
device361549261. Its boundary diagnostic SHA256 is
`d13a8511b081e73ce71bf27f832767f8d5672699c692d5869e2354cc06e0609b`;
the next genuine archive SHA256 is
`1e00a9d15fac9563b56cc3c09e7d90bf38b9e79fd385e55146ec2040b25c8086`.
Physical analog behavior and the following key/UI transition are not established
by this clear.
