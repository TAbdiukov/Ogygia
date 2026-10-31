# Standalone OT-208 checkpoint builds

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

Reproduce with `scripts/build_ot208.ps1 -Mode both -Firmware EXTERNAL_IMAGE`.
The script prints the retained package directories and captures the current
source hashes again; it does not silently identify a diagnostic as successful boot.
