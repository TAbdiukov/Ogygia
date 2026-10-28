# Debug and Release package rebuild, 28 October 2026

The later [shutdown repair refresh](../devices/alcatel-ot715/shutdown-regression-2026-10-28.md#package-refresh)
supersedes these executable hashes for the current installations. This record
retains the earlier scalar-lookup package checks and their original scope.

Both packages were rebuilt and installed after the OT-715 scalar-rule lookup
change `d99365e` and its validation record `20c3d01`. The build-guide correction
`e6b1779` documents the compiler selection used here. Production Python/C source
has no additional changes from the accepted optimization.

The normal CPU helper rebuilt successfully with the existing Zig 0.14.1
compiler. Its SHA256 is
`9eefcd419bd9f3767ca6a55c66f343bb5bb8aeab77d0b78725b61f6e1c70a61c`,
matching the helper used in the [scalar validation](../devices/alcatel-ot715/scalar-rule-learning-performance.md).
The earlier DLL-in-use restriction no longer blocked the normal build. VOX,
LCD and OT-756 clock-history helpers reused their verified current builds.
No compiler was downloaded, and no external firmware/reference C was compiled.

Both normal commands completed without self-test deferral:

```powershell
.\scripts\build.ps1 debug -Zig C:\Projects\w5200emu\.venv\Lib\site-packages\ziglang\zig.exe
.\scripts\build.ps1 release -Zig C:\Projects\w5200emu\.venv\Lib\site-packages\ziglang\zig.exe
```

| Package | Installed executable SHA256 | Runtime self-tests |
| --- | --- | --- |
| Debug | `eb9353ddfced8a1706f8b04e248c17acb32b4aefa0243720b68c71c954309b8a` | Staged and installed passed |
| Release | `f54cb40777475517fa863190fc33ebef2209ac9dadfc8ad0f4ca5d1610a15664` | Staged and installed passed |

The installations are `dist/w5200emu-debug` and `dist/w5200emu-release`.
`build/package-staging/latest-debug.json` and `latest-release.json` identify the
matching clean stages, work directories and installations. Packaging merges
generated files and preserves unrelated installed files. Build output and
runtime data remain excluded from Git.

## Packaged firmware checks

All six fresh installed-executable checks pass, using separate output/NVRAM
directories and external original images. Headless deterministic execution
disables host playback; these checks do not measure live audio continuity.

| Device | Debug and Release result | Scope |
| --- | --- | --- |
| LG W5200 | Each completes 400 quanta, all recorded native frame/key milestones pass, both key callbacks complete and no callback remains active | Bounded original-firmware interactive route; expected budget exit 2 |
| Alcatel OT-715 | Each stops at `MILESTONE_FIRST_FRAMEBUFFER_WRITE`, exit 0 | Original first framebuffer write; does not establish Home or visible-screen correctness |
| Alcatel OT-756 | Each completes its two-quantum smoke budget, exit 2 | Reset/early runtime packaging only; does not establish kernel/Home stability |

The firmware SHA256 values are:

- LG: `a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
- OT-715: `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
- OT-756: `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

Both LG runs also produce the same final raw-frame SHA256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.

## Independent package-content audit

The completed audit verifies each clean stage and installed counterpart:

- All **280 project modules** and the launcher match current compiled source,
  using optimization 0 for Debug and 2 for Release. No project source module is
  omitted. This includes the scalar lookup's Python binding and all consumers.
- All four native helpers match their current source/build/output provenance.
  Each packaged CPU helper exposes the new scalar lookup; seven read-only
  first-match/miss/bounds cases pass per package using the actual DLL through
  host `PyDLL`. Those checks execute separately from the frozen CLI self-tests.
- All **429 current support files** match the source tree, including refreshed
  validation notes. Every one of the **1,116 generated staged files** matches
  its installed counterpart. Launcher hashes match compatibility metadata.
- The Release installation retains all **10,179 captured installed-only files**
  with their original lengths/hashes. Debug's capture occurred after its build
  and contained zero extra files; it is not a before/after preservation proof.
- Clean stages contain no detected firmware/reference inputs, NVRAM, saved
  states or runtime captures. Names and same-size content hashes are checked
  against external `C:/firmware` inputs, and matching build TOCs contain none
  of those input names. Installed-only historical/user files are preserved;
  the clean stages are the separately audited deliverables.

The content audit is repeated after synchronizing the final documentation;
no executable source or binary changes during that documentation refresh.

Build logs, exact smoke commands/results and isolated captures remain ignored
under `artifacts/devices/alcatel-ot715/optimization-package-rebuild-20261028/`.
They include `debug-build.log`, `release-build.log`, `run_smokes.py`,
`debug-smokes.json`, `release-smokes.json` and `existing-installed-only.json`.
`audit_packages.py` and `package-audit-001.json`/`package-audit-002.json` retain
the independent checks and their final support-file synchronization result.
These package checks supplement the optimization's source/firmware regression
record; no complete repository regression was repeated for this rebuild.
