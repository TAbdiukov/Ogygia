# Standalone OT-208 checkpoint builds

Current standalone and shared Windows packages include the ALNL1 profile and
the 7z reader. Supply the external folder or original archive as the runtime
firmware argument. `scripts/build_ot208.ps1 -Firmware` accepts either form
for its smoke check and compares the resulting firmware identity with the
unchanged external inputs. Both builders accept `-Python PATH` for an existing
development environment. [Input identity](unlocked-variant.md#run-and-input-identity)

## Accepted first-frame packages — sourcef6f7944

Debug and release packages were built from a clean, immutable detached
worktree at `f6f794422d079355f54d2498463d0218d1f2f48f`. Each passed help and
the original external-image first-frame run with exit0 at081A3010,128x128,
and the pinned raw/native/canvas hash from [frame evidence](first-frame.md).
Both manifests record `checkpoint_mixed=false` and246 hashed package files.

Retained stage names under `%LOCALAPPDATA%\w5200emu\ot208\packages`:

- `debug-33a2c581f0c74860b8a39937fd274036`
- `release-57ecdc0635644a2b82e82bfea4139137`

Each stage contains `dist/w5200emu-<mode>/w5200emu-<mode>.exe`, its adjacent
runtime dependencies, `build-manifest.json`, `build-report.md` and external
smoke evidence. Keep the executable with its distribution directory.

The source audit checked154 project modules, including transitive shared-device
imports: all came from the immutable build worktree, with no mutable-root source
imports. The selected native helper matches its package hash; pygame's default
font asset is included and has a valid font header. Firmware, reference C and
runtime captures are excluded from the distribution itself.

The actual release window was also opened with the original image, visually
reviewed showing the complete native logo and fitted keypad, then closed
normally with exit0. This accepts the startup display only. Full secure boot,
native key-to-UI transition and persistence remain unaccepted.

## 2026-11-01 diagnostic checkpoint

The independent `scripts/build_ot208.ps1` built debug and release Windows
packages in unique external directories. Their build manifests record source
revision `6851e6c`, the exact working-source hashes (including the then-current
timer work), and `checkpoint_mixed=false` across each packaging run. This is a
fixed checkpoint, not a compatibility claim for later source revisions.

Both generated launchers passed `--help` and executed the original external
image to PC `080FA1F6`, diagnostic read16 at `8021005C`. Exit 1 is the recorded
expected diagnostic; no full boot, GUI or input pass is claimed. The existing
repository launcher fix makes the newly generated unsigned executables usable
with Unicorn on Windows; installed user distributions are untouched.

Each manifest hashes 246 package files and verifies the included native helper.
No firmware image, reference C or runtime captures are packaged. Smoke traces
are stored outside each distribution. Existing packages are preserved; new
builds use unique stage names and do not delete a user-selected directory.

Reproduce a diagnostic checkpoint with `scripts/build_ot208.ps1 -Mode both -Firmware EXTERNAL_IMAGE`.
The script prints the retained package directories and captures the current
source hashes again; it does not silently identify a diagnostic as successful boot.

## First-frame verification

Use `-FirmwareStopAt first-frame` to require actual native first-frame exit0,
the milestone, a rendered PNG and complete RGB565 bytes. The script checks
raw file length against geometry and hashes against both native-source and
canvas metadata. Add `-ExpectedFrameSha256` with the accepted hash from
[first-frame evidence](first-frame.md) for a pinned reproduction.

The default firmware budget is1000quanta, enough for the recorded initial
panel delays. Help, native helper identity, source isolation/change detection
and package-file hashes remain independent checks. Firmware/C and smoke
captures remain outside the distribution. A first-frame pass still does not
claim complete boot or a native key event.
