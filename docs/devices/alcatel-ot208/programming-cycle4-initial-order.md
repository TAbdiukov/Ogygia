# Fourth programming job in the initial cleanup order

The SIM-present first `1` press now reaches the original fourth audio
programming job after the third native playing-stop and analog cleanup.
This change confines CPU outputs. It supplies no DSP reply, audio sample,
interrupt, card response or additional key contact.

The exact unlocked image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The genuine source is
`native-sim-sos-third-low2-20261104-185000/before_fourth_fir.ppst`, SHA256
`841b123cf1ddd4290d5b2f5fed0b1a6d197c50fae315db490c1e0704d54b543d`.
It stops before `080D97C4` at CPU210799210/device388120052. The previous
three FIR, two MED, two operation and three notification receipts are retained.
Third-stop seven notifications/42 reads and native state2 are complete;
the existing serial3 shutdown ledger has known low5=`1C`, upper11 unknown.

## Native request and ownership

The registered player is127D8, the saved MED local parameter is12820 and the
ILM is28078. The real MED stack27F94 contains the parser at+14, player at+24,
request at+A4 and ILM at+AC. Its saved native returns and the ILM's actual
request pointer are checked. The complete36-byte packet is:

```text
01002400 00bd0000 ac292908 84000000 11000000
00000000 00000000 02ff0400 01042cff
```

This is identifier4. The earlier identifier3 receipt remains its own ancestry;
it is not reused as the new request. Native producer0810B7E0 and consumer
081B671C use the same declared byte/halfword/word fields documented in
[the packet ABI evidence](cold-first-tone-packet-padding.md). The27 meaningful
bytes are validated; all nine allocator-padding bytes are sealed unchanged.
The original producer and allocator evidence establishes widths, not a
claimed new observation of the producer in this later saved state.

`programming_cycle_request.py` prepares the detached descriptor at the actual
first FIR store, before accepting any output. It binds all36 bytes, bounded
aligned request/ILM pointers, the real frame, all16 entry registers, raw code
hashes, third-stop request, actual new-open byte0 and the complete predecessor
digest. Each FIR/MED access still checks its live owned packet. Later queued
operation and notification checks use the sealed descriptor, without reading
the freed MED packet or ILM again. Retained validation also uses the owned
receipt, rather than rehashing later appended analog history.

The conditional `initial_followup_request` is inside the existing captured
native request. Existing B receipts gain no key, field or altered digest.
The variant is limited to the original finite cycle4 owner with the retained
actual third-programming descriptor. Later reusable programming epochs and
the separate NoSIM tone-configuration path keep their existing logic.

### MED message ID width

The 2026-12-04 no-SIM Phonebook capture stopped at the first FIR store
(`080D97C4`). MED still owned the complete 36-byte packet at `127D8` and
the 16-byte ILM at `28078`. The ILM was
`00412425 0000157A 000127D8 00000000`. The older capture used `0001157A`
in the second word. The producer at `0810B726` writes a halfword at
ILM offset 4 and the dispatcher at `081B523A` reads that halfword.
Offsets 6 and 7 are alignment bytes. Cycle4 now checks message ID `157A`
using the shared MED ILM validator and seals all 16 actual bytes. Subsequent
FIR/MED accesses require the same sealed bytes for the live request.

A native no-SIM replay reached the same Phonebook selection, player and
packet. The replay checkpoint has SHA-256
`6c110c5b9c2616d11e5e62f8850c59162ee7de5581bab1539af3bbbbd13e3ff2`.
An isolated test copy substituted the two reported alignment bytes at
the first FIR store. The firmware completed the original programming,
released OK and rendered the empty Phonebook. The restored state retained
the complete request and native frame. Set
`OT208_PROGRAMMING4_PHONEBOOK_STATE` to the pre-FIR archive with its
same-name JSON profile for the firmware regression.

## Actual continuation

All paths below are external `runs` artifacts. Every run has a complete
source manifest and reports `source_changes=[]`, no guest patch, no new key
press, no policy selection and no request-history reconstruction.

