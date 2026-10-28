# OT-756 validation closure, 2026-10-24

This records the requested end-of-session checks. Native execution, controlled
fixtures and repository regression results have separate scopes. Subsystem coverage remains explicitly scoped; repository tests alone do not
complete native application or lifecycle acceptance.

## Changes and runtime policy

Commit `255646a` recognizes the original scheduler interval in which the
current task pointer has changed but SP still belongs to the outgoing task.
It retains the bounded native frame, instruction, register, stack and gate
checks; [the instruction and focused-test evidence](source1-switch-stack.md)
records both the original failure and repair. No guest register, task, timer,
GUI state or storage result is supplied by this correction.

The final packaging change includes the existing OT-756 Change language guide
in wheels. Device-definition descriptions now reflect the accepted native
Home, number/SMS/browser URL input, practical first-level Gulo's Tale route
and virtual outgoing SOS/Hands-Free controls. These descriptions enable no
new hardware behavior. Unrelated pre-existing OT-715/shared changes remain
uncommitted; the suite and packages record the actual working-tree identity.

Memory backing, original reset/scatterload and guarded virtual remap are
unchanged. IRQ causes and native vectors remain device-owned. The selected
0773 LCD transport executes original pixel traffic with virtual logical panel
projection. Host keys operate contacts and native scanning/routing. Completed
NOR deltas remain separate from save-state RAM; physical capacities, clock
calibration and optical/radio/audio hardware fidelity remain unproved.

## Requested native checks

**PASS — scoped native Infrared control:** native232 closes the driver after
the authorized one-request duration255→1 shortcut and original conversion217.
Physical234/236 navigation reopens it; the final no-input continuation books
the untouched255 request as timer0B02/55,251 ticks and remains enabled for500
further canonical opportunities, STOPPED0/errors[]. See [Infrared](infrared.md)
for the original failed/budgeted legs, full audit and independent proof.
Normal-duration expiry and optical transfer remain unclaimed.

**PASS — M7 under the selected virtual-board policies:** independent cold187R5
starts with original reset, the original external image, native225's completed
NOR deltas and a pristine inserted test SIM. It adopts no archive, CPU, RAM or
prior card state. Original getters return6073=5 atQ34804 and602F=1 atQ74090,
with no preceding same-selector setter. Native Home returns normally, writes
new LCD pixels and remains coherent for10000 further opportunities. The actual
capture shows English Capture/Message softkeys. Final status STOPPED0/errors[],
130836 ordinary opportunities/Q130828,35,067,038 instruction entries/5217 IRQs.
The source NOR SHA256 is
`c6a33587746a135a0b1847d4ba10aa7abc52cc16f0eebb697bda1a475d504d07`;
[settings persistence](settings-evidence.md) retains the native write/retirement
and cold readback joins, earlier failed attempts and image/profile identities.

## Full repository gate

The requested gate configures all three external images through
`W5200_FIRMWARE`, `OT715_FIRMWARE` and `OT756_FIRMWARE`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile --junitxml=artifacts/shared/ot756-port/ot756-finishline-full-20261024-001.xml -q
```

The ignored wrapper retains the exact command, image hashes/sizes, revision,
dirty tree, source/test/configuration fingerprint, native library hashes,
JUnit/log hashes and before/after tree comparison. The run closes **FAIL**:
15,797 passed,58 failed,34 skipped,0 errors,15,889 cases in5100.08hostseconds.
Source fingerprint is unchanged at
`75747aa3316af22b802dd7b783febcda52e1499514d44c3d00e962b3001767e2`.
Report SHA256 `b739e6aa59bd4b0a99a3228bbf1d2e80b218ed6a3dc0b6c327627c4ed7d84e83`.
All three external firmware variables are configured. Skips comprise23 optional
native exports,8 Windows symlink-privilege cases and3 collection skips.

The [2026-10-25 focused repairs](regression-repairs-2026-10-25.md) preserve this
failed gate, classify each affected group and record repaired checks. A new
full regression is deferred at the user's request; no clean full-suite result
is claimed for the later implementation.

## Historical package builds

Debug and release builds pass their ordinary firmware-free runtime self-tests;
the wheel contains the OT-756 language guide. Their application fingerprint is
`75747aa3…`; subsequent implementation changes require a new build before these
packages can represent the current source. Installed user distributions were
not replaced. The ignored build manifest is
`artifacts/shared/finishline-packages-20261024/build-manifest.json`, SHA256
`38661c89ee780aaeee294f04f9d9b55cc75afeff808552e4f9cadf0b48f4f185`.
These build results establish packaging, not a native handset milestone.

## Reproduction

HLE uses the supported defaults; a test SIM is opt-in:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --sim --output artifacts/devices/alcatel-ot756/interactive
```

Omit `--sim` for the no-SIM route. Use a separate output directory for a
cold persistence check: copy only the completed `ot756.nv`, select it with
`--nvram`, keep the same image/profile and do not load a save state or use
`--fresh-nvram`. Observe the native saved setting after boot. The detailed
settings evidence records the exact source NOR identity and readback criteria.

Full-device gaps remain documented in [status](OT756_STATUS.md): unassisted/later
game levels and clean return, ordinary power-key shutdown/windowed lifecycle,
native HTML-worker text input, native AT, sound, optical IrDA and cellular
connection are not supplied by these checks.
