# Games audio investigation: pre-implementation baseline validation

**Update, 7 October 2026:** this report validates the recorded pre-implementation
baseline; its test counts and unresolved VOX statements remain historical evidence.
The subsequent [VOX implementation](ot715-vox-playback.md) and [retained-state
validation](ot715-vox-validation.md) record supported decoding/playback and later
checks separately.

This report revalidates existing startup, SEQ, DSP, host-output and save-state
contracts for the Games investigation. These are **VERIFIED OBSERVATIONS** of
the recorded source tree, not new discoveries about the handset's original timbres.
Game event/request findings and resource/instrument analysis are recorded
separately. No production playback or existing test expectations changed in
this work.

## Environment

- Revision: `c777d5893ca9f3b6760eea411bba70f754b69c0e`.
- Source Python, without `-O`: CPython 3.14.7, Windows 11 build 26200, x64;
  pygame-ce 2.5.8, Unicorn 2.1.4, pytest 9.1.1.
- External OT image SHA-256:
  `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
- External LG image SHA-256:
  `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
- Native helper: `build/native/w5200_native.dll`, SHA-256
  `483cc629ea5d2da074bf4a2502d0a8944a79069d3c3157f4dda95609be6114f0`;
  native cached-MMIO, sparse hooks, alignment and callback helpers enabled.
- Startup controls: fresh PC/time zero and original NOR baseline, local SIM
  inserted, no checkpoint and no keypad input. Factory compatibility and
  guarded automatic power key remain enabled. `sound_diagnostics=false`
  disables diagnostic sound-request declines; it does not disable the explicit
  factory/offline-DSP compatibility profile.
- Deterministic board timing, `quantum=1000`, `cpu_work_scale="1/2"`,
  `cpu_slice_divisor=1`, `ticks_per_quantum=1`, `frame_interval=32`,
  `free_counter_ratio="6144/325"`, `timer0_board_clock=true`,
  `nor_deadline_clock=false`, `native_poll_cache=true`, sparse observers,
  native IRQ-gate and repeat-write batching enabled. Modeled seconds are board
  phases times `3/5200`; no physical ARM/DSP clock frequency is established.
- Headless host output: enabled, unmuted, gain 0.25, 22,050 Hz signed 16-bit
  mono, WAV capture enabled, key-click fallback disabled, playback disabled.
  The measurement runner selects dummy SDL drivers but opens no playback
  device. **Audibility on a physical host output was not tested.**

The full profile, native-helper identity, source identities, host platform and
guest state fingerprints are retained in the private measurement reports.

## Strict startup control

**VERIFIED OBSERVATION:** two fresh, uninterrupted boots completed startup and
native Home. One enabled passive causal tracing; the other disabled it. Their
final CPU banks, mapped RAM, NOR, milestone phases and captured PCM are
identical. The untraced run's before/after runtime manifest has no changed
source/device/profile/native-helper files.

| Stage | Observed result |
| --- | --- |
| Native startup descriptor | Physical `03AFB880`, raw `0FB880`; type-1 section at `03AFB8A0` |
| Original transport | `0437`/`04F5`, `0225`, eight `093C` DATA packets |
| Reassembled bytes | Exact original 100-byte section plus twelve zero padding bytes; padding excluded from decoded score |
| Decoded score | 16 notes, polyphony 2, channel 0, packed program 8/family 1/variant 0, volume 73, velocity 55 |
| Timeline | 586 ticks at 5,208 microseconds, 3,051,888 microseconds |
| EOF and PCM submission | Board phase 3,987; one `HostAudio.firmware_pcm` submission |
| Musical completion | Retained 5,290-phase playback; original `02B7,0` published at phase 9,277 |
| Original cleanup | One startup acknowledgement, STOP, RELEASE and sound-cleanup completion |
| Native Home | Committed Home return at phase 10,856; visible at 10,976 (6.332307692 modeled seconds) |
| Generated capture | 67,294 frames, 47,080 nonzero samples, minimum -4,144, maximum 4,000, zero clipped samples |
| Host errors | None; headless capture succeeded |

PCM-data SHA-256 is
`6d0958d07c486775675001a8d13ce7e5da2bc3c5842451e70c5389714c1e2299`.
This proves the current native startup path still generates nonzero PCM with
delayed native completion. It does not establish original DSP execution,
faithful instrument synthesis, Games request generation or host audibility.

The first measurement's broad source-tree hash includes `scripts/*.py` and
changed when another agent added the game tracing script during the run.
Its revision and tracked source-diff hashes stayed unchanged. That capture is
retained with this caveat; the second broad identity was stable, and its runtime
manifest and identical guest/PCM comparison supply the control evidence.

## Current renderer boundary

The request's startup-only baseline remains correct for
`ot715.synthesis.render_sequence`: packed program 8 alone has its provisional
modal model there, and other programs are explicitly rejected. The current
tree also already contains a separate
`ot715.approximate_synthesis.render_approximate_sequence` path for packed
programs 0, 8, 32, 56 and 80. Its piano/bass/brass/lead spectra are explicitly
substitutes; none is a recovered original DSP patch. Unsupported variants remain
errors. This pre-existing ringtone support is not new Games timbre evidence.

Native IAL playback is another existing path: original ARM interpreter and
countdown code drive the `0600B000` oscillator register. Its provisional factory
tuning and approximate filtered waveform are documented in
[IAL evidence](ot715-ial-tone.md). VOX codec/rate and missing instruments remain
unresolved. See [ringtone coverage](ot715-ringtone-previews.md).

## Checks actually run

