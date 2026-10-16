# Alcatel OT-756

## Status and scope

This is an **incomplete instruction-level bring-up**, not a playable phone port.
Original reset, scatterload/clear, banked stack initialization and entry to the
native kernel execute on the shared ARM/Thumb engine. Native Home, task dispatch,
LCD output, interactive input, games and settings persistence have not passed.
The supplied decompiler C is investigation evidence only; it is never compiled.
The original ROM contains the identified GulosTale MIDlet and executable frame,
input and cleanup callbacks; native VM/game execution remains NOT_RUN.

The supported external raw image is 16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Other images are rejected. Filenames and extensions do not authorize execution.
Automatic selection is disabled. An exact OT-756 image selected as another
registered model fails before launch; unrecognized images retain the existing
loader behavior. A modified/unsupported OT-756 image must not be assumed safe
for any other model's loader.

## Run and configuration

From the repository root, with the documented Python environment installed:

```powershell
$env:OT756_FIRMWARE='C:\external-firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/reset-check --stop-at RUNTIME_RELOCATION --max-quanta 10000
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/kernel-check --stop-at KERNEL_ENTRY --max-quanta 10000
```

These stop at their named milestones. Exit zero does not establish a later
milestone. Omit `--stop-at` to reproduce the next strict diagnostic stop.
Exit 1 is a diagnostic, 2 is budget exhaustion, and 130 is interruption.
`RESET_VECTOR` denotes reaching the original reset vector instruction;
`RESET_HANDLER` establishes its native transfer. `RUNTIME_RELOCATION` verifies
all copied ranges and native clear ranges before later setup changes them.
`KERNEL_ENTRY` denotes entry only, not initialized tasks or scheduler dispatch.

The profile accepts `machine`, `quantum`, `virtual_reset_remap`, `startup_latch`,
`reset_cause` and `counter_ticks_per_opportunity`; unknown fields and wrong types fail. The default quantum is
1,000 requested instructions, a diagnostic budget with no physical MHz meaning.
The startup latch defaults to virtual cold zero; optional `0x10` is an explicit
virtual source choice, without an automatic startup-key admission claim.
Reset cause bit zero defaults to one as a virtual cold-reset policy, separately
from that latch. The free counter advances one raw tick per returned CPU
opportunity by default; this explicit diagnostic policy is neither a completed
instruction count nor a physical work/clock ratio. Timer-bank status/countdown,
alarm completion and timer IRQs remain unsupported.
Host elapsed timing is unavailable. OT-715 polling/odd-load/store assists and
factory substitutions are never enabled for this model.

## Controls and host features

Only headless diagnostics are exposed. Window/LCD, physical keys, direct typing,
SIM, audio, AT, radio and native shutdown are unavailable. AT channel discovery
returns no channels; endpoint requests fail clearly. No OT-715 controls, games,
language instructions, Cyberpoint option or media paths are imported.

| Service | Implemented scope | Unavailable or unverified |
| --- | --- | --- |
| CPU/bootstrap | Original reset, native relocation/clears, banked stacks, kernel entry | Native task dispatch and Home |
| Resources | Bounded native metadata inspection and original ABI fixtures | Reset-to-resource-manager acceptance |
| IRQ/time | Counted gate, owned causes, native vector delivery boundary, coherent free counter | Native timer IRQ/wake, calibrated clocks, FIQ routing |
| NOR | Selected status protocol, protected volume, completed-operation deltas | Native filesystem/settings persistence acceptance |
| State/reset | Diagnostic round trips including pending NOR; committed deltas retained on reset | Active menus/gameplay, native power/shutdown |
| Display/input | Binary investigation only | LCD capture/window, physical keypad admission and menus |
| SIM/audio/AT/radio/typing | Clear unavailable behavior; no AT channels | All handset service routes |

The independent default storage identity is `ot756.nv` under the selected output
directory. The selected native status-register software family and volume
`[0x02800000,0x02EC0000)` are implemented with 54 × 128 KiB sectors. Metadata,
factory records and code remain protected. Program/erase uses explicit virtual
completion ticks; only completed operations atomically persist image-bound NOR
deltas. Native identification/CFI queries remain unavailable. The current boot
stops before native settings writes; storage primitive tests do not pass settings
persistence. See [storage evidence](storage-evidence.md).

`--fresh-nvram` ignores existing deltas for the selected diagnostic baseline;
ordinary reset retains committed deltas. `--read-only-nvram` permits loading
existing deltas and reports native errors for guest program/erase requests.
It does not manufacture successful native filesystem initialization.

The model owns a version-1 adapter for diagnostic save/load through the shared
state container. It covers CPU banks, mapped RAM, remap phase, pending NOR,
committed sectors and current board state; host hooks are reconstructed.
Original protected NOR/calibration bytes and policy
identity are checked before accepting a replacement. Coverage before/after
scatterload does not establish save/load during native menus or gameplay.

## Validation and limitations

Use `scripts/validate_ot756_milestones.py` with `--scenario reset` and a named
`--output` folder for a repeatable M1 gate. `all-supported` currently runs only
that reset scenario and explicitly lists later scenarios as NOT_RUN.
`cold-home` runs until the current diagnostic/budget and reports failure until
native Home is actually validated. Menu/game/persistence/lifecycle scenarios
report NOT_RUN instead of reusing reset success.

`scripts/inspect_ot756.py` reports all eight vectors and key-table metadata.
`scripts/inspect_ot756_resources.py` follows bounded native record links and
reports metadata without dumping private field contents. Production modules
depend on neither the supplied C nor the external vector scanner.

Tests use external `OT756_FIRMWARE`; unset means SKIP, while a configured missing
or wrong image fails. The final regression command configures the locally
available LG and OT-715 images as well as OT-756. Remaining conditional skips
cannot establish coverage of their skipped scenarios.
See [milestones and validation](status.md) for exact commands, results and blockers.

An independent persistence validation procedure remains an acceptance test to
implement: cold process A must change a native setting, retire its native queue
and complete protected NOR operations; process B must cold boot from the external
image plus only process A's saved deltas, with no fresh flag or save-state load,
and read that setting natively. No successful procedure is claimed today.

## Evidence index

- [Reset, vectors and mapping](reset-evidence.md).
- [Resource ABI and native record inventory](resources.md).
- [Bundled GulosTale identity and original VM callbacks](games-evidence.md).
- [IRQ gate and owned causes](irq-evidence.md).
- [NOR software family and durable primitive operations](storage-evidence.md).
- [Unbacked library target and mapping audit](mapping-blocker.md).
- [Milestones, tests and current blocker](status.md).
- [Shared device contracts](../../shared/device-contracts.md).
- [Shared CPU limits](../../shared/cpu-backend.md).
- [Shared state container](../../shared/save-states.md).

Evidence labels distinguish CONFIRMED, STRONG INFERENCE, TENTATIVE and UNKNOWN.
Evidence kind (C, BINARY, FIXTURE, NATIVE_RUN) is recorded separately. Physical
reset visibility/remap, reset RAM contents and clock calibration remain unknown;
the bounded virtual policies are documented rather than claimed as factory facts.
