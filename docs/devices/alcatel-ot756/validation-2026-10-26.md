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

Historical physical long-Deny runs262/272 deliver the original174-frame key timer and
native long-key message, but do not reach power-off within their10000-opportunity
budgets. The no-input270 continuation adds6000 opportunities without a power
request. Native media/filesystem cleanup remained unresolved in those runs. These are clean
**BUDGET_EXHAUSTED** results, not shutdown passes. Those historical results
did not establish physical shutdown from Home or Settings. Exact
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

## Identity, logical audio and normal shutdown follow-up

The preceding fingerprints describe the initial IRQ/sound/window batch. Later
validated changes correct the [synthetic identity](equipment-identity.md),
complete [normal shutdown and off-window serial isolation](runtime-errors-and-power.md),
and recover [logical sound files](sound-resource-boundaries.md). The current
identity default is verified through the original formatter/checksum; old
profiles and cached RAM remain exact. No new fresh reset-to-Home run is claimed
for that changed identity input.

**CONFIRMED — controlled native file APIs:** all three noisy WAV exports had
been carved across unrelated filesystem records. Reconstructing the native
allocation chains produces 150064-, 17366- and 27582-byte logical files. Original
open/size/read/close APIs independently return those same complete bytes in294R4,
with106 successful calls and97 reads. Full corrected PCM captures also match an
independent unsigned8-bit conversion/resampling. The source image is not shown
to be corrupt, and no filtering or arbitrary sample trimming repairs the audio.
Earlier raw-carve auditions retain their transport-only scope.

**CONFIRMED — controlled native transport and actual host output:** corrected
WAVs and original game scores pass native upload/completion/close. All31 logical
MIDI files are attempted across recorded runs:24 produce PCM and seven return
explicit unsupported responses under the existing duration, track-count or
track-ending rules. Four MIDI/WAVE interruption directions have actual SDL
busy/owned-Sound witnesses before original close44; the old owner retires and
only the replacement completes. Phone sound-menu and Java-player routing retain
their separate scope. See [sound evidence and reports](sound.md).

One valid dense score exceeded the existing50-million oscillator-work bound at
22050Hz. The model now retries only that exact preflight refusal at a bounded
lower host synthesis rate, rebuilding Nyquist-limited partials. The actual
45.28-second/2320-note score renders at11025Hz. Native bytes, pitch/time metadata,
duration, EOF, shared work limits and PCM/WAVE data are unchanged. Unsupported
formats and unrelated errors continue to report failure clearly.

**CONFIRMED — native normal shutdown with controlled request admission:**
native300 executes storage flush and cleanup through original prepare/off
commands after the stored-PIN correction. Queue0, ARRAY mode, no pending NOR
operation and all16 durable sectors are verified. Three fresh SDL checks using
that actual off archive preserve queued serial bytes with zero off-state polls,
keep the window open, accept load/Reset and close normally with status0. Physical
key admission is recorded independently in the [power evidence](runtime-errors-and-power.md).

| Focused selection | Result | Coverage |
| --- | --- | --- |
| 125 +125-r2 |83 PASS/1 new fixture FAIL, then1 PASS |84 distinct latest passes: original identity conversion/checksum, profile and NOR/state checks |
| 126 +126-r2 |117 PASS/4 capture-fixture FAIL, then4 PASS |121 distinct latest passes; earlier raw corpus retains its limited provenance |
| 127 +127-r2 |246 PASS/4 journal-fixture FAIL, then4 PASS |250 distinct latest passes: current PIN storage, native RMW, initializer, state and power |
| 128 |26 PASS /0 FAIL /0 ERROR /0 SKIP |Exact-image logical-file inspection, malformed chains and safe exports |
| 129 |9 PASS /0 FAIL /0 ERROR /0 SKIP |Native interruption/refusal cases using reconstructed logical files |
| 130 |39 PASS /0 FAIL /0 ERROR /0 SKIP |Stopped windows, native errors, queued serial bytes and load/Reset ownership |
| 131-r2 |135 PASS /0 FAIL /0 ERROR /0 SKIP |14 new host-rate fallback cases plus controller, formats, state and logical interruptions |

