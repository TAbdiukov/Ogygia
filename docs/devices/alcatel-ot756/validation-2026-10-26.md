# OT-756 IRQ, host lifecycle and sound validation, 2026-10-26

This batch fixes the IRQ-origin timestamp logger and its subsequent native
timer cancellation, keeps stopped/error sessions visible, and adds best-effort
sound. It continues from healthy saved states; it is not a new cold-boot or
complete handset acceptance. Firmware remains external: 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

## Corrected clock and IRQ logging

**CONFIRMED — native reset-lineage continuation:** native260/266 normally load
healthy254p3, descended from original reset241. Their initial canonical manifest
and all45 blobs equal that source. The original IRQ logger publishes both
primary and ring timestamps, event10/tagAC20, at frame13976. Native266 then
executes the original error-handler cancellation and both disabled-programmer
halfword stores. No host call replaces the logger, list cancellation or guest
error handling. The [logger contract](error-log-timestamp.md) and
[cancellation contract](queued-error-disable.md) preserve their live caller,
relocated code, IRQ/gate, transaction and retired-receipt checks.

The corrected counter/frame relation remains exact through these boundaries.
However, native266 stops after622 opportunities at:

```text
PC 03B39D6E, Thumb/SVC, LR 0001650D, SP 0003C2A8
LDRH R0,[R6,#14h], R6=06000800 -> unimplemented register 06000814
```

**STRONG INFERENCE — binary instructions:** the following bit0 clear/set/store
and loop form a reset-request path. Its physical register semantics remain
**UNKNOWN**. This is distinct from normal shutdown. The guest's countdown at5020
has expired; its native refresh predecessor remains unresolved. No host refill
or guessed ready value is supplied. Native264's larger8000-instruction allowance
with the same32 raw ticks still expires that countdown. Corrected-clock Home,
completed IRQ unwind and default adoption remain unaccepted. Launch retains the
Home-tested `legacy1024` grid; archives are not silently retimed. These relative
clock joins do not establish physical MHz.

Ignored native proof:
`artifacts/devices/alcatel-ot756/hle-investigation/queued-error-disable-20261025/native266-counter-disable-proof.json`,
SHA-256 `0f5f37bb3de10571a9aab27cc94ff12d0027583fae2ad2ed3892390b93837e2d`.
Failed final CPUs were not adopted as healthy checkpoints.

## Window, shutdown and errors

**CONFIRMED — controlled original-instruction and host fixtures:** successful
`POWER_OFF` leaves the emulator open, with **Phone is off — Reset to restart**.
No further guest work, device time or serial input is admitted while stopped.
Reset and state controls remain available. Runtime, interface, presentation
and audio errors retain a persistent notice and the last native display.
Flagged native firmware error requests are observed passively; their original
handling still executes. An unrecovered execution error retains exit status1.

Audio presentation stops at native off, work-budget and diagnostic-stop
boundaries. Accepted/rejected loads preserve the correct output owner; failed
storage import restores mute/volume lazily without executing guest work or
opening playback. Backend cleanup errors cannot hide the original error.

Physical long-Deny runs262/272 deliver the original174-frame key timer and
native long-key message, but do not reach power-off within their10000-opportunity
budgets. The no-input270 continuation adds6000 opportunities without a power
request. Native media/filesystem cleanup remains unresolved. These are clean
**BUDGET_EXHAUSTED** results, not shutdown passes. Normal off-endpoint support
does not establish complete physical shutdown from Home or Settings. Exact
contexts and proofs are in [stopped phones and errors](runtime-errors-and-power.md).

## Sound and performance

The [best-effort sound bridge](sound.md) accepts original native40/44 commands,
actual uploaded bytes, ordered buffers and native46 completion. Recognized
MIDI/WAVE metadata controls decoding and duration. Pure IAL/SEQ decoders are
reused without OT-715 board constants or firmware ABI. Voices, allocation and
processor latency are explicitly virtual policies; compressed/RF speech is
unsupported. Controlled native transport/IRQ/PCM and save-state checks pass.
Handset audition and the game's Java-player start remain separate native gates.

Audio capture refuses resolved or hardlink aliases of protected firmware and
storage before constructing the backend. The launcher also protects profile
and host configuration paths. The direct controller API permits an unused
colliding path when capture is disabled; the launcher conservatively reserves
`audio.wav` regardless. Host output failures remain advisories and never
determine guest sound status.

