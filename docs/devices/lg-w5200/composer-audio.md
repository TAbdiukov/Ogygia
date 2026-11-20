# Melody composer playback

The composer uses synthesized SMAF score tracks, unlike the sampled ATR/Awa
sounds decoded by the separate sampled-wave path. Its original Listen handler
builds an iMelody string, sends task8 event `0x1A71`, and converts that string into
SMAF before starting playback. Note previews use the separate `0x1A73` handler.
The initial Edit list's ten "No title" slots contain factory melodies. Confirm
selects a row; a digit pressed on that list may be ignored by its original widget.
The emulator renders the resulting notes with approximate harmonic voices;
it does not reproduce the handset's Yamaha FM instrument timbres.

## Original investigation and track-pointer evidence

The failures in this section describe probes before the score device was
implemented. The supported device behavior below resolves those guarded
Composer paths while preserving null unused pointers.

Unused pointers are intentional. Original initialization zeroes five track
slots. The parser fills only slots with present track chunks and sets an
active-track mask. For MTR1 through MTR4, it moves pointers from slots 1..4 to
slots 0..3 and shifts the mask right. It leaves slot 4 unchanged. Consequently:

| Input | Five pointer fields after parsing | Active mask |
|---|---|---|
| One MTR1 preview | T1, null, null, null, null | `0x01` |
| Four MTR tracks | T1, T2, T3, T4, T4 | `0x0F` |

The duplicate fifth pointer is an inactive leftover from that shift. It is not
an extra track. Running the original initializer, parser and validator in
isolation accepts both layouts, independently of emulator audio policies.
The single-note preview has a 1,000 ms gate; the captured first melody lasts 7,500 ms.

Most native playback loops test the active mask. One metadata scan in
`sub_210E80` instead visits all five pointers and reads a halfword at offset 44.
Its instruction at runtime `0x01210FB6` faults at address `0x0000002C` for the
accepted one-track preview. The historical low-address bus response is unknown;
the emulator continues to protect low-memory reads. Filling unused pointers
would misrepresent the accepted native data structure.

In the investigation before score-device support, this was separate from
Listen's silence. The captured four-track Listen had non-null pointers, passes that scan, then fails preparation in
`sub_20D370 -> sub_20E61E(1,64)`. The latter polls the sound-device acknowledgement
after sending the Yamaha voice definition and returns failure when it never
arrives. No native playback start follows that failure.

## Supported device behavior

`audio.smaf_scores=true` enables the bounded composer score device by default.
The original firmware still parses the container, opens its sequence/context,
changes sequence state, handles repeats, sends completion notifications and
frees its own resources. The adapter implements verified synthesizer prepare,
start, stop and rewind operations for an owned, decoded score. It schedules
end-of-media through the original `sub_210296` callback, preserving repeat=0
(continuous replay), finite repeats and original completion cleanup. Host mute
or output-device failure does not change guest playback success or timing.
In real-time mode, the completion deadline includes time spent rendering and
starting host PCM. A passive monotonic-clock sample accounts for that delay
without consuming firmware ticks. The captured 7.5-second melody takes about
0.30 seconds to render and sounds through its final millisecond; starting its
deadline before rendering would truncate the last note. Deterministic runs
retain their virtual-tick scheduling.

Every transaction requires original instruction/caller fingerprints, native
audio task8/channel4, the preview or converted-composer resource contract, and
agreement between the parsed active tracks and the supplied runtime buffer.
Absent pointers remain untouched. Unknown formats and unrelated calls do not
receive blanket success; the existing unsupported confirmation-score policy
remains separate. `audio.smaf_scores=false` restores the previous diagnostic
behavior for investigation.

The HPS decoder validates CRC, chunk bounds, track identities, phrase markers,
note pitches, gates, rests, program/bank and volume controls. It supports up to
four melodic tracks, 256 notes, 512 events, sixteen concurrent voices and 60 seconds.
Unknown event extensions are rejected. Pitches, timing and levels come from the
original generated score; instrument definitions are reported but represented
by generic harmonic voices. This is functional composer playback, not complete
SMAF/chip or analogue emulation.

`audio.wav` captures emitted score PCM chunks, as it does sampled waves. It is
not a wall-clock recording: repeated chunks, overlap and manual stop timing are
reported in the trace, not reconstructed in the WAV. Disable host key clicks
with `--set audio.keyclick_fallback=false` to inspect firmware sound alone.

## Evidence and checks

All addresses named `sub_...` are reference/file offsets. The supplied BIF loads
with runtime address equal to file offset plus `0x00FFFFF8`. Relevant original
routines are: Listen 154B50, iMelody generation 1579A0, download 15B8C0/509C8,
conversion 207A84, preview 50BD4, parser 20FD44, validator 210210, prepare 210E80,
start 2110D4, stop 211170, rewind 21165C and completion 210296/209956.
Native note/timing grammar is established by 208AEC, 208BD4, 20C1E0, 20E71C,
20E9B4, 20F22C and 20FAEC. The reference C is evidence only and is never compiled.

Read-only captures are retained locally in `artifacts/devices/lg-w5200/composer-track-state`,
`artifacts/devices/lg-w5200/composer-device-before` and `artifacts/devices/lg-w5200/composer-before-raw`.
`tests/test_score_tracks_firmware.py` checks native parser semantics;
`tests/test_smaf_score.py` and `tests/test_score_device.py` check decoder bounds,
PCM and device ownership/lifecycle contracts without embedded firmware assets.

