# Third WT stop after released End from `*1`

## Status and classifications

**CONFIRMED runtime:** a short internal End contact reaches another native
playing-stop request from the [native `*1` editor](native-star-one-transition.md).
The strict continuation reaches the firmware's own bounded wait assertion.
It does not return to Home or deliver a new MMI key callback.

**EMULATOR POLICY:** `VirtualThirdWTStopService` is a separate, intrinsically
disabled owner for this one request. The active unlocked profile selects
`third_wt_stop_policy='virtual-third-stop'`; the intrinsic profile default is
`strict`. Preparation follows the user's delegated Recommended choice for
concrete, tested, narrowly guarded compatibility policies. This supplies at
most seven deliberately virtual source31 notifications and42 ordered H16 test
reads. It preserves earlier budgets **1/7/2/7/2**: initial playback, first WT
stop, first keytone, second WT stop and second keytone.

**CONFIRMED isolated execution:** the unchanged IRQ/HISR/task/producer code
consumes those finite test inputs, drains four native slots, authors control3
and queues the sixth AM callback. These tests choose IRQ-bank and scheduling
conventions explicitly; they are not a complete live architectural replay.

**CONFIRMED integrated execution:** the selected policy supplies7/42, the
native CPU authors control3, consumes the sixth AM callback and authors839.
The first run stops before the next unknown-preserving `5800037E` read. A
subsequent CPU-only confined clear completes and the firmware reaches its own
third state2; later analog/programming work remains diagnostic. The exact839 and
state2 guards have positive and negative component tests, including execution
of the original end-handler STRB in a labelled future-context fixture. Those
fixtures do not establish that the integrated firmware reached cleanup.

**UNKNOWN:** physical DSP execution, sound, sample generation, physical
interrupt/mailbox timing, later playback replies and End-to-Home acceptance.
No desktop, cursor, focus or OS-key automation is used.

## Genuine pre-store state and strict failure

The controlling image is the external ALNL1 unlocked package, composed SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The external run is
`%LOCALAPPDATA%\w5200emu\ot208\runs\end-from-star-one-20261103-182931`.
It resumes `native-star-one-20261103-181521/star-one.ppst`, SHA-256
`18191168fe1d1dea7aa37c24ed89ae6d1b2229c51bf0bd7d7f1d6777f9003973`,
and introduces one short **internal** End contact6 down/up. The release is
recorded at CPU199022062/device365612198. All contacts are released; the
matrix banks are `FFFF`, status is0 and the edge history has eight records.
This is not physical host-key acceptance.

The genuine `next-boundary.ppst` is6,720,646 bytes, SHA-256
`085f377232f04a232c1d015bbf17a03ce74da7c5452cd62f0fe36bd63b3344b2`.
The normal archive loader restores it at CPU**199031752**, device**365621888**,
PC`080E90CE`, before the original stop-byte STRB. Ordinary object `12748`
contains **`03 00`**, playing state3/stop0. The exact pre-store operands include:

| Field | Actual value |
| --- | --- |
| R0/R1/R2/R3 | `1/1/0/6` |
| R4/R5/R6/R7 | `12748/1C54C/0/082482D8` |
| R10/R11/SP/LR | `274B0/280A4/27FE4/081B5EA9` |
| Current native TCB | MED `280AC` |
| Synth ring head/tail | `6B63C/6B63D = 0/0` |
| Synth state/ending/audio-id/end-command | `1/0/6/0` |
| Current AM state/producer/consumer | `10/5/5` |
| Analog register queue | `4/4`, retained `FF,FF,0,FF` |
| MCU playback control | Fully authored1, retained after the spent start2 |
| Native text at `735C` | UTF-16 `*1` followed by NUL |
| Native key ring read/write | `42E38/42E39 = 5/6`; End-up remains queued |