The [Home-to-menu follow-up](performance.md#home-to-menu-follow-up-2026-10-25)
removes repeated import/dictionary work from the timer geometry helper. Three
native menu endpoints retain identical full CPU, pixels, work, manifests and
all39 blobs. Scalar helper timings improve; adjacent whole-route trials show
no reliable overall gain. The earlier20.92% ordered-pair result belongs to the
separate native timer-history optimization. No new general FPS gain is claimed.

## Focused checks and reproducibility

The final checks use an isolated checkout of parent
`03b5d73fad87da20e7ac2c898022b57ff2722c10` with only the intended OT-756/index
changes overlaid. Unrelated local OT-715/shared edits are excluded. The shared
native helper is rebuilt from that checkout's matching source, SHA-256
`aea60de731ab50cdeecc37430c9f83f34390ac1dcee920e8df22d8a270466d8a`;
DLL SHA-256 `09c9072133c811880cf77b8239d917430fff618e5a6c260a507b39978faf8b38`.
All three external firmware variables are configured and identity-checked.

| Check | Result | Scope |
| --- | --- | --- |
| Focused116 |235 PASS /0 FAIL /0 ERROR /0 SKIP | Geometry helper, timers, nested IRQ and archive checks |
| Focused122 |63 PASS /0 FAIL /0 ERROR /0 SKIP | Audio/window cleanup, error notices, load/import ownership |
| Focused123 |320 PASS /0 FAIL /0 ERROR /0 SKIP | Final combined IRQ, cancellation, sound/state, host and clock contracts |
| Focused124 |71 PASS /0 FAIL /0 ERROR /0 SKIP | Final audio path guards, all controller/host sound checks and CLI defaults |

Selections overlap and are not added as a repository total. Earlier Sound
fixture failures and affected repairs remain recorded in the [sound guide](sound.md).
Production refusal assertions and image/code guards remain intact.

The exact pytest selector commands, run from the repository root with external
`OT756_FIRMWARE`, `OT715_FIRMWARE` and `W5200_FIRMWARE` set, are:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile -q tests/test_ot756_error_log_irq.py tests/test_ot756_queued_error_disable.py tests/test_ot756_source1_nested.py tests/test_ot756_source1_geometry.py tests/test_ot756_sound.py tests/test_ot756_sound_formats.py tests/test_ot756_sound_state.py tests/test_ot756_stopped_window.py tests/test_ot756_native_errors.py tests/test_ot756_clock_control.py tests/test_ot756_machine.py tests/test_device_definitions.py::test_bundled_models_and_entrypoints_are_discoverable_and_immutable tests/test_device_definitions.py::test_metadata_indexes_the_actual_backend_and_single_memory_authority
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile -q tests/test_ot756_audio_paths.py tests/test_ot756_sound.py tests/test_ot756_cli_defaults.py
```

Both captured invocations additionally select their own `--junitxml` file.
Their source and native-library hashes remain unchanged during each run.
Focused123's executable/test fingerprint is
`02b807a4474f24287266f94a7db07f5e5be5286de69001058e950410444b520a`.
The final audio guard delta is verified by124 at
`2a59545667dd25fd06736ab5a4ee7b4486d7a5ea5ab3538ead87063c46328f71`.
Later documentation updates are checked separately and do not imply another
execution run or new package builds.

Ignored reports under `artifacts/shared/ot756-port/`:

- `focused-123-clean-ot756-contracts-20261026.json`, SHA-256
  `8cec93c4e7292caf246fa7e0b652d44595a990ad21c59d1a11b59015cb173019`.
- `focused-124-audio-paths-20261026.json`, SHA-256
  `cbe0ae484cb4e45b4dd1c9e4c09c951dba49639be459adac7263bcf66dd99c00`.

**Full regression remains DEFERRED by the user.** The last completed full gate
still has15797 PASS /58 FAIL /34 SKIP /0 ERROR. Subsequent focused repairs do
not constitute a clean full rerun. Prior [package builds](validation-2026-10-25.md)
describe their own older tested fingerprint; this batch does not replace them.
M4 on the experimental clock, ordinary physical shutdown, complete game/audio
coverage and a clean final regression gate remain outstanding.
