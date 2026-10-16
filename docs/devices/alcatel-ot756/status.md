# OT-756 implementation status

Work began on repository revision `d47f8bcabc907cbc7979b4246a08b8c7fc79578a`.
The OT-715 `c37d8b3` reference is historical and was not used to replace the
current code. No supplied binary, C, bulk excerpts, private resources, runtime
captures or saved phone data belong in commits.

## Milestones

| Gate | Status | Evidence and limit |
| --- | --- | --- |
| M0 | PASS | Repository/input audit, exact-image explicit registration, independent parser/profile/state identity and repeatable diagnostics. |
| M1 | PASS with virtual policy | Original reset from PC zero through all four copies/five clears; native stack setup and kernel entry. Physical reset remap remains virtual. |
| M2 | IN PROGRESS / BLOCKED | Guarded virtual memory-import HLE passes the missing-library calls. Original resource `1A` open/get/close and startup-contact admission execute natively. Powered startup currently stops on an unmodeled halfword read of `0x0600D800` at `0x03B706F8`. Physical library backing remains UNKNOWN. |
| M3 | NOT PASSED | Counted gate/IRQ endpoint fixtures; native scheduling/timer wakeup not yet validated. |
| G1 | NOT PASSED | Foundation acceptance remains blocked at M2/M3; the partial tree's full regression results are recorded separately below. |
| M4–M6 / G2 | NOT_RUN | Native Home, LCD, interactive menus and gameplay are not supported. |
| M7 | NOT_RUN | Selected software family/volume and durable NOR primitives implemented; native settings commits and independent cold-reader proof unresolved. |
| M8 | PARTIAL | Version-2 diagnostic state covers pending NOR/serial/power, contacts and stored configuration; reset retains committed deltas. Native no-admitted-source cold OFF passes. Active UI and ordinary power-key shutdown remain unverified. |
| M9 | SCOPED OUT | SIM/audio/AT/typing/radio remain unavailable. |
| M10 / G3 | PARTIAL / NOT_RUN | Foundation wheel/debug-package checks are historical. Current HLE packaging is recorded below; complete handset acceptance and G3 have not passed. |

## Guarded-HLE checkpoint

The main focused executable/test checkpoint fingerprint is
`a8a66d869d158cc434530e4e34153f3a67b270febead159bf7f333e6f85d6168`.
Documentation revisions are recorded separately in the ignored checkpoint manifest.
The following focused command configured all three available external images:

```powershell
$taskTests=(Get-ChildItem tests/test_ot756_*.py -File).FullName
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler @taskTests tests/test_device_definitions.py tests/test_memory_alias.py tests/test_machine_selection.py tests/test_savestates.py::test_json_arm_context_preserves_all_banks_and_real_exception_return tests/test_savestates.py::test_external_firmware_restore_and_identical_native_continuation --junitxml=artifacts/shared/ot756-port/hle-checkpoint-focused.xml
```

Result: **673 passed, 2 skipped**, 128.63 seconds. The 539 OT-756 cases
contributed 537 passes and two Windows symlink-privilege skips. The selected
shared/existing-device checks contributed 136 passes, including actual LG and
OT-715 save/load continuation. This was a focused checkpoint, **not a full suite**.
No full rerun was performed, following the operator's instruction. G1/G2/G3
remain unpassed; this result does not establish absence of all regressions.

Read-only review then found that constructing a reset/restored machine dropped
the live host `stop_at` setting. Both construction paths now retain it; a state
load uses the active session's boundary, not a boundary from the archived session.
Two original-reset regression cases exercise those behaviors without changing
the retired machine or NOR. The repair command, with `OT756_FIRMWARE` configured,
was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/stop-boundary-repair/focused.xml
```

Result: **56 passed**, 73.60 seconds. The repaired executable/test fingerprint is
`c4635fc38919e40c7fc8f2d3c25b88dbe154e228c68dab9c7e829ee2f7775993`.
The 673/2 result above predates these two construction arguments and two new
tests; it is not reported as a second completed run on the repaired tree.

The original-reset boundary checks were:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario startup-admission --config artifacts/devices/alcatel-ot756/phone-startup-inputs.json --output artifacts/devices/alcatel-ot756/hle-checkpoint-admission --max-quanta 10000
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario cold-off --output artifacts/devices/alcatel-ot756/hle-checkpoint-cold-off --max-quanta 10000
```