The native Wood_mid parameters remain address`082929AC`, length`84`, format`11`;
the64 bytes containing the native channel-pointer array at `1C780` are zero.
The registered source31 ISR, WT19 HISR and task handler remain
`080E9BAD`, `080DCBB1` and `080DCD15`. The normal MMI getter at `46510` is
`080E9195`; the saved down/preprocessing chain retains `08030E65`,
`08039369`, `08030BEF`, `0800498B`, `0800490D` and `080050FB`.

The final strict run reaches assertion entry `081D3EAC` at
CPU**200152804**/device**429550834**, LR`0821AE77`. The line argument is2019;
the wait helper's counter and limit are both200. The unchanged stop caller
stores stop1 at `080E90CE`, loads limit`C8` at `080E90D0` and calls
`0821AE48`. That helper polls for state2 and executes native Sleep2 between
attempts. It never authors state2 itself.

**Capture distinction:** the final `diagnostic.json` and `low-ram.bin` are
after this failed continuation and contain state3/stop1. They must not replace
the genuine archive's original pre-store bytes. The boundary diagnostic's
SHA-256 is `5712f132561ac3378f23a4c0c9feea91b92710d43dcf287168b35f67b2d67225`;
the final diagnostic's is
`bdd2ef6c037bd5c81743898739d8d03a9bf8ab3836675481c41b161c565a1982`.
The run records no guest patch, missing-history reconstruction, source change
or additional DSP reply. Its MMI callback count remains4, from the preceding
Star/digit work; the visible frame still contains `*1`.

## Selected-policy runtime boundary

The prospective selection resumes the genuine pre-store archive without new
contacts, guest patches or request-history reconstruction. External run
`third-wt-stop-20261103-185556` records the actual third store at
device365621888 and commit365621889. Its seven notification ticks are
`365621890, 365623743, 365624488, 365625233, 365625978, 365626723, 365627456`.
All42 ordered H16 reads are spent; all seven native tick events are complete.
The actual producer clears the stop flag at `0813D390`, authors control3 at
`080DCCA8`, then the real sixth queue consumer authors839 at `080D9844`.
The native queue is6/6 with function`45BE4=080D97F5` and argument0.

The new genuine `next-boundary.ppst` is6,722,027 bytes, SHA-256
`c163c7d37f31cbf5c901b9876f05cac9fe8f32506ade5283d7d319e0bc1b2aa9`.
Its boundary is CPU**199041027**/device**365709179**, before H16 read
`5800037E` at `080D9856`. The attempted read's later diagnostic admission is
199041028. This control word still has only low2 bits known, mask`0003`,
unknown upper14 mask`FFFC`; ordinary full-word SHERIF readback correctly
rejects it. Both earlier opaque audio-off clear records remain complete.
The third stop's `native_state2_observed` is false. Frame30 still shows
`*1`, the MMI callback count remains4 and all contacts remain released.
The boundary diagnostic's SHA-256 is
`ea02075899d573296474211f32196d2d0589e5a8872be12a39402ef4d7bd1ef6`.

The next prepared support is **CPU output confinement**, separate from the
seven virtual notifications. Raw `080D9858/080D985A/080D985C` performs
LSR2/LSL2/STRH on the same control word. It clears low2 while preserving
upper14; the original caller then overwrites the temporary register and flags
before their next meaningful use. `OpaqueThirdDSPAudioOffControl` admits only
this path, exact frame`40005C34`, AM6/6, consumed callback`45BE4`, flags
`45B77=45B78=1`, object state5/stop0, ending-state1 and ring4/4. It requires
both earlier opaque clear records, the completed third stop/839 request and
the current partial word mask3. Its separate authoritative counter appends
one third clear without changing the two earlier records or learning a bit.
This is neither a full-word hardware read nor a DSP completion reply.

