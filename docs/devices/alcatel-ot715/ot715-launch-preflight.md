# Launch preflight with accumulated captures

The pause after `Detected Alcatel OT-715 firmware; using its device memory map`
occurs before guest reset. **CONFIRMED:** `_validate_paths()` repeatedly resolved
both protected and generated paths, then called `samefile()` for every old
capture. OT CLI imports already precede detection; default AT endpoints do no
network work. The repeated Windows filesystem calls dominated this pause.

On the existing installed output directory with27746 entries, a read-only
profile measured36.196 host seconds /36.031 process seconds. It made110982
`Path.resolve()` calls and221976 Windows `_getfinalpathname` calls. An isolated
bounded Release6b1084e run with the same historical capture names reached
detection at0.716 host seconds and its first bootstrap message at34.908:
34.192 seconds between them. The fixture contains empty capture placeholders
and a copied NOR file; it never writes the user's output or storage.

The OT-only preflight now caches each protected canonical path and file identity
once, enumerates captures with `scandir`, and resolves individual historical
captures only when they are symlinks or Windows reparse points. Real Windows
`stat` identities still detect hard links: cached `DirEntry.stat` file IDs can
be zero on Windows. Missing NVRAM, dangling aliases, normalized paths, fixed
output filenames and future numbered captures retain their protection. A
capture removed during enumeration is harmless and skipped. These checks remain
a preflight snapshot, with the same non-atomic filesystem-replacement limitation
as before.

The same profiled directory then took2.588 host /2.578 process seconds. With two
protected paths and no reparse-point captures, canonical resolution is bounded
to13 calls irrespective of capture count; file-identity checking still scales
with the directory. No captures are deleted and no firmware/NOR bytes change.
This removes host launch work; CPU allowance, peripheral time, startup audio
and original firmware instructions are unchanged.

The rebuilt Release repeated the isolated capture fixture three times:

| Run | Detection → first bootstrap, host seconds | Process launch → exit, host seconds |
| --- | ---: | ---: |
| Before, Release6b1084e | 34.192 | 35.241 |
| After1 | 2.164 | 2.996 |
| After2 | 2.332 | 3.228 |
| After3 | 2.489 | 3.570 |

The after median is2.332 seconds (93.2% less than the single before run).
Executable SHA256 is
`c8640a4ceaff4b80a9def8a6cff55958e6fec87ee4369c10f0ce1ac5146a4432`.
Each run uses the same27,737-entry isolated output, external image, copied
user NOR, SIM-present policy and one-quantum headless deterministic budget.
Exit2 is expected budget exhaustion; no full boot speed is inferred. Input
firmware and original user NOR hashes remain unchanged. Per-run JSON records
the executable and production-source hashes, firmware hash and arrival times.

Focused path/lifecycle checks pass55 tests, skip6 unavailable Windows symlink
creation cases and deselect110 unrelated cases. New coverage includes all four
protected input roles, hard links, missing-NVRAM aliases, output-directory aliases
and a capture-count-independent resolution bound. No broad suite is rerun for
this OT-local launch correction. The earlier6248-test full result predates it.

Reproducible read-only profile and bounded launcher measurements are under
`artifacts/devices/alcatel-ot715/launch-preflight-20261006/`, including
`profile_preflight.py`, `measure_launcher.py`, per-run JSON and profiles.
The measurement origin is host monotonic time immediately before process launch;
detection-to-bootstrap excludes executable loading/imports. Headless and windowed
launches share this preflight, but these measurements do not establish complete
interactive boot speed or a physical ARM clock.

Debug and Release were rebuilt and installed through `scripts/build.ps1`.
Both staged and installed runtime self-tests pass, and separate fresh-NOR
external-image package smokes reach `MILESTONE_OS_BOOTSTRAP` through original
reset/Thumb execution. Final compiled-source/support audits and build logs are
under `artifacts/shared/ot715-launch-sound-cable-publication-20261006/`.
