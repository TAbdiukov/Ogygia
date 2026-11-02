# Direct BSI D0 output after timed programming

**CONFIRMED runtime:** after the approved deferred result548, firmware writes
BSI CON`1A7` at`080E5834`, then stops on H16 D0 control`177F` at`080E5838`.
This is the existing native immediate-send helper, reached after passive timed
configuration for the first time. Controlled CPU count is115,875,411, native
flash programs137,214, and all548 DSP requests remain pending. The original
guard rejected staging because automatic active-bank validation was unmodeled.

The external checkpoint is
`cold-unlocked-runtime-debug-20261103/empty-credit-to-bsi-immediate-checkpoint`.
Diagnostic SHA256 is
`4f7ad8eaea7a2f9f1602491237acaab83f5c92c82861ade1110a0a08927597dc`.
Its exact historical BSI-owner export`bsi-host-state.json` has SHA256
`fddf1f4721cff899a123a8a9eb779cabda4e145e9d26238fb31c78d61215095b8`.
This includes20 prior transmissions and2740 timed-control/2466 extended-data
writes; none of that history is reset or synthesized by the new behavior.

## Binary, C and primary evidence

Unchanged helper`080E582C` executes this sequence:

| PC | Exact MCU write/action |
| --- | --- |
| `080E5834` | H16 CON`1A7` |
| `080E5838` | H16 D0 control`177F` |
| `080E583C` | W32 D0 data, actual caller word`4` |
| `080E5840` | H16 CON`AF` |
| `080E5844` | Call native delay with argument16 |

Caller`080EC448` supplies this control/data and then calls the existing
event-enable helper. There is no status read, ready poll, acknowledgement or RF
input in the immediate-send helper. Original C`sub_192A5C`, lines431603–431610,
corroborates the last three stores; it omits the initial`1A7`. Runtime/raw
instructions establish that write and the exact mixed widths. The C is not
compiled into the emulator.

The supplied manufacturer manual, MT6223 Rev2.10 section4.1, Figures43/44 and
register descriptions on PDF pages200–203, establishes three separate actions:
SETENV1 writes the active buffer directly; EVTVAL can copy write buffers into
active buffers; IMOD triggers only slots whose event ID is1F. The
[existing BSI evidence](bsi-evidence.md#native-d0-immediate-transmission)
records the exact`177F` encoding and its native/manual reserved-bit discrepancy.
No new event127 interpretation or arbitrary reserved-bit format is admitted.

**DISPROVED:** disabled TDMA BSI event banks prove that no validation copy occurs.
Validation and event transmission gates are separate. It is therefore unsafe to
claim that all exact active peer controls remain their initial20 after timed
programming.

**CONFIRMED supported invariant:** every admitted non-D0 peer history is initial
inactive20 or its exact bounded timed format with event ID0..11. None has event
ID1F. An automatic copy may change the exact active word but preserves this
non-immediate property. A fresh direct D0 control and data can establish the
sole immediate participant, provided no validation copy intervenes before IMOD.
This invariant does not recover an unknown active bank or RF response.

The actual request is at counter3439, validation epoch814, well before its
validation-copy position. The implementation nevertheless checks the actual
owner's epoch throughout; it does not hardcode this elapsed window or assume
that SETENV suppresses validation.

## Narrow component behavior

`BSIRegisters` accepts optional`tdma_timing_snapshot`, defaultNone, in addition
to its existing disabled-bank owner. A held object can attach it through
`initialize_post_timed_immediate(tdma_timing_snapshot=...)`. Initialization
does not call either owner, copy buffers, replay transfers or clear counters,
banks, words or diagnostic history. Missing timing ownership remains strict
after timed programming.

Post-timed D0 staging requires exact`1A7`, fresh`177F`, PAIR_NUM44, complete
active/write control histories, the supported peer-event possibilities and
actual integer zeros in both TDMA BSI enable banks. The timing callback is the
real TDMA clock snapshot. It must expose a complete consistent counter, clock
configuration and validation count. The callback binding and validation epoch
are captured before the fresh D0 control store. Both the W32 data store and AF
trigger recheck the peer/enable proof, the identical owner/configuration/epoch,
and monotonic instruction/qbit counters. A crossing or changed owner stops
before mutation or digital transmission.

AF consumes this fresh prepared request once and appends the existing labelled
digital-output record. The authoritative32-bit MCU word and its previously
documented24-bit stream projection remain distinct. Diagnostics add the stable
validation provenance and post-timed counters; observer/snapshot copies cannot
modify retained history. Write-bank controls/data and timed counters remain
unchanged. Other formats, stale/repeated triggers, additional immediate peers,
unknown peers, timing/enable failures and exact active timed readback remain
diagnostic.

**EMULATOR POLICY:** output is captured atomically as an authored digital stream.
This supplies no physical serial timing, transceiver interpretation, validation
copy, timed transfer, status, readiness, IRQ, RF input or successful radio result.
It is ordinary MCU output, rather than a new virtual DSP/RF input policy.

## Validation

305 BSI checks pass with0 skips: the original BSI/passive-timed coverage and32
new post-timed component/native cases. The new cases cover complete peer
history, validation/clock/configuration/owner changes at data and trigger,
disabled TDMA gates at every phase, strict missing metadata, held initialization,
replay and defensive observer/snapshot copies.

The native regression loads the exact frozen firmware/RAM/registers and exported
historical BSI state. It executes the three remaining native stores unchanged
and stops at the delay entry with argument16. Transmission count advances20→21,
the captured raw word is4, validation epoch remains814, and the2740/2466 timed
histories remain intact. ROM stays unchanged. No callee is stubbed and no status
input is supplied. External inputs are`OT208_UNLOCKED_FIRMWARE` and
`OT208_BSI_POST_TIMED_CHECKPOINT`; missing inputs skip, rather than pass.
Firmware, C, host exports and captures remain external. Continuing boot, Home
and the physical-key transition require their own runtime evidence.

The focused union passes308 cases with0 skips in4.71 seconds. Its three
Machine integration cases bind the real timing/configuration owners, keep
strict/non-startup profiles diagnostic and execute the actual helper through
Board routing and the unmodified native delay to return`080EC458`. Only the
already-supported TDMA counter is read. Prior20 output records, timed banks,
event counts, low RAM and ROM remain unchanged; unsupported RF reads still trap.
Compilation and explicit whitespace checks pass.