Both are **PASS**, exit zero at their named boundary. The first profile selects
source latch `16`, holds matrix contact `(sense=4, drive=2)`, and advances 32
virtual raw ticks per returned CPU opportunity. It reaches native
`STARTUP_ADMISSION`; the observer then releases the contact. The default cold
source-zero profile reaches `POWER_OFF` through original delay/poll/OFF
instructions. Neither boundary passes Home, scheduler dispatch or ordinary
power-key behavior. See [startup input evidence](startup-inputs.md).

Continuation under the powered profile in `hle-pwm-resume/` executes eight
guarded fills (328 bytes), six native serial transmissions (13 bytes), native
resource startup and stored PWM configuration. It stops strictly on
`LDRH [0x0600D800]`, PC `0x03B706F8`, LR `0x03B706F7`, SP `0x2A24`,
CPSR `0x33`, after 1,441,000 requested instructions and 1,431,940 observed
instruction entries. These are not completed-instruction or clock measurements.
The current M2 stop is preserved rather than supplied a whole-aperture zero.

Equal-prefix held/released-contact runs have identical banked CPU, mutable RAM,
board time and instruction-prefix hashes before the first native sense read.
The contact alone changes the returned active-low bit: held reaches admission
after all eight resamples; released follows native cold OFF. Native resource
`1A` is opened, queried and closed with its real descriptor/refcount; native
length API execution was not observed. These are narrower native observations,
not full resource or keypad/menu acceptance.

The first HLE checkpoint wheel was built with `pip wheel --no-deps --no-build-isolation
--no-index`, installed into a separate ignored prefix, and run outside the
checkout with Python isolated mode. All 91 loaded project modules came from
that prefix; all 185 project Python files and six data files matched the wheel
and source, including all 16 OT-756 modules. Original reset reached
`STARTUP_ADMISSION`, exit zero, with the explicit powered profile and no saved
NOR. The wheel/member-content audit found no supplied firmware/C, private
inputs, dumps, states or credentials. Its SHA-256 is
`ad4fbfb877b3ffe65ffc27b7645e72c6a065e1f375e20966bec06ca22e296411`.
Reports are in `artifacts/shared/ot756-port/wheel-admission-checkpoint/`.
This validates the installed diagnostic route only. A current frozen-executable
build and full suite are **NOT_RUN**.

After the `stop_at` repair, a fresh wheel and isolated installation repeated
the same original-reset admission route successfully. Its 197 members,
185 project modules and six data files passed the same byte/privacy audits;
all 91 loaded project modules came from the installed prefix. This repaired
wheel SHA-256 is
`a39d55f6267241b1ac17f2ae6ba87461efc0c23f725eb0aee20ceec3c62e0f5d`.
Its focused-test, package and native-run manifests remain in
`artifacts/shared/ot756-port/stop-boundary-repair/`, separately from the earlier
`a8a66d…` wheel. No full suite or frozen-executable build was added.

## Historical foundation validation

The results below precede the guarded-HLE checkpoint. Their source fingerprints
and package hashes describe those older trees, not the current HLE implementation.

