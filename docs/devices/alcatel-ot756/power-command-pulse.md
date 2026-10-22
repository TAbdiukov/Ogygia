# Write-only power command pulses

The [stateless pulse endpoint](../../../src/ot756/power_command_pulse.py)
accepts halfword commands `0x10`, `0x20`, `0x40` and `0x80` at `0x06000800` from
ordinary callers. It has no task, caller, stack, mode, gate-depth or clock
admission list. Physical command meaning is **UNKNOWN**. The explicit virtual
policy observes the write without producing register readback, a readiness
bit, completion, power-state change, epoch, interrupt, callback or guest write.
Native instructions still own delays, flags, gate release and returns.

## Original evidence and observed boundary

The supported external image is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The table lists static original Thumb instructions. Runtime upper addresses
translate to raw offsets by subtracting `0x03000000`; the supplied reference C
is navigation only and is not compiled.

| Command | Original helper, half-open runtime span | Native behavior around the store |
| --- | --- | --- |
| `0x10` | `[0x03B42944,0x03B42962)` | Acquire gate; STRH at `03B4294E`; delay `(0x40,0)` at `03B42954`; release gate; byte `03163E07=0` at `03B4295E`; native MOVS0 and POP |
| `0x20` | `[0x03B42970,0x03B42990)` | Acquire gate `060028C8`; STRH at `03B4297A`; delay `(0x40,0)` at `03B42980`; release `060028C0`; byte `03163E07=1` at `03B4298A`; POP |
| `0x40` | `[0x03B428D2,0x03B42908)` | After the separate `B72358` sampling protocol selects this branch, acquire gate; STRH at `03B428F8`; delay/release; byte `03163E04=2`; POP |
| `0x80` | `[0x03B429D6,0x03B429FC)` | If native `03163E05` bit `0x10` is set, clear that bit; acquire gate; STRH at `03B429EE`; delay/release; POP |

The shared literals at `[0x03B42A10,0x03B42A1C)` contain flag base
`03163DF4`, gate base `060028C0` and command address `06000800`. The delay is
original `BB9BEE`, which delegates to the existing raw-counter polling helper;
the pulse endpoint does not perform or skip it. None of these returning
branches reads power STATUS `06000804` or tests a device completion result.
That establishes their native instruction use, not the physical effect of
ignoring a command electrically.

[Native079](../../../artifacts/devices/alcatel-ot756/native-general-hle-resume-079/summary.json)
is a normal restoration of the ordinary075 checkpoint. It passes the header
read that stopped077, then retains whole **FAIL1** before the `0x20` store:
Q38181, 12,688,449 instruction entries, PC `03B4297A`, LR `03CD24BB`,
SP `0003C278`, CPSR `33`, R10 `031524A8`, R0 `20`, R1 `06000800`.
The existing cold-shutdown owner rejects this different command. Summary and
manifest SHA-256 values are respectively
`df93271064042dc045fefce7da2a5b4284e135c7baf8805b05c0671451afc8d8`
and `e9b042be5fd82c0d50f60b802a03095ad07e5a536d8b749c98e616b37761905c`.
The failure is not evidence of post-store progress, shutdown or No-SIM.

## Ownership exceptions and state compatibility

The new route follows the existing active
[Source1 command80 owner](frame-power.md) and precedes the cold-power dispatch.
At `B429EE`, a captured Source1 handler in `ack-pending` or `ack-ready` keeps
its receipt-owning endpoint. An ordinary call of the same helper outside that
owner uses the stateless pulse service. After an owned command80 is accepted,
a matching current-generation receipt with that active handler also blocks a
second pulse at a different PC. The scalar receipt is permanent history;
when the owning Source1 service has retired, that old receipt is not a lock.
An active Source1 handler without a command receipt does not block an ordinary
`0x20` pulse.