`tests/test_ot208_third_audio_off_control.py`: **66 passed, 0 skipped** with
the genuine integrated boundary archive. The actual native shifts, same-word
H16 store and all nine register/flag-clobber observations execute unchanged
in isolation, leaving ordinary RAM/SRAM untouched. All16,384 upper14
representatives preserve their same-word output and converge to identical
registers/flags before the caller's branch. Entry/history/code/mask changes,
duplicate publication and missing Board/global store observations reject.
The isolated tail alone does not establish a later integrated state2 or Home.

**CONFIRMED subsequent runtime:** `third-audio-off-20261103-191054` executes
the confined third clear without another virtual notification or contact.
Its source manifest records `source_changes=[]`, no guest patch and no
reconstructed history. The authoritative SHERIF owner appends
`third_audio_ctrl2_clears=1`, preserving mask3/unknown`FFFC` and the earlier
two clear records. The native task returns from its real queued shutdown wait
and executes its original state5→2 store; the third WT owner's
`native_state2_observed` becomes true with all7/42 inputs still spent.

Its genuine `next-boundary.ppst` is6,722,195 bytes, SHA-256
`f99b88134fedfcf1c84c9b2f0f922bf6ef6c746bdc3b44b196d8cbbec1b7a8fc`.
At CPU**199045609**/device**365869261**, PC`080D8EE8`, the next native operation
is the analog control read. This archive's boundary diagnostic SHA-256 is
`e92cb144743385f9c9262d56e89da3cf55c4368f1876486f920b8eca1cb36a6b`.
Frame30 and callback count4 remain unchanged. This is native software cleanup,
not physical DSP execution, analog power completion or End-to-Home acceptance.

## Raw and matching-family software contract

The unchanged target binary governs addresses, numeric states and timeout200.
Matching-family `l1audio/jsmf.c` supports the software purpose:

- `JSmf_Stop`, lines2273–2287, sets a playing stop flag and waits.
  `smfWaitDsp`, lines2182–2191, polls READY and sleeps; it does not run a DSP.
- `midiGetCmd`, lines1951–1983, consumes a commanded stop and emits
  `DSPSYN_CMD_STOP=FFFE`; the target enters state5. Natural EOF is separate,
  lines2002–2017: `DSPSYN_CMD_END=FFFF` and target state6.
- `midiDspEnd`, lines1928–1948, changes the commanded-stop/ABORT branch to
  READY without a natural `MEDIA_END` callback. Family enum numbers differ
  from this image and are not copied into target guards.

Matching-family `l1audio/dspsyn.c` lines396–467 fills the four-slot ring and
retains the ending command. Lines495–574 describe one-slot consumption on
control2, a control3 stop request only after the ring is empty, and idle0
processing. Lines469–480 schedule the native audio-off/end work. Lines402–421
free/unhook the synth and invoke its native end handler. The family does not
establish a universal seven-event count, a physical notification period or a
mailbox waveform. The policy bounds this particular empty-ring, sole-handle
case; value18 and Sleep2 are not recovered DSP timing.

Raw AM consumer `080D976A..080D977C` selects
`45BBC + 8*(consumer & 7)`, advances the consumer at `080D977A`, then invokes
the callback. Here the new shutdown occupies slot5: function`45BE4` and
argument`45BE8`,32 bytes after the first-stop slot. The required sixth dequeue
therefore has producer/consumer**6/6**, function`080D97F5`, argument0. Raw
`080D9844` authors pending839; it does not supply a DSP acknowledgment.
Matching-family `am.c` lines1601–1603 corroborates queue-get before invocation;
lines3044–3064 describes native queued audio-off work.

## Separate finite input and output guards

The new owner records the actual third pre-instruction, one-byte native store
and commit at `080E90CE/080E90D0`. Its request source is
`continuously-observed-third-native-store`. It cannot adopt state3/stop1 from
a diagnostic export, a retained word or a legacy state already after the
producer. An identical pause/resume at the same unexecuted pre-instruction is
idempotent; a changed context or repeated stop retires the token.