The initial targeted baseline command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_firmware_formats.py tests/test_cpu_model.py tests/test_core_machine.py tests/test_memory_alias.py
```

Result: 109 passed, 13 skipped. Shared modules were unchanged; this was not a
full-suite baseline. Optional native hook coverage was unavailable and the older
device images were not configured for this initial check. Later inspection of
`C:\firmware` found the supplied LG/OT-715 files; their hashes were checked and
the final full regression command configures both, alongside OT-756.

Original reset/native-run evidence lives in ignored model folders; manifests
include tree fingerprint, firmware identity, policy, storage, requested work,
observed milestones, exit status and bounded instruction/MMIO history.
Instruction entries are pre-instruction observations; completed-work and
physical board time remain unmeasured and are never equated to those counts.
The explicit virtual epoch advances the free counter and pending NOR by the
profile's raw ticks per returned CPU opportunity, independently of status reads.
Bank timer IRQs and idle fast-forward are not implemented.

Final-source native acceptance commands (the external image is selected through
`OT756_FIRMWARE`) were:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario reset --output artifacts/devices/alcatel-ot756/acceptance-reset --max-quanta 10000
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario cold-home --output artifacts/devices/alcatel-ot756/acceptance-cold-home --max-quanta 10000
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/acceptance-budget --max-quanta 1
```

Results: reset **PASS**, scoped to M1 relocation (exit 0); cold-home **FAIL**
at M2's native `0x0400EC10` fetch after kernel entry (exit 1); one-quantum run
**BUDGET_EXHAUSTED** (exit 2). Their manifests identify the tested code/policy
and fresh storage separately. Budget exhaustion is not a boot pass.

The first OT-756-focused batch ran the six `tests/test_ot756_*.py` files with
`OT756_FIRMWARE` configured: **163 passed, 2 skipped**, in 27.81 seconds.
The two skips require Windows file/directory symlink-creation privileges.
A passed isolated resource fixture is not a reset-to-resource-manager or
reset-to-Home pass.
The later completed serial full run includes all final OT-756 cases:
**174 passed, 2 skipped**. The subsequent repair changes only an OT-715 fixture.

The first full repository attempt, with only OT-756 configured and no native
helper built, produced **35 failed, 3,826 passed, 5,157 skipped** in 127.24 seconds.
All failures were existing counter/repeated-store tests requesting a missing
native helper. The development environment was repaired using pinned
`ziglang==0.14.1` in the ignored virtual environment. The original build scripts
compiled the unchanged helper and VOX decoder. The two failing files then ran
**39 passed** in 5.61 seconds; no source or expectation was changed to bypass them.
A subsequent all-image attempt was **STOPPED** near its beginning after review
found that the milestone tool used argument-error exit 2 for a protected-output
alias. That semantic diagnostic now exits 1, preserving exit 2 for exhausted work;
its targeted regression case passed. The full command was restarted after that
repair batch, rather than treating a run collected before the fix as final.
That all-image run was also **STOPPED**, at 22%, when read-only review reproduced
a lifecycle bug: resetting a state-rewound session reloaded newer disk NOR.
The repair retains the live committed sectors, cancels pending work and resets
locks without writing the delta file. The same review found that malformed
saved board configuration could authorize an unsupported register read; bounded
board/history/core-counter validation now rejects it before active replacement.

The affected repair command, with `OT756_FIRMWARE` configured, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_machine.py tests/test_ot756_flash.py
```

Result: **54 passed**, in 36.42 seconds. This includes writable/read-only
state-rewind/reset, pending-operation cancellation and seven malformed-state
rejections that retain the active CPU/NOR.

The subsequent all-image serial full command completed with **1 failed,
8,994 passed, 34 skipped**, in 3,006.11 seconds. Its collected source tree was
`583267e5222e539fedde7ab752d7bda3a805085e46e976e3e2e3d5476fb45822`.
The sole failure was the existing OT-715 signed VOX parameter fixture: its
mock stream omitted the idle prestart-cleanup state inspected by the existing
guard. The exact case also failed in a separate unchanged `d47f8bc` source
export with the same image/libraries. This establishes a pre-existing fixture
defect, rather than an OT-756 or native-compiler regression.

The fixture now calls the real production prestart initializer, with its
machine bound, to construct empty ownership state. Native publication assertions
and production guards remain unchanged; no case was skipped or weakened.
The affected command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_vox_factory_resources.py tests/test_ot715_vox_clock.py
```