The original131 setup failure ran zero tests and remains preserved. Its repaired
run uses the same reviewed code. Subsequent CRLF-to-LF normalization is certified
to have identical compiled code and AST positions; it is not a new behavioral
change or another firmware run. The tested131 source/test fingerprint is
`c5ebf547aaadacebb2e4edb8eadc48767ca589e30026abeee2637ee3920bbb19`;
the normalized renderer SHA-256 is
`e14ba07286594cad53b92c4263933dcd49e34c9f63812e1591f948896920af4a`.
Its report SHA-256 is
`841e75cbc0354106b2a53c12109a55ba2ce51d594e0815c5fe6472bf939bcaa5`.
Detailed pages retain earlier failures, exact commands, source/library seals and
negative input checks. These overlapping selections are not summed as a new
repository total.

The latest relevant checks can be repeated with the validated external firmware
variables set:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_sound_inspection.py
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_sound_rate_fallback.py tests/test_ot756_sound_formats.py tests/test_ot756_sound.py tests/test_ot756_sound_state.py tests/test_ot756_sound_interruptions.py
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_stopped_window.py tests/test_ot756_native_errors.py
.\.venv\Scripts\python.exe scripts/inspect_ot756_sound.py $env:OT756_FIRMWARE --extract C:\captures\ot756-logical-sounds
```

Captured pytest commands additionally select separate JUnit output files. The
extractor requires a new directory and never overwrites the bad raw exports.
Full regression remains **DEFERRED**. No replacement wheel/debug/release builds
or ordinary sound-menu/Java-player acceptance are claimed by this follow-up.

## Ordinary SDK mode0 logger and archive ownership

Physical312 later reached the original shutdown producer and stopped at the
SDK's ordinary no-payload logger: event91/tag0148, TCB1CBC, SP0315BE7C,
PC03B72062 and LR03B5CFB5. This mode0 ring call had fallen through to the
separate finite task1002 counter owner. The failing final CPU is preserved;
native316 instead restores healthy312 progress14000, before that request.
The [public logger contract](error-log-timestamp.md) now admits initialized
clients of the original no-payload public APIs using exact task/profile/R10,
stack, original BL/frame, gate, transaction, ring and clock-latch proofs.
It supplies only HIGH/LOW input; original instructions retain logging and all
following decisions. Mode80 and root-IRQ pairing stay strict. The four component
fields, configuration identity and time-grid default are unchanged;
the marked new dictionary grammar does not rewrite historical receipts.

The finite task1002 owner remains authoritative for its actual saved caller
ancestry. A later finite LOW/post-LOW at the same numeric SP as a retired public
call is not mistaken for public ownership. Delegation requires no public pending
latch, the ring return and a mode0 tag. An unlatched primary LOW still rejects.

| Selection | Actual result | Scope |
| --- | --- | --- |
| 132 |147 PASS /0 FAIL /0 ERROR /0 SKIP |34 new mode0 cases and113 retained mode80/IRQ/task1002/ABI cases |
| 133 |150 PASS /0 FAIL /0 ERROR /0 SKIP |The same roster plus three mixed-owner/archive regressions;37 new cases total |

These overlapping runs are not297 distinct checks. Each used a fresh isolated
checkout of `217b1ec` with only the logger source and new fixture overlaid, plus
matching shared native DLL
`09c9072133c811880cf77b8239d917430fff618e5a6c260a507b39978faf8b38`.
The final133 source/test/build input fingerprint is
`e50b3bb2c742b37b11d52b323a6c26424893c9ac6b8ac9922b96656c3191da37`.
Its tested LF source is
`00216cc1fbbb4ed152958a93cce7a744337defd126edb5c020f6437521592849`;
the raw working-copy form has identical AST positions after normalization.
Both trees and native caches remained unchanged during their runs.

Reports are under `artifacts/shared/ot756-port/`:

- `focused-132-public-mode0-logger-20261026.json`, SHA-256 `5b9fcf2402fa723aa4ef52637ac3cda006355b724e2f86b0c1c6646ab88b287c`.
- `focused-133-public-mode0-logger-20261026.json`, SHA-256 `f02a60f712e2cac4b33374be6924a265b07b277368fa98b2d12bc0646f27537c`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_error_log_mode0.py tests/test_ot756_error_log_timestamp.py tests/test_ot756_error_log_native_abi.py tests/test_ot756_error_log_irq.py tests/test_ot756_log_timestamp.py
```

