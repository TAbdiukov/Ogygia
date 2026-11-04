# Third-tone initial-order FF and first start reply

The [captured native zero](keytone-cycle3-initial-zero.md) now joins its actual
following H16 FF store, original Sleep2 return and one already selected
virtual start2. No new input value, input budget, model field, callback,
schema or public proof key is added. Physical DSP execution, analog results,
sound, modem service and network connection remain unproved.

The exact unlocked image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The genuine pre-FF source is
`native-sim-sos-keytone3-zero-20261104-194000/before_queued_ff.ppst`, SHA256
`d3cb045d1435eaf85b536f041f56199a4c4b75c2f0c4883e7ee7bc5870d7e5d9`.
Its request58763, first call kernel2034 and captured zero remain unchanged.

## Actual output and wait proof

The original queued writer080D8EAA still performs an H16 store to80500208
with SP40005C14. Actual AM7/7, register queue7/7, cleared flags, native caller/
code, known MCU-authored gain44 and same request/pre/store/commit/poll/first
Sleep2 are required. The FF proof binds the exact earlier zero, its original
source snapshots and current append-only authority. The recorded zero cursor
58763 and actual current cursor58790 are compared through detached historical
hash views. Neither live cursor, request age nor timestamp is replaced.

The MED embedded node28124 still has delta0, owner280AC and two native links.
Its global predecessor2F548 retains stored delta2 with the correct backlink;
successor2F8A4 points back to MED. At FF the kernel is2035, one after the actual
first call. The stored head delta is not used as a countdown or expiry result.
This validates the still-pending native structure without substituting B's
different layout or reading any freed MED packet.

The authority's closed serial3 A alternative now permits this exact subsequent
FF only after its published zero, same request/wait hashes and source-analog
digest. Both outputs retain mask1F/unknownFFE0. B rows and formats are unchanged.
The `VirtualKeytoneCycle` consumer admits the later A return/reply phase only
with both exact output proofs, queue7/7 and cleared flags. The original first
return must still be recorded by the CPU at0818813A with MED runnable and at
least two native kernel ticks elapsed. Only the subsequent original poll can
receive the single selected2; it does not overwrite the authored MCU word1.

## Genuine checkpoints

Run `native-sim-sos-keytone3-ff-20261104-194500` reports errorNone and
`source_changes=[]`. It adds no contact, profile selection, IRQ, memory patch
or missing-history reconstruction.

| Archive | Actual boundary | CPU / device |
| --- | --- | --- |
| `after_queued_ff.ppst` |Original FF complete; D8EAC |210809086 /388589062 |
| `native_sleep_return.ppst` |Native first return observed;18813A |210811256 /388591232 |
| `before_start_reply.ppst` |Before first reply read;188112 |210811262 /388591238 |
| `after_start_reply.ppst` |One virtual2 consumed;188114 |210811263 /388591239 |

Their SHA256 values, in order:

```text
303df5412c25b38479d6643d573ad6aaabe29d433f95703d8e21dab7707089a0
130e3be49866f2952d306299486f7e9b12633b3d5f2265ee51518df91775e366
54e2658063d977d7ce728932d183e9089de10e01091a02386279f470127b3f38
24c9f8502b0741ab271cc0977efd4a26484e352b4f519409d34a237961aa6d29
```

The actual return kernel is2036; the original request and first-call records
retain kernel2034. At the pre-reply checkpoint the reply remains unissued.
The next read spends it once, leaving the real authored control word1 intact.
Old budgets remain1/7/2/7/2/7; cycle3 is now exactly2 inputs spent.

All139 TEST SIM commands/transfers and eight released matrix edges remain
retained. The native ring is still5/6 and native callback count4. The first
`1` has not yet reached its UI callback in these captures. No visible digit,
second `1`, digit2, Send, outgoing-call screen or physical-key result is claimed.

## Checks

The configured267-case group passed without skips in205.93s:44 new FF cases,
35 initial-zero cases,22 initial-start cases,111 old output cases and55 old
finite-start cases. It covers native one-instruction stores, source/zero/wait/
gain/clock/frame/type mutations, native timer links and old B compatibility.
An initial test-only missing digest import failed after the candidate FF was
accepted in its isolated fixture; the corrected full group was rerun. No
production guard changed for that test failure.

Five installed checks passed without skips in191.69s. They execute the real
FF, original return, pre-reply boundary and one reply, preserve request age,
all prior budgets and the complete state graph, and reject missing/reassigned
output history at normal archive creation or load. These leaf/native checks
use the frozen54 integration plus the checked overlays. Integration against
the current58 core is a separate validation step, not implied by these results.