Result: **167 passed**, in 23.60 seconds. Proof, failed results and repair
metadata remain under `artifacts/shared/ot756-port/vox-regression-diagnosis/`.
The attempted whole-suite rerun used four workers on the eight-logical-CPU host,
with every collected case and all three external firmware inputs configured:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile --junitxml=artifacts/shared/ot756-port/foundation-regression-accepted/pytest.xml
```

`pytest-xdist==3.8.0` and `execnet==2.1.2` are development-only tools in the
ignored virtual environment, with installation metadata retained locally;
they add no runtime or package dependency. The operator explicitly requested
no full rerun; the controller and all verified workers were stopped at about
28%, and the run is **STOPPED**, not PASS or a completed failure result.
No further full rerun was performed. The final repaired tree therefore has
the focused verification above and **no completed full-suite result**.
Its 9,026 collected test IDs match the preceding serial run exactly; collection
membership does not establish execution coverage.

The completed serial run's 34 skips comprise three optional NumPy-dependent
acoustic-analysis modules, 23 native-only export cases under the Python backend,
and eight Windows symlink-privilege cases (including two OT-756 cases). None is
a firmware-input skip: all three external images were configured. Unexecuted
optional analysis and skipped scenarios remain unverified. Full results and
stop records are retained under `artifacts/shared/ot756-port/`.
A repository regression pass would not pass blocked M2/M3 or G1.

Native observer source SHA-256:
`33c427756e2ab8858e297d831af494de272a39130620e706f9829c9f46fbfc44`.
Built observer DLL SHA-256:
`df95808228fff6067f662139e14d724cfa2b14890b3f53f19c92d15a4738875a`.
The toolchain, build output and package reports remain ignored under
`artifacts/shared/ot756-toolchain/` and `build/`.

The isolated installed-wheel smoke reached `KERNEL_ENTRY` with the original
external image and exited zero at that requested stop. The wheel contained the
OT-756 modules/contract and no firmware, reference inputs, saved NOR or states.
Its runtime used installed package metadata without Git/source-tree dependency.
This does not establish window, gameplay, persistence or complete packaging
acceptance for a finished phone.

The normal `scripts/build.ps1 debug -NoInstall` build also passed, including its
frozen runtime self-test (1.2 million CPU self-test instructions and the existing
160-sample VOX check). The packaged executable's original-reset run reached
`KERNEL_ENTRY` and exited zero at that requested stop. A 983-file content audit
found no supplied firmware/C/scanner/handoff, phone state, runtime captures or
development compiler. This is a debug diagnostic package; a release build and
complete phone-feature acceptance remain NOT_RUN.

Both wheel and debug-package checks were repeated after the lifecycle repair
on source fingerprint `583267e5222e539fedde7ab752d7bda3a805085e46e976e3e2e3d5476fb45822`.
The later VOX fixture-only repair changes no production/runtime file, so those
package results retain their runtime scope. The wheel SHA-256 is
`7318ba4cb0057a6416fb0fa138c6a288562f8040b4950b72f4e051a5ac238595`;
the debug executable SHA-256 is
`43691a65201dca3c9fd207ad031d26f9b25dd3ff99b25b9917055955a66ba9e7`.
Reports are under `artifacts/shared/ot756-port/lifecycle-freeze-package/`;
model run manifests remain under the OT-756 artifact directory.

The tested source fingerprint for the final repair batch is
`22b667ca086aaddf811745e7273b5ce764b3916ded8df58da96b7e1a059a1bba`.
It covers Python, JSON, PowerShell and project configuration in the source/test
tree; native component hashes are recorded separately above and in the ignored
gate manifest. Documentation changes do not change that executable fingerprint.

## Memory and virtual policy decisions

| Half-open runtime range | Backing and permissions | Lifetime / evidence |
| --- | --- | --- |
| `[0,0x1000)` initially | RX alias of hash-checked raw `[0xC00000,0xC01000)` | Virtual reset window until exact original scatter-store replay |
| `[0,0x60000)` after remap | Independent RWX low RAM | Native vectors, code, stacks and observed heap clear; chip capacity UNKNOWN |
| `[0x03000000,0x033CEBB8)` | Independent RWX runtime RAM | Binary/native copy/clear extents; exact end guarded, physical capacity UNKNOWN |
| `[0x03800000,0x04000000)` | RX original upper image half | Verified original code/resource addresses; protected from guest mutation |
| `[0x02800000,0x03000000)` | Bus-owned lower NOR array/status | Original lower-image bytes; only descriptor-selected volume can mutate |
| `[0x02800000,0x02EC0000)` | 54 sectors, 128 KiB each | Selected software volume, not proof of whole chip geometry; protected remainder |
| `0x0400xxxx` imports | Physical backing UNKNOWN | Three exact copied Thumb veneers have guarded virtual memory contracts; no physical alias or imported code is installed |

Virtual policies are explicit: ARM SVC reset with IRQ/FIQ masked, fresh zeroed
RAM, cold cause bit zero set, startup source latch zero, counted gate initial
depth zero with post-increment acquire return, and one raw free-counter/NOR tick
per returned CPU opportunity. NOR's 3/20-tick program/erase delays, instantaneous
unlock configuration and reset cancellation are virtual. None establishes
factory clock rates, electrical reset values or physical remap control.
Banked stacks are installed by original instructions. IRQ exceptions use native
vectors; no host handler invocation or scheduler replacement is installed.

LCD output and interactive host input remain unavailable. Binary evidence establishes
128×160 software geometry, original parameter records, halfword control/pixel
accesses, 32-bit bulk transfers and the startup contact table; it does not establish controller selection, pixel
wrapping/color order, a framebuffer or physical key labels. A polling-only
contact matrix and native startup admission/release are separately validated.
The selected revision ID, preserved clock/PWM fields, serial token completion
and cold-OFF preparation delay are explicit virtual policies; see
[board/serial evidence](serial-evidence.md) and [memory imports](rom-library.md).

## Decisions and open limits

The native ROM resource `0xA6` contains a valid GulosTale 1.7.0 JAD/JAR,
including executable MIDlet entry, timed frame/render loop, press/release and
cleanup bytecodes. This is **CONFIRMED — BINARY** title identification;
VM startup, gameplay, animation and clean menu return remain **NOT_RUN**.
See [game evidence](games-evidence.md) for exact package/class identities and
instruction references. User-storage game bytes are not treated as bundled ROM.

The image is raw, with no container-relative payload offset. Its C SHA-256 is
`699666e3087874f0f315ab55db82328980b7d5b1ece7702b9a1fa06e57d3a01b`,
matching the supplied report; this is separate from the binary identity.
The reviewed scanner SHA-256 is
`8b182c03c95964a9b52c1315853ee42b90ca4ba1d424c0a8b341d57d0bb69f0f`.
The scanner was used only as a candidate generator; its actual `--load-base`
argument annotates a flat view and does not establish hardware mapping.

No global `0x2D000000` alias is installed. The decompiler/supplied ROM view at
`0x30000000` is recorded by the parser but is not mapped as physical mirroring.
Native literal/branch relationships establish the bounded executable/resource
window and separate calibration-record window described in reset evidence.
Mutable scatterload RAM has independent backing. Ordinary guest writes cannot
change executable NOR or calibration records.

Factory fields are present. No synthetic factory data, manufactured resource
handles, GUI replacement, scheduler HLE or task/GUI function replacement exists.
NOR program/erase is restricted to the binary-derived software volume and
owned commands; code/metadata remain protected. Manufacturer/CFI identity remains
unresolved. LCD dialect, wrapping/color order and physical key labels remain
unresolved despite binary-confirmed port widths and contact table data.
