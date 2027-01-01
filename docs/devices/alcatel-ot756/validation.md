# OT-756 firmware validation

The full repository regression at `c0f97ec7bf85135a683c34764125971b204bf5e5`
ran on 4 December 2026 with 64-bit CPython 3.15.2 on Windows. The OT-756
test modules recorded **8,872 passed, 2 skipped, zero failed or errored**.
The two skips were resource-inspector tests that require Windows permission
to create file and directory symbolic links.

The run used the external 16 MiB TH4 KT18EK00 full image, product
`TH42V-3EALRU1`, with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The OT-756 native clock-history helper was built from the tested source.
FFmpeg and ffprobe were available for the offline media checks.

## Saved-menu performance follow-up, 1 January 2027

The [saved main-menu comparison](performance.md#saved-main-menu-navigation-1-january-2027)
uses the same supported external image and the recorded `slot3` profile.
Its final focused selection passes **238 checks, zero skips or failures**.
It covers the new active queued25 scanner, exact scalar types and chronology,
flat and nested geometry, instruction-history and IRQ prechecks, deadline18,
queued25 native execution/save boundaries, sibling IRQ records, debug output
and the retained clock-history companion. The scanner's malformed inputs keep
the original Python diagnostics; large Python integers retain fallback.
The additional free-counter, Source0 and Source1 polling selection passes
**168 checks**. With the successful saved-menu replay below, **407 distinct
selected checks have passing results**, with zero skipped inputs. This is a
focused validation result, rather than a complete full-device suite run.

Six alternating baseline/fixed headless navigation runs retain identical full
CPU/adapter/model manifests and all 62 saved blobs, excluding archive creation
time. Median wall time falls from 5.423 to 4.335 seconds at unchanged guest work
and virtual time. The linked evidence describes the fixed 400-epoch endpoint
and its limits.

The separate external slot3 test passes its four-direction headless replay:
Right, Down, Left and Up each reach the original press/release router, retain
the main menu and produce changed LCD output. Its first launch rejected a
profile that omitted the captured Fast NOR off setting; the explicit
`"fast_nor": false` profile passes. This configuration rejection occurs before
guest execution and remains in the initial report.

The release package was rebuilt and installed with both staged and installed
runtime self-tests passing. Its queued25 companion is present, and the
source slot3 archive retains its original SHA-256 after installation.

An earlier broader parallel selection was interrupted and supplies no complete
suite result. Its partial log is retained separately. The full-device suite
was not run for this batch. Reports and complete comparison archives remain
ignored under `artifacts/devices/alcatel-ot756/menu-navigation-20270101/`.

## Native instruction and rendering follow-up

The [follow-up slot3 comparison](performance.md#native-instruction-and-rendering-follow-up-1-january-2027)
uses the subsequently supplied archive with SHA-256 `2d36a47e…`, separately
from the earlier slot3. Six alternating baseline/fixed replays preserve full
CPU/adapter/model state and all 62 saved blobs. Fixed-work median wall time
falls from 3.497 to 2.207 seconds; the median time to 20,480 new pixels falls
from 1.559 to 1.136 seconds at the same guest boundary.

Completed focused selections pass **183**, **189** and **248** cases, with
**534 distinct passing checks**, zero failures and zero skips. Coverage includes
native instruction-ring wrap and budget boundaries, immediate publication to
later Python observers, callback stops and IRQ changes, ARM/Thumb history,
live CP14 recognition, custom-method and missing-helper fallback, complete
save/load/resume, original native LCD calibration/blits, packed samples,
transparency, projection and LCD archives. Shared coverage includes CoreMachine,
callback barriers, direct host MMIO, architectural store widths and mutated
fragment transactions. Polling checks cover Source0, Source1 and free-counter
delays. The final headless slot3 replay verifies Right, Down, Left and Up.

An early 60-case invocation completed its assertions but failed during pytest
session cleanup on an inaccessible pre-existing temporary-directory junction.
Its log and XML remain separate. Subsequent completed selections use fresh
explicit `--basetemp` directories and repeat those cases successfully.
The full-device suite was not run for this batch.

The release package was rebuilt and installed, with both staged and installed
runtime self-tests passing. The user save slots and phone storage are retained.
Ignored inputs, states, profiles, XML and build logs are under
`artifacts/devices/alcatel-ot756/menu-instruction-render-20270101/`.

## Timer and validation follow-up

The [timer follow-up](performance.md#timer-and-validation-follow-up-1-january-2027)
uses the same frozen `2d36a47e…` slot3 and its explicit Fast NOR off profile.
The new differential selection passes **84 cases**, including both frame
grids, each retired-record/program scalar, full journal ordering, mixed flat
and nested geometry, original mailbox TX/RX retirements, arbitrary-integer
fallback, unavailable helpers, invalid-grid diagnostic order and custom
methods/accessors. Enabled and
disabled native paths preserve the original Python diagnostics and protected
state. A separate boundary probe compares **560** scalar mutations against
the original Python path, with identical outcomes.

The headless saved-menu replay passes all four directions: original press and
release delivery, continued main-menu ownership and changed LCD output. A
separate diagnostic replay accepts all **868 deadline**, **449 Source0** and
**7,619 word scans**, with no declines; these counts include restore/export
validation and are not independent timing measurements.

Completed selections and corrected reruns establish **1,390 distinct passing
checks**, with no unresolved failures or skips. The broad retained selection
initially reports 1,266 passes and six failures. Those six, plus two deadline
lease cases found in the initial focused run, also fail on unchanged
`8f6cd07b`: their assertions require Python tuple identity from a native bus
transport that projects a fresh tuple. The corrected assertions preserve the
exact device owner, scalar types and bounds, protected state and opaque
foreign-object identity. All 11 affected lease cases pass their final rerun.
The first focused run also exposes an inconsistent corrected-grid test input;
converting its clock-frame bound repairs that fixture. Initial failures,
baseline reproductions and completed reruns remain separate artifacts.

The six alternating slot3 endpoints have equal complete manifests and all
62 blob contents. The full-device suite was not run for this batch.

The release package is rebuilt and installed, with staged and installed
runtime self-tests passing and all three optional scanner exports present.
The installed source slot3 retains its frozen SHA-256. Inputs, captures,
complete states, test XML, boundary results and build logs remain ignored
under `artifacts/devices/alcatel-ot756/menu-timer-validation-20270101/`.

## Boot checkpoint and redraw follow-up

The [slot4 measurements](performance.md#boot-checkpoint-and-redraw-follow-up-1-january-2027)
freeze the early-boot archive `6ea4b3c2…` and derive Home and the 12-icon
Directory menu through ordinary native execution and physical contacts.
The final retry's twelve endpoints preserve identical complete manifests,
excluding creation time, all **62 blobs**, work counters, key routes and
durable NOR bytes. Both exploratory boot pairs also retain that equality;
their timing results disagree and do not establish a boot speedup.

Completed selections and reruns establish **515 distinct passing checks**,
with no unresolved failures or skips. Coverage includes live namespace
add/remove/rebind/order changes, foreign metaclasses and equality callbacks,
reference release, malformed expected grammar, missing-helper fallback,
current mapping mutations, custom-accessor read order, native instruction
history, original LCD transfers and projection, NOR poll modes/owners,
durable compression/serialization/partial-write/flush/fsync/replace failures,
atomic retry, card/SIM protocols and their archives.

The initial broader run passes 328 cases and fails the optional menu display
check at its fixed 1,000-epoch window. The unchanged baseline reproduces it:
Left reaches its real press/release router, but its redraw arrives between
1,000 and 2,000 epochs. The headless check now accepts an explicit
`OT756_MENU_QUANTA_PER_KEY` budget, retaining its 1,000 default. Both baseline
and candidate pass all four directions with 2,000 epochs per key for this
boot-derived input. Initial failures and successful reruns are retained
separately. No emulator clock or guest work allowance changes.

Broader native-publication and batched-context prototypes were slower or
inconclusive in direct comparisons and were discarded. The full-device suite
was not run. Inputs, lineage, profiles, retry archives, XML and build records
remain ignored under `artifacts/devices/alcatel-ot756/slot4-redraw-20270101/`.

## Verified coverage

| Area | Representative check |
| --- | --- |
| Native firmware execution | The original receive IRQ interrupts native base-zero bootstrap allocation. [UART test](../../../tests/test_ot756_uart.py) |
| Boot and saved state | Home notices require the native initializer, its return, and a committed foreground owner. Archive checks exercise policy identity, validation before adoption, and supported historical layouts. [Boot progress tests](../../../tests/test_ot756_boot_progress.py) · [UART clock state tests](../../../tests/test_ot756_uart_clock_archive.py) |
| Input and transfer | The URL editor wake checks require the original NOR read-return context and blocked GUI ownership. File-menu and transfer-session tests verify native ownership boundaries and host action delivery. [Text wake](../../../tests/test_ot756_text_wake.py) · [File menu](../../../tests/test_ot756_file_push_menu.py) · [Transfer session](../../../tests/test_ot756_file_push_session.py) |
| Offline export | FFmpeg chapter escaping, inter-track gaps and a lossless PCM round trip passed. [Sound anthology test](../../../tests/test_ot756_sound_anthology.py) |

These checks combine firmware-backed execution and controlled fixtures. Native
screen, playback and peripheral acceptance are documented by route.
[Compatibility results](OT756_STATUS.md)

## Running the device tests

Supply the supported external image and keep firmware, generated helpers and
test output outside commits. Set `OT756_FFMPEG` to the external `ffmpeg.exe`
with `ffprobe.exe` available beside it for offline media coverage.

```powershell
$env:OT756_FIRMWARE='C:\firmware\ot756-full.bin'
$env:SDL_VIDEODRIVER='dummy'
$env:SDL_AUDIODRIVER='dummy'
.\.venv\Scripts\python.exe -m pytest tests -o 'python_files=test_ot756*.py' -p no:faulthandler
```

The full repository command also runs shared tests outside the device-specific
file pattern. [Project validation instructions](../../../README.md#build-and-validate)
