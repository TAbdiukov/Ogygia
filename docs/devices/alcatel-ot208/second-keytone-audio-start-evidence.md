# Second audio setup belongs to the native keypad tone

**CONFIRMED runtime and raw, 2026-11-03:** after native commanded stop reaches
state2, MED begins the selected key-down sound request. The second FIR copy
does not identify a retry of the startup payload: the native sound records,
pending request and asset bytes identify a different keypad-tone SMF.
This establishes software request identity, not acoustic output, DSP execution
or a host-key/UI-transition milestone.

## Complete captured boundary

The external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/analog-low2-clear-to-second-fir-copy-checkpoint`,
diagnostic SHA-256
`179ede66968610e5f6b14b9fc7fccf3709a64a8c378993e9d99f250796a6b8af`.
It stops at CPU195378041/device222040055, first H16 store to `681073B4`
at `080D97C4`. The current native TCB is MED at `280AC`; SP is `27F94`.
Arguments at the coefficient-copy caller remain raw `(2,0040)`.
Those setup arguments alone do not identify a sound or establish volume units.

Native object `12748`, previously state2/stop0, has been reused and is now
state3/stop0. The existing first-copy owner still records its original16 stores;
it has not been reset or relabelled as acceptance of this second invocation.
The second copy and following controls are separate runtime boundaries.

## Exact keypad-tone resource and media request

Raw getter `08024F5C` reads H16 at `95FF0+0E`. The captured value is `1001`.
The native supported-tone range at `95F0C/95F0E` is first ID`1000`, count2.
The selected ROM record at `082943C0` contains:

| Field | Value |
| --- | --- |
| Asset pointer | `082929AC` |
| Asset size | `84` hex,132 bytes |
| Media format | `11` hex,17 |
| Native identifier | `Wood_mid` |

The asset begins with a valid `MThd` header, SMF format1, three tracks.
The supplied family `med_main.h` and `aud_defs.h` identify format17 as SMF.
The first startup-copy capture instead retains asset `0828AFE4`, a different
SMF format1 file with seven tracks. No physical playback is inferred from
either asset header.

The current native MED request at `127D8` contains this same asset pointer,
size and format at offsets8/C/10. The suspended MMI request stack retains
the same values at `29344/29348/29368`. Its original key-down preprocessing
returns are still:

`080050FB → 0800490D → 0800498B → 08030BEF → 08039369 → 08030E65`.

Raw `08004868` calls `080050A0` for an admitted down event, passing the selected
sound ID and raw mode2. That function resolves the56-byte native sound record
and calls the synchronous media service `081ECCF0`. Original reference C
`sub_4868:28780–28814` and `sub_50A0:29402–29424` corroborate this path.
The C is supporting evidence and is not compiled into the emulator.

These matching native records establish that the already-pending key-down
sound request is proceeding after the prior stop. They do not establish that
the MMI request returned, that a new host input was delivered or that the UI
callback has run. The captured UI key count remains0; contact7 has been
released through the internal headless contact API, not desktop input.

## Following control boundaries are unvisited here

**CONFIRMED raw, predicted continuation:** after the16 coefficient outputs,
`080D97CE` calls `080D8FDC`. The first following H16 device read is
`80400024` at `080D8FDE`. The unchanged routine clears control bits `0C00`
and reasserts `0800`, so the retained configuration900 would be authored as
`900 → 100 → 900` through stores `080D8FE6/080D8FF0`.
The existing pending-start owner intentionally retires later configuration
reads; this repeat is not yet accepted by the capture.

Only after that setup does `080D97D8` enqueue another native AM callback, and
`080D97E2` enter its ordinary queue wait. The AM queue is currently2/2 with
state0. A second start request must preserve the first AFE start's pending
operation1, not assume a completed engine or silently supply another reply2.
The earlier initial playback reply and seven stop inputs are already spent.

The analog register queue is separately producer2/consumer1, with the second
record `(80500208,0)` pending. It has not been dequeued. Its existing partial
control backing is representative`001C`, known mask`001F`, unknown mask`FFE0`.
Native AM callbacks and the register-queue consumer have different scheduling
paths; this record does not assume that queued power-down runs before the
new audio setup. A later zero equality or AFE20 operation remains its own
essential boundary until supported by actual evidence.

This investigation is a read-only comparison of the complete capture, first
startup-copy capture, raw instructions, ROM resource records, reference C and
matching family enum definitions. No firmware, guest state, device input or
source behavior was changed. All work remains headless and uncommitted.

## Subsequent actual arrival at the idle precondition

The earlier predicted setup boundaries above have since executed through
separate evidence-backed owners: [second FIR copy](second-upsampling-fir-copy-evidence.md),
[MED configuration cycle](second-med-afe-configuration-evidence.md),
[unknown-preserving operation echo](opaque-afe-audio-operation-reassert-evidence.md)
and [second MCU838 output](second-vbi-audio-notification-evidence.md).
Original pending histories and all spent virtual inputs remain recorded.

**CONFIRMED runtime:** the complete external
`second-vbi-output-to-keytone-precondition-checkpoint` stops at CPU195382129,
H16 read5800041C/081880E6, MED frame27FA4, kernel996. Diagnostic SHA256 is
`e55eab7eead7418a276c82377aadd994633bdfe7fa1630496a4b110caae86fff2`.
The passive pre-read hook was attached before any new start input. The AM
queue is now10/0/3/3, while the analog queue remains2/1: this actual ordering
disproves a requirement to drain the analog-zero record first.

Raw081880E6 compares the control to0 and calls its assertion on nonzero.
Only then does08188108 author1;08188112 waits for2 with native sleep2 and
its original bounded assertion. Supporting C420301-420310 corroborates this
sequence, despite differing offsets. The current authoritative MCU word is3,
which is neither a DSP idle response nor authority to supply0. The old
single initial2 and seven stop inputs are spent. Physical idle/start status
remains **UNKNOWN**.

A separate two-input keytone-start candidate is being prepared disabled.
It requires explicit selection, the actual new MCU1 and genuine first-wait
progress; earlier approvals authorize neither additional value. Active and
intrinsic keytone policy remain strict. Native UI callback count0, frame14,
screen36E5 and physical host-key/UI-transition acceptance remain unchanged.