The core and remaining test selections set both external firmware variables;
the probe-only selection requires `OT715_FIRMWARE` and has no LG cases. Both
files/hash identities were checked. Firmware-dependent cases ran rather than skipping.
The focused cases include real original resource bytes and native instruction
execution alongside bounded fixtures and mathematical/host-output tests.
Isolated native fixtures are not described as complete resets; the two startup
controls above separately validate the full reset-to-Home lifecycle.

| Selection | Result | Time |
| --- | --- | --- |
| SEQ/startup synthesis, exact endpoint, delayed native mailbox/ack, pending-sound restore, output failure/mute, melody/IAL resource and transport, shared/LG isolation and native additive equivalence | 447 passed, 0 failed, 0 skipped | 202.81 s |
| Remaining audio, DSP guards/transport/STOP/RELEASE/cleanup, key sounds, sound resources, IAL register/timing/restore and general save states | 1,780 passed, 0 failed, 0 skipped | 871.24 s |
| New Games probe contracts: disabled hooks, native-code/Thumb guards, independent event snapshots, guest invariance and bounded RAM-only file-read capture | 6 passed, 0 failed, 0 skipped | 5.40 s |

Total: **2,233 distinct tests passed, zero failures, zero skips**. The two
baseline selections do not overlap; the six new observer tests are separate.

Existing coverage checks unknown opcode/instrument rejection, packet identity
and ordering, unread responses, active transport, native EOF, request generation,
signed PCM saturation, pitch and sample-rate changes, volume/velocity,
polyphony, output failure/mute independence, reset and reconstruction of only
the saved audio suffix. Shared/LG coverage includes an actual LG firmware boot
selecting decoded SMAF audio without key-click fallback, and native
continuation after state load. No test was weakened or removed.

The new probe tests invoke observer callbacks against the external original
instruction bytes and use unchanged CPU-bank/RAM/NOR/IRQ/timer/keypad/DSP
fingerprints. Their fixture inputs are diagnostic test setup, not a claim that
the game produced a request. The separate paired native Games traces supply
the execution-invariance evidence. Probe callbacks only collect evidence;
unsupported source instructions/state produce an explicit diagnostic error.

An initial broad invocation accidentally selected no explicit files because of
a Windows separator expression and therefore began the entire test suite. That
process was stopped, is not counted as validation, and is retained only as
`broader.log`. The corrected selection checks a minimum file count and records
all 51 remaining paths in `broader-tests.txt`.

## Reproduction and private artifacts

Run from the repository root with external images:

```powershell
$env:OT715_FIRMWARE='C:\Projects\w5200emu\dist\w5200emu-release\___103_KK188451 (BF51G-1CALCN1).dat'
$env:W5200_FIRMWARE='C:\Users\Movies\Downloads\W5200P16_7_V309_040827.bif'

.\.venv\Scripts\python.exe scripts/measure_ot715_boot.py `
  --output artifacts/devices/alcatel-ot715/game-audio-validation-20261007/startup-strict `
  --timing deterministic --no-sound-diagnostics --causal --max-wall 300 --max-quanta 200000

.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q `
  tests/test_ot715_sequence.py tests/test_ot715_synthesis.py `
  tests/test_ot715_sound_endpoint.py tests/test_ot715_sound_endpoint_mailbox.py `
  tests/test_ot715_sound_deadline.py tests/test_ot715_audio_output.py `
  tests/test_audio_policy.py tests/test_audio_architecture.py `
  tests/test_ot715_melody_resources.py tests/test_ot715_melody_stream.py `
  tests/test_ot715_ial.py tests/test_audio_additive.py tests/test_audio_transitions.py `
  --junitxml=artifacts/devices/alcatel-ot715/game-audio-validation-20261007/focused.xml
```

Choose fresh output paths when rerunning the boot runner. The paired control uses
the same arguments without `--causal`, through private
`run_startup_control.py`; that wrapper only hashes runtime inputs before/after
calling the unchanged measurement runner. `summarize_controls.py` reads both
reports, the actual accepted packets, original external section and WAV bytes;
it never executes a command stream or changes guest state.

All generated material is ignored under
`artifacts/devices/alcatel-ot715/game-audio-validation-20261007/`:

- `startup-strict/measurement.json`, `causal.jsonl`, `audio.wav` and isolated NOR.
- `startup-strict-no-causal/measurement.json`, `runtime-manifest.json`,
  `audio.wav` and isolated NOR.
- `startup-control-comparison.json`: stage, payload, PCM and guest-invariance
  results; every comparison passed.
- `focused.log`/`focused.xml`, `broader-audio.log`/`broader-audio.xml` and
  `broader-tests.txt`: exact current test evidence.
- `validation-summary.json`: aggregate counts checked against JUnit XML,
  distinct-test identities and environment.
- `game-probe.log`/`game-probe.xml`: six focused tests of
  `tests/test_ot715_game_audio_probe.py` against the external image.
- `run_startup_control.py` and `summarize_controls.py`: private read-only
  reporting helpers, without bundled firmware or reference recordings.

The corrected remaining-suite command uses its recorded explicit paths:

```powershell
$remaining=Get-Content artifacts/devices/alcatel-ot715/game-audio-validation-20261007/broader-tests.txt
if ($remaining.Count -lt 20) { throw 'Incomplete test selection' }
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q @remaining `
  --junitxml=artifacts/devices/alcatel-ot715/game-audio-validation-20261007/broader-audio.xml
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot715_game_audio_probe.py `
  --junitxml=artifacts/devices/alcatel-ot715/game-audio-validation-20261007/game-probe.xml
```