| Run and archive | Boundary | CPU / device |
| --- | --- | --- |
| `native-sim-sos-programming4-20261104-190500/after_fir16.ppst` |16 native H16 stores complete; D8FDE |210799307 /388120149 |
| Same run, `after_med4.ppst` |900/100/100/900 accesses complete; D97D2 |210799318 /388120160 |
| Same run, `before_operation.ppst` |Actual AM enqueue7/dequeue7 complete;18459C |210801415 /388269220 |
| `native-sim-sos-programming4-op-20261104-191000/after_operation.ppst` |Original same-word OR1 and known-configuration clobber;184B36 |210801427 /388269232 |
| Same run, `before_notification.ppst` |Nine real prefix stores complete;184B86 |210801474 /388269279 |
| `native-sim-sos-programming4-vbi-20261104-191500/after_notification.ppst` |Native H16 `838` accepted;184B88 |210801475 /388269280 |
| Same run, `before_third_tone.ppst` |Fresh separate idle-input boundary;1880E6 |210803294 /388271099 |

Their SHA256 values, in the same order, are:

```text
f9a22ddae6243df8edd7a18041fc71f3c12ee1a7a4987543227da6c64620064f
b2b8337d32ab9f51feed9505f14875d15897e5e7a36d3eeda237d3adb8966beb
8978189adac1c26bb0793d8c62d49064e6628ca25254bd4c2d335bbbf9141105
3103d531f4606bf68379860606ac0afe4403b73df74173e8fccbdae0bf0f9428
3e8cc652364a55e02e999ec69fe13350e5a31d584a7915b86702972802d3adb1
7dea67566b3c1ccc2e1b9afd69b44bd06be93373c6f97a279937b7bd07ce08f1
26404db4671346ca3ed9467813d42de6e82914135310e0638376261667de3fa6
```

The original code and matching-family `l1audio/am.c` evidence for FIR16,
four configuration accesses, queue commit, operation echo and VBI output
remain documented in [the fourth-job evidence](fourth-audio-programming-evidence.md).
The A register queue is6/5 with FF/zero/FF/zero, while the old B queue is5/4.
Both use the real AM6→7 stores and consumption; a held counter cannot create
a queue token. The operation's upper15 lanes remain unknown through its echo.

All139 local TEST SIM commands/transfers remain retained. The keypad matrix
is released with eight edges; the first `1` has one DOWN and one actual UP.
The native ring remains5/6 and callback count4 at the new E6 boundary.
No second `1`, digit2 or Send has been pressed. No visible digit, outgoing
call, physical key input or acoustic result is claimed here.

## Checks

The focused tests use the actual pre-FIR, consumed-AM and pre-notification
archives with their captured diagnostic profiles. They check all27 meaningful
byte corruptions, all nine owned padding lanes, exact native FIR/MED/operation/
838 fragments, source/frame/queue/type changes, missing proof and retained
lifetime. Existing B tests remain configured against their original archives.

Two test-only mistakes are retained in external logs: a first negative treated
padding01 as meaningful, and a reused B queue negative wrote6, which is the
actual valid A producer. Both test inputs were corrected without changing
production behavior. The legacy pre-enqueue test also used current TOML rather
than its archived configuration; only that test's profile construction was
corrected from `boundary-diagnostic.json`. Its identity rejection remains
recorded as a failed setup, not an accepted execution.

The configured component group passed188 checks without skips in99.66s;
one additional later-subclass exclusion check passed separately. The seven
installed native/partial-state/malformed-history checks passed without skips
in224.61s. Four additional completed-838 checks passed without skips in107.98s:
the actual E6 archive restored the complete graph without CPU execution, and
FIR15, MED3 or an uncompleted operation could not retain the later output.
The installed tests use only the supplied pure retained-state wrapper and
its two validation calls over the frozen54 core; they do not import future
workspace Machine/state changes. No schema or persistent owner field is added.