An active cold-power transaction and the live auxiliary configuration lease
remain explicit conflicts. The known cold routine `[03B42790,03B427B4)` retains
its status-bearing protocol, including malformed accesses beside its actual
prepare STRH. Dispatch and direct pulse calls both blacklist that range, so
wrong-PC cold accesses cannot silently fall through. Command1, auxiliary/card commands
`0x100`/`0x200`, startup command `0x14` and command/status semantics outside
this set remain with their existing owners. The returning helper `B42944`
uses the general write-only10 path; it reads no cold STATUS register. Wrong width, unknown command, unfinished assist,
foreign/fragmented bus lease, unsupported image or invalid shared owner state
is rejected before effects. The exact current Board halfword-store lease is
allowed unchanged. Quiescent Aux reset/completed state is checked scalarly;
retired frames are not reopened.

There are no new instance fields, profile options, state classes or archive
keys. Board policy remains the coordinated general-services revision9; the
endpoint does not rewrite its stored startup word `0x14`. The only observable
host action is a trace row identifying the virtual pulse.

## Selected validation

The 2026-10-23 command10 extension passes93 focused cases on its final tree:
41 native-fragment/pulse cases and52 synthetic cold-power contracts. Report
`artifacts/shared/ot756-port/power10-repair-focused-20261023-014-r3.json`
records `.venv/Scripts/python.exe -m pytest -p no:faulthandler
tests/test_ot756_power_command_pulse.py tests/test_ot756_power.py --maxfail=1`
with its XML output argument and the explicit external image. Global and scoped
source/test hashes remain unchanged. Earlier014 preserves37PASS/1ERROR from
the stale synthetic mock's missing profile;014-r2 preserves10PASS/1FAIL exposing
the adjacent cold-PC fallback. The fixture now explicitly disables unrelated
ADC policy, and production reserves the whole known cold routine. No existing
cold negative is weakened. Final014-r3 covers both repaired modules.

**CONFIRMED — native saved continuation:**106 normally restores105, executes
the command10 helper and native callback, and retires nested mailbox service5
at its genuine final POLL (71453Q/ticks2286496). It reaches71699Q/17206927
instruction entries/1430 IRQ entries before an independent Deadline latch
limitation: native Source1 reprograms a same-frame expiry while an older due
event is still pending. No-SIM remains unobserved and the LCD stays the camera
startup frame. The write-only sink supplies no helper return, native flag or
power status. Full regression remains deferred.

The earlier20/40/80 selection below is historical:

[Focused020](../../../artifacts/shared/ot756-port/power-pulse-focused-20261021-020.json)
records **120PASS/0FAIL/0ERROR/0SKIP**, 43.19 console/43.9761933 host seconds,
on unchanged fingerprint
`3914e35443a003b02a37a4b05a49931a61f44c355afa5046159b88c66c4ed0f5`.
The report SHA-256 is
`4b614fc822efe395f0befd9c222ba304298485ce72b0e148620f82549c656c38`.
Its explicit selection comprises 26
[new pulse cases](../../../tests/test_ot756_power_command_pulse.py),
42 retained Source1 command cases and 52 retained cold-power cases.

The new cases execute the complete original `B42970` command20 helper,
including beside an already admitted Source1 handler, and the complete
ordinary `B429D6` command80 branch. Four actual pre/post-STRH archives restore
returned replacement machines and continue without CPU repair. They check
native flag changes, gate/delay/POP, ordinary counter-time accounting, no
command readback/state/time effects, active and retired receipt boundaries,
no caller-data prefetch, and atomic width/owner/lease failures. Command40 is
an endpoint check; this fixture does not skip or supply its prior `B72358`
sampling protocol. The cold rejection fixture now calls its cold component
directly for unsupported commands, while real-image pulse cases establish
that Board command20 is separate.

These are controlled fragments with declared outer/dispatcher prerequisites,
not a fresh boot, full exception unwind or physical power test. Native080
post-fix progress is not established by this report. Full regression remains
deferred; No-SIM, Home and insertion acceptance remain unproved.
