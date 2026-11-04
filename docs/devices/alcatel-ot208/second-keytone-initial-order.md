# Second Wood start after the original cleanup order

The SIM-present Clear route reaches the existing second Wood start after the
original FF/1C/zero/FF sequence and a second native low2 clear. This A order
differs from the retained B order, which used an early pending-FF restart. The
same finite policy supplies one labelled virtual idle0 and, only after its real
request and wait plus separately evidenced queued outputs, one start2. Neither
value establishes physical playback, DSP execution, samples or sound.

`virtual_second_keytone_start.py` now accepts the owned descriptor from the
[third programming request](third-tone-initial-request.md). Its current source
must agree across FIR16, MED4, the completed operation and the genuine838. The
actual player127D8, packet12820 and ILM28078 are joined through the retained MED
stack and original native caller. The packet's36 bytes belong to the earlier
FIR/MED lifetime: this later start uses the sealed descriptor and does not read
freed or reused packet memory. The original B context, public snapshots and
predecessor tuple order remain unchanged.

The A pending register queue is4/3 with FF,0,FF and one pending0. The native
dequeue produces4/4. No host dequeue or analog publication is performed by this
input provider. A later Sleep2 return/reply still requires separately captured
zero and FF outputs bound to this exact continuously observed request and wait.
The prior initial1, first-stop7/42, first-keytone2 and second-stop7/42 budgets
remain spent. No new persistent field, profile value or constructor API is added.

## Actual native prefix

The complete preE6 archive is
`native-sim-sos-third-vbi54-20261104-175500/pre_second_tone.ppst`, SHA256
`176a992067b379e9c1eed52eebd2bc29c0e9e4fe49f83c4740d3cf3088625dab`,
at CPU208249157/device347311099. A fresh immutable source copied the checked
CPU-only programming chain and overlaid only this start consumer and tests.
The native run's source-change list is empty.

`native-sim-sos-second-start54-20261104-180500/pre_queued_zero.ppst`, SHA256
`84bb63c389c30c978b34183897b553b8e8d4a913e9dd64ea8006756f1526469b`,
stops before the real H16 zero output at080D8EAA, CPU208250700/device347469068.
The interval executed the original firmware unchanged:

| Receipt | Actual value |
| --- | --- |
| Idle0 | device347311100, kernel1778, write baseline53058 |
| Fresh MCU1 | ordinal53059, device347311104 |
| Native pre/store/commit | 08188108 / accepted H16 / 0818810A |
| Authored1 poll | device347311109 |
| Native Sleep2 call | 08188136, device347311114, kernel1778 |
| Sleep return / start2 | unobserved / unused |

At this boundary the MED timer remains state2/active1/remaining2, entry2F5DC,
self280AC; the current other task is29798. The queue is exactly4/4
FF,0,FF,0 and AM5/5. The original analog authority is still1C with mask1F and
unknown upper11; no queued zero has yet been published. All139 native SIM
commands/DMA starts remain intact. The existing Clear key is released, edge6,
but its key ring remains3/4 and the editor buffer is still`*`. No digit112,
Send, additional contact, SOS call, visible cleared editor or physical key
acceptance is claimed by this prefix.

## Checks

The configured A/B component group passes138 cases with zero skips in28.29s.
It includes25 new A cases, original native pre/store/commit/poll/wait execution,
descriptor lifetime after packet reuse, old budget and queue/source/type
negatives, and refusal to bootstrap a retained MCU1 or issue an early reply.

Initial WIP results remain separate:134 passed, two new test assertions failed
and two historical wait tests skipped without their archive environment. After
fixing those assertions and configuring both archives,136 passed and two old
fixture loads failed because they used the newly active TOML. Only that one
historical fixture function now constructs its profile from each archive's
captured diagnostic settings; no runtime guard was relaxed. The138-pass result
uses all actual archives and has no skips.

The installed native-prefix/state suite additionally checks the complete
CPU/device/RAM/ownership graph roundtrip, rebuilt callbacks and refusal to omit
actual pre/store/wait stages. Its first harness attempt incorrectly assumed one
host run necessarily consumed a full quantum; all five setup errors are retained
as a nonpass. The corrected harness continues only ordinary budget boundaries
to the same observed queued-zero stop.

The corrected installed run passes four cases; its fifth case already passed
the full graph comparison but then referenced the wrong callback attribute in
the test (`_second` instead of `_fir`). That assertion was corrected and the
case passes separately with zero skips in66.26s. Thus all five installed checks
are configured and green, with no production changes between their results.
