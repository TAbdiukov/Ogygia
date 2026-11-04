# Owned request for the fifth native programming job

The released second-`1` route reached a new Wood request after its real fourth
stop and analog cleanup. The complete pre-FIR state is
`runs/native-sim-second-one-analog4-20261104-202000/before-fifth-fir.ppst`, SHA256
`9c7dedbf619f9d32b1d9676d528ab7d81bd148d7afdf75a5984865cc5d219c23`,
at CPU212039058/device393240052 before `080D97C4`.

The native MED frame is SP`27F94`; its saved player is `127D8`, local parameter
`12820` and ILM `28078`. The36-byte request retains identifier5 and its actual
padding. The old generic guard still expected player`12748` and a packet at
`127D8`. A normal one-store clone rejected that mismatch before accepting a
request. The pre-FIR state was retained unchanged; no header or native history
was reconstructed from the failure.

`programming_epoch_request.py` binds this fifth job to the actual stop4 request
and its completed programming4 source. The normalized previous-program digest
`7bde9c07d2c709f971e3135183eee73ec260d2bb7a6cf7afa8ff76e10a5709b5`
matches the digest already captured in stop4's parents. Only its live observer
cursor is omitted and its derived shared MED word is projected to the actual
historical900 for that comparison. No source, real cursor or guest backing is
changed. The new actual native first FIR store seals all36 bytes, saved frame,
ILM, register entry, native open store, code and predecessor identities in a
conditional field of the existing request. There are no new actor fields,
callbacks, state-policy identities or virtual inputs.

The27 declared bytes retain their ABI interpretation; all nine padding bytes
remain owned after capture. Live FIR/MED consumers compare the entire36-byte
allocation. Later OP/VBI and archive validation use the sealed descriptor and
actual active-player/request identity, without reacquiring freed MED memory.
The old B and NoSIM pending-tone branches keep their old shapes and labels.

## Identifier dataflow

The identifier is ordinary native request data, not a DSP operation selector.
The exact unlocked producer executes `LDRH R2,[R4,#10]` at `0810B814` and
`STRH R2,[new_local_para,#1E]` at `0810B816`. Consumer `081B6768` loads that
halfword and `081B676A` stores it at `aud_context+18`. The call at `081B67B6`
passes only melody, style, length and format to `081B6280`; it does not pass
the identifier. The family `aud_ilm.c` line1335 copies the caller's identifier,
and `aud_audio.c` line2968 retains it in the audio context before that call.
The earlier [packet ABI proof](cold-first-tone-packet-padding.md) establishes
the allocator and exact field widths; no new dynamic setter observation is
claimed here.

At live capture the decoder derives the context pointer from the actual image
literal at `081B6814`, validates its bounded ordinary-RAM allocation, and
compares the packet's full U16 identifier with the current native context's
U16 value. Format/style/source context must also agree. In this capture
`[8330]=62374` and `[6238C]H16=5`, equal to packet`[1283E]H16`. The packet owns
that identifier thereafter. There is no magic identifier allowlist, byte
truncation or later read of an expired identifier source. A constructed matching
U16 decoder fixture is labelled as data validation, not a future native job or
an additional reply. The producer and consumer code/literal remain guarded.

The earlier identifier5 first-store archive and the refined decoder's actual
first-store state compare equal across the complete CPU/graph/blobs. Their
owned descriptors are exactly equal; the existing identifier5 record was not
rewritten to introduce the decoder.

## Actual native continuation

`runs/native-sim-second-one-program5-20261104-203000` reports no source changes,
new contacts, guest patches or fourth-tone inputs. Its complete checkpoints are:

| Boundary | CPU / device | Archive SHA256 |
| --- | --- | --- |
| FIR16, `080D8FDE` | 212039155 /393240149 | `9f56814723873895f83e7f2e7615482b37b88a3555726465675ea91066cfec6c` |
| MED4, `080D97D2` | 212039166 /393240160 | `9028904dc00f49dafe6b586d6661b18d79c9194df6258056bee9962bf34fe32a` |
| Before OP, `0818459C` | 212041263 /393389220 | `12fb90eb1468af3f8d8cdd9de83a9eb1b386b88de2a33c3c2def609097194bcd` |
| OP clobber, `08184B36` | 212041275 /393389232 | `8e7401c5c14a76be9c8f1228a4a83114858983899775e282c36bb66dd9a6a264` |
| Before838, `08184B86` | 212041322 /393389279 | `5a7e04db7148fd06af7c7ebc9d7dc260c162a09412bace8b5a21fbbb9e226f21` |
| Before fourth-tone idle, `081880E6` | 212043142 /393391099 | `99c032d5ff16704914fed36f9da8ad9a931fa270b654051b5019602fe1c317cf` |

The firmware performed sixteen H16 coefficient stores,900/100/100/900 MED
configuration, actual wrapped AM8→9 enqueue/dequeue, the original opaque OP
clobber, nine parameter stores and native838. These are CPU outputs and pending
requests; they do not establish DSP execution, completion, sound or a new reply.
All139 local TEST SIM transfers and earlier budgets remain recorded. The
matrix is released, edge10, while ring7/8 still holds the real UP. The buffer
contains one `1`; visible `11`, digit2 and Send remain future milestones.

Validation passed50 configured component cases, zero skipped, in23.44s,
including both original B first-store and native16/MED4 cases. A separate
intrinsic/constructor subset passed19 cases in2.25s;29 other cases in that
legacy module were deliberately deselected, not reported as passes. Five
installed native/full-state cases passed with zero skips in153.59s. They
preserve RAM and prior records, round-trip complete graphs and reject missing
ownership, lost queue baseline and altered identifier causality. Logs are in
`research/checked-programming-epoch-identifier-final-20261104` and
`research/checked-programming-epoch-initial-machine-20261104`.
