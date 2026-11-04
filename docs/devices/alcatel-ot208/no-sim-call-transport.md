# NoSIM call setup: observed native transport

Read-only observers replay the genuine pending Yes-release archive
`native-nosim-sos-native13-wait-20261104-164400/native-yes-up.ppst`, SHA256
`d08e5f67183ce6452c9f7152843125d3738bd24297c688eef667b94547382973`.
They capture actual ILM headers and live local-parameter bytes at copied
Nucleus send40003E30, then match its real return40003F92 by native task,
saved stack and return address. They do not supply messages or return values.

The run is `native-nosim-call-transport-20261104-171000`. It adds no contacts
or peer, records no source changes, and reproduces the actual outgoing frame59
at CPU208390114/device472524660. Its complete archive restores21564 nodes
exactly. All four observed sends return status0 through native code:

| Direction | Message | Local-parameter size | Observed contents |
| --- | --- | --- | --- |
| MMI37 to L4:10 | 093B | 214 | ASCII112, DCS0F, length3 |
| L4:10 to MMI37 | 090D | 4 | Local-parameter header only |
| L4:10 to MMI37 | 093C | 56 | Result/info bytes retained without reinterpretation |
| L4:10 to MMI37 | 0A0E | 20 | Status byte3 and PLMN bytes000000, among other fields |

Status0 establishes successful native queue submission, not connection to a
network. These are observations at the listed queue boundaries, not a claim
that every possible call-control transport has been observed. Raw headers,
all live payload bytes, task identities and return chronology remain external
in `proof.json`.

## Request classification

**STRONG INFERENCE from matched raw and family C:** 093B is the string-parsing
request shape, rather than the family's direct CC dial structure. Actual
producer08032AE0 allocatesD6 bytes; its code clears183 input bytes at+4, copies
the dial string, writes DCS at+BB and length at+BC, then copies21 bytes at+BD.
This matches `mmi_ss_parsing_string_req_struct` in family
`ps/l4/include/mmi_msg_struct.h:1031–1042`, including its trailing source,
call-type and SIM-operation fields. Every actual byte, including unused lanes,
is retained; no padding is normalized. The family direct CC dial structure at
lines596–604 is different.

The093C layout matches the corresponding parsing response; its result bytes
alone do not establish an active call. The0A0E layout is compatible with the
family network-attach indication, but neither its numeric status nor PLMN
bytes are promoted to physical network evidence. Conditional family enums
must not be copied as this image's unverified numeric message IDs.

## Cancellation and connected-state lookahead

The actual outgoing RSK target is0800E318. Raw code calls27FC0, which passes
event29 to35DE8; the exact jump-table entry selects39038. Depending on native
CM state, that code reaches326AC or3289C. The former builds message08E7 with
a6-byte local parameter; the latter builds08E3 with an8-byte parameter whose
bytes4/5/6 are2, the actual call ID, and0. Both use the ordinary35C3C sender.
The original branch comparison was static lookahead. The separate native
Cancel capture below now establishes the observed08E7 branch; no cancellation
packet is synthesized.

## Actual Cancel transport

**CONFIRMED:** read-only replay from the actual Cancel handler boundary
`766c7792b70e0491a05136e8d990f2e95c4aea96cbd9052cb713aefdb9c73638`
records two MMI37→L4:10 messages08E7, each with the exact six local-parameter
bytes`010006000100`. Each receives native08E8 with`01000400` while its send
is suspended, and the original send later returns0. The same native run sends
0991/0992,0A70 and0BFB; their complete payloads remain uninterpreted where
their semantics have not been established. All eight sends return0.

The external run is`native-nosim-cancel-transport-20261104-211500`. It adds
no contact, peer, reply or guest patch and preserves all26 native callbacks
and the released matrix. Frame68 visibly remains “Oproep geannuleerd” at
CPU213804793/device543553790. Its complete archive has SHA256
`398c958ddb8c2ee6b7654d7392c749d488a719a38bb5c28d8cd9cc3c64e01bd6`;
all23219 model nodes restore exactly with unchanged source hashes. This
establishes native cancellation transport/UI, with cleanup and return Home
tracked separately. It supplies no connected-call or speech evidence.

A local connected-call milestone would need the actual build's native
connect-indication handler, call-list/CM state transition and corresponding
timer/speech behavior. The family names a distinct `MMI_CC_CALL_CONNECT_IND`
structure; its numeric ID remains unverified here. A matched speaker-function
branch compares the active-call screen against2507, whereas the observed
outgoing screen is2722. An outgoing animation, string-parser response or
kernel queue return must not stand in for that later transition. No offline
call peer, RF result, network connection or speech result is implemented by
this evidence capture.