The controlled fixtures execute the original logger body through its return at
B5CC0E, before the outer policy lookup; they do not claim complete wrapper or
physical shutdown return. Native316 independently retires the real SDK mode0
sample at frame9986 and publishes matching native ring bytes before continuing
filesystem/storage cleanup. It uses the exact132-tested runtime; the later133
change affects the separate finite-stack archive case. Its closed proof is
`hle-investigation/native316-semantic-audit/closed-physical-native-cleanup-progress-proof.json`,
SHA-256 `2f83f34f73846216b3d46fdc5f1df20258d8a31723508b0419da5d7eec78dcd4`.
Final physical-off/durability evidence remains separately recorded in
[power and retained windows](runtime-errors-and-power.md). Full regression and
new package builds remain **DEFERRED**.

## Physical long-Deny shutdown and retained off window

**CONFIRMED — native physical-input lineage:** continuation322 reaches actual
`POWER_OFF` at opportunity12705, with no execution/finalization errors. The
original flush returns status0/busy0 at12504; normal shutdown enters `B39D7C`
with reason70 at12616 and executes prepare16 at `B4279A`, then off1 at
`B427AE`. The storage queue is empty, NOR is in ARRAY mode with no pending
operation, and all16 durable sectors match the final archive. NOR has28975
completed operations. The initiating End/Deny contact, native long-key message
and original `E12260` admission belong to the sealed preceding physical run;
no borrowed API, contact, timer shortening, clock change or event replay is
introduced in322. This closes that specific Home-derived physical shutdown
route, rather than every menu/call lifecycle.

This run uses immutable runtime316, the exact132-tested public logger. The
later133 follow-up changes only ownership validation for the separate finite
stack-address case. The closed native report has SHA-256
`db17ee1008099dbf561396ff8be59fd1af0dd48035d820dce5cce5c373e001df`.
The complete archive/CPU/work/runtime/durable-storage proof is
`hle-investigation/native322-semantic-audit/closed-full-physical-native-power-off-proof.json`,
SHA-256 `b22cd6c799ddf90bbc67e4e881a3d919ed99bc21b2c6b25fc8b7a87d7b61589e`.

Three real SDL window checks with dummy video/audio drivers load the actual off
archive: wait then close, public F4 load, and Phone-menu Reset all pass. The old
off phone's CPU, ordinary memory, configuration, device time, serial state and
flash remain unchanged; queued serial bytes are not consumed and endpoint
polls remain zero. The window stays open with off-state controls available.
Reset may start a fresh original guest; these checks do not claim a new Home
boot. Their report SHA-256 is
`22113da5c5e9b3d2271eda501f459294714940ce998d0b97f4c425a9d14bb243`.
See [physical shutdown and host evidence](runtime-errors-and-power.md) for the
exact source lineage and bounded host actions. These checks are additional
scope-specific evidence; full regression and new packages remain **DEFERRED**.

## Ordered follow-up: compact interface menus

The shared window has a model-declared compact interface-menu option, enabled
for OT-756. The root list retains declared channel order, while each submenu
uses the same endpoint manager, activation actions and socket editor. This
changes host layout only. The original flat layout remains the default for
other models. Mouse, keyboard, input release and independent endpoint ownership
are covered, including the actual OT-756 three-channel metadata and keypad.

The first focused run exposed an introduced window-initialization error:
22 PASS /8 FAIL /121 ERROR. After moving the new option check to its immutable
specification, the same selection passes **151/0 FAIL/0 ERROR/0 SKIP** in an
isolated `f688eff` tree with only the owned source/test overlays. Reports remain
under `artifacts/shared/ot756-port/ordered-item2-ui-20261026[-r2].json`.
No firmware-menu admission or full regression is claimed by these host checks.

## Ordered follow-up: shared NVRAM menu

All three devices now place portable-storage import/export and confirmed reset
in **NVRAM**. **Phone** retains Reset and Change language. The storage actions,
file chooser, confirmation, restart and compatibility checks are unchanged.
Focused host checks exercise the new location and retain cancelled/failed
chooser and default-cancel reset behavior. The selected shared, LG, OT-715 and
OT-756 UI checks pass **206/0 FAIL/0 ERROR/0 SKIP** with the external OT-756
image configured; source inputs remain unchanged during the run. The report is
`artifacts/shared/ot756-port/ordered-item3-ui-20261026.json`.
Host-only synthetic-LCD captures under
`artifacts/devices/alcatel-ot756/ordered-ui-20261026/` show the compact interface
list, UART options and separate NVRAM menu. They are layout evidence, not a
firmware screen or boot result. Full regression remains deferred.