Both old WT owners retain their seven records. Their actual retirement first
identifies the repeated third stop, then the new authored stop1, then the real
producer's clear0 at `0813D390`. Both keytone owners retain their request,
first native wait, one idle0 and one start2. Only narrowly expected retirement
metadata and their actual live SHERIF cursors may change; no request age,
spent record or historical input is reset.

Each source31 pulse admits exactly these ordered H16 consumers:

| Native read | PC | Deliberately virtual input |
| --- | --- | --- |
| `80320010` | `080E9BB6` | Status0 |
| `58000004` | `080E9BBC` | Quiet lane0 |
| `58000008` | `080E9BDE` | Ordinary notification19 |
| `5800000A` | `080E9BF0` | Quiet lane0, after the actual mailbox08 clear |
| `5800000C` | `080E9BFC` | Quiet lane0 |
| `5800041C` | `080DCBB6` | Control2 for events1–6; idle-test0 for event7 |

The selected read never replaces the authoritative MCU word. It remains1
until the native CPU authors3 at `080DCCA8`. One nominal device tick after
verified native progress is an explicit scheduling convention. Every next
event requires its preceding native tick and HISR return; event2 additionally
requires the task's actual FFFE/stop-clear/four-slot production.

The isolated unchanged-code sequence is:

| Event | Required/native software progress |
| --- | --- |
| 1 | Producer clears stop1, enters state5, fills four slots and retains ending-state1/FFFE |
| 2–5 | One native slot consumed per invocation; head0→4, tail4 |
| 6 | Empty-ring branch authors MCU control3 and clears the end-command |
| 7 | Ending data schedules native audio-off; producer becomes6 while consumer remains5 |

The pending839 guard requires the actual dequeued queue6/6, current callback
slot`45BE4/45BE8`, native caller/frame, audio-clock-off request, all seven
completed notifications and the complete retained predecessor histories.
The state2 observer additionally requires execution of the original
`0813D328` STRB and its `0813D32A` commit. An old2/2 or4/4 shutdown cannot
satisfy it. A retired owner ignores later end-handler observations without
inspecting or modifying another epoch's queue.

There is no eighth input, fourth playing stop, fourth playback reply,
ordinary-memory repair, host callback invocation, sample output or generic
completion. Later essential unknown behavior remains diagnostic.

## Validation and limits

`tests/test_ot208_third_wt_stop_service.py`: **80 passed, 0 skipped** with the
external firmware and genuine pre-store archive. Coverage includes normal
archive loading, original stop STRB execution, unchanged native seven-event
IRQ/HISR/task/ring behavior with42 H16 reads, exact prior-budget preservation,
the new shutdown-slot guards, missing/replayed history, wrong editor/contact,
asset/channel/code changes and retired-third end-handler isolation.

`tests/test_ot208_third_wt_stop_machine.py`: **15 passed, 0 skipped**. Host
routing tests preserve widths and authoritative MCU writes. Genuine archive
tests cover prospective strict-to-selected policy roundtrips, a separately
observed passive native request, equal restored continuations and rejection
of missing third-owner fields or missing older histories in the V13 schema.

The native seven-event fixture ends at the actual frame-work wait with
AM6/5. It does not introduce a TDMA pulse, dequeue the callback or claim live
state2. The839 and original end-handler STRB tests arrange explicitly labelled
future software contexts only to verify their guards. The integrated run
separately confirms sixth-callback consumption and839, then stops before the
next essential partial-word read. The subsequent confined-clear run separately
confirms the native state2 store. End callback delivery and a visible return
to Home remain unproven here.

```powershell
$env:OT208_UNLOCKED_FIRMWARE='C:\firmware\OT208_ALNL1_Unlocked'
$env:OT208_THIRD_WT_STOP_STATE='C:\captures\end-from-star-one-20261103-182931\next-boundary.ppst'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot208_third_wt_stop_service.py -q
```

Firmware, supplied reference C, state archives and runtime captures remain
external. No reference C is compiled. The commit pause remains in force.