```powershell
.\.venv\Scripts\python.exe scripts/validate_composer_ui.py C:\firmware\w5200.bif --output artifacts/devices/lg-w5200/composer-check
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q
```

The UI validator navigates the original menus using physical SDL scancodes;
assertions require firmware-originated score PCM and native completion rather
than accepting a host key click as melody playback. Use `--loop-audition`,
`--preview`, `--stop-first` and `--listen-count 2` for the full lifecycle run.

### Deterministic Composer regression

The validator's optional `--deterministic` mode uses the existing one-tick-per-
quantum test profile and ordinary `Machine.run(..., realtime=False)`. Key holds
and route dwells use native virtual ticks: the configured rational650/3 rate
gives22 ticks for100ms and325 ticks for1500ms. A host scheduling pause cannot
advance those input decisions or add timer work. This changes the validation
harness only; interactive emulator timing and the default real-time validator's
75-second wall budget remain unchanged.

```powershell
.\.venv\Scripts\python.exe scripts/validate_composer_ui.py $env:W5200_FIRMWARE --output artifacts/devices/lg-w5200/composer-deterministic --preview --stop-first --loop-audition --listen-count 2 --deterministic --max-quanta 20000 --watchdog-seconds 1800
```

The20,000-quantum guest-work bound remains finite even if readiness never
arrives. A separate1800-second host watchdog guards liveness; the subprocess
test allows1830 seconds for final diagnostics. These are separate failure
reasons. The watchdog does not admit incomplete menus, shorten score durations
or supply firmware callbacks. All12 original steps/24 key callbacks, repeat
rollover, preview/Stop/replay, firmware PCM and native ownership cleanup remain
required. The test also verifies the actual snapshot is deterministic, has no
host clock and uses one quantum per tick. Four host-only cases cover stalled
host scheduling, independent failure bounds, rational rounding and unchanged
default real-time behavior.

The provisional300-second-watchdog closure passes81 checks (4 new timing,
1 external-firmware Composer,34 shared timing and42 score-device) at fingerprint
`e02fd2591a4bc265c83decd3014ba63de8e4e8c343d1fdd51b5dbc8fac2a6d61`:
296.38 pytest-console/297.1448218 host seconds. Its native child completes
13371 quanta/13370 ticks in286.8549523 wall seconds, all lifecycle assertions
passing and neither budget exhausted. That leaves little host margin for a
parallel full suite. The final1800-second watchdog changes only liveness
metadata; pacing, guest-work bound and native success assertions are unchanged.
The final80 host checks pass with zero failures/errors/skips in1.26
pytest-console/1.9852622 host seconds at unchanged fingerprint
`79f21aa680bbde418a39d65ec808b926a8a6dd073562a552d6124ba6f8f00c8b`.
This is a separate closure from the provisional81. Full004 was stopped by the
user's explicit request to skip testing and commit; it supplies no completed
full-suite result or final-tree native Composer claim. G1 remains NOT_PASSED.
See the ignored
[provisional focused report](../../../artifacts/shared/ot756-port/day-wrap-composer-deterministic-focused-001.json),
[bounded native-child summary](../../../artifacts/shared/ot756-port/composer-wall-budget-review/deterministic-focused-001/summary.json),
[final host-check report](../../../artifacts/shared/ot756-port/day-wrap-composer-watchdog-focused-001.json)
and [day-wrap gate record](../alcatel-ot756/day-wrap.md#one-requested-full-suite-gate).

At the Composer implementation checkpoint, both rebuilt executables passed
the original Composer Listen path with all 12 physical press/release callbacks, nonzero score PCM, original completion,
freed native handles and no audio/ownership diagnostic. Their existing
bootstrap, LCD, sampled-wave, key and five-command AT checks also passed.
An actual Windows playback smoke test opened WASAPI and played the decoded
one-second firmware preview; capture-only tests were not counted as that check.

| Build | EXE SHA-256 |
|---|---|
| Debug | `e17a8908ed0fb415baee2695f2f1a1ea5a7108d1fe7d6fad73a91260b0133223` |
| Release | `99c72296feb64f5f84dce544da6c29396bed9e8d087a2e915e05b8bc8935a2d6` |

Package evidence: `artifacts/devices/lg-w5200/composer-final-package-debug/validation.json`,
`artifacts/devices/lg-w5200/composer-final-package-release/validation.json`, and
`artifacts/devices/lg-w5200/composer-final-package-baseline.log`. Windows output evidence:
`artifacts/devices/lg-w5200/composer-device-smoke/validation.json`.


The extended source regression also passed automatic repeat=0 rollover, a C4
preview, explicit right-softkey Stop before the deadline (now F11; formerly F3),
and two complete replays of the identical edited melody. All 24 key callbacks returned, native ownership was
released, and the six emitted score segments contained PCM. Its validator waits
for the firmware to restore the Options descriptor after completion; queuing
that key immediately had tested an unrelated editor transition instead.
Evidence: `artifacts/devices/lg-w5200/composer-firmware-regression-v2/test_original_composer_preview0/composer/validation.json`.

After the final real-time deadline correction, all 225 affected checks passed
with the external BIF, including the complete Composer lifecycle, audio PCM,
original parser, CPU/host-clock integration and device ownership tests
(`artifacts/devices/lg-w5200/composer-final-targeted.log`).
