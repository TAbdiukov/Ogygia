# Native no-SIM ready checkpoint

`ot208.checkpoints.NoSIMReadyCheckpoint` is a one-shot, read-only development
observer for the verified external ALNL1 unlocked image. It stops at0801C642,
before the native `POP {r4,r5,r6,r7,pc}` returns from the no-SIM screen setup.
The firmware has completed its softkey registrations there. The earlier LCD
transfer alone is not sufficient evidence of input readiness.

The observer verifies unchanged native setup code, current/previous screen36E5,
entry/exit callbacks, native softkey and Star registrations, the installed
keymap and driver-to-MMI Star conversion, native IRQ registration/mapping and
unmasking. It requires an empty key ring, released cached matrix, no pending
contact IRQ, no native key callback and exactly the configured boot-power
contact6 down/up history. It also requires the existing full native128×128
frame. Unknown, changed or already-interacted contexts stop diagnostically.

On success it records the native instruction/device counters and frame hashes,
closes its own code hook and requests the host stop reason `no_sim_ready`.
It supplies no contact, native message, callback, peripheral response, IRQ,
guest memory change or elapsed tick. Saving this legitimate boundary can then
use the separate whole-machine state adapter; this observer does not recreate
a diagnostic capture, alter consumed policy budgets or establish save/load
coverage by itself. `snapshot()` returns a detached ready/proof record and
`close()` is idempotent.

The guard is based on the complete external
`cold-unlocked-normal-standby-20261103/native-no-sim-key-setup-complete-checkpoint`.
Its diagnostic SHA256 is
`45d788e4343d552019ab5c47478e2f1be90e535e30d1395cdcbfddbbf2101559`.
It has CPU194613970/device221121969, no postboot contacts and native frame8.
Setup0801C53C+108 has SHA256
`23cda3b2b7bfccbb55e7522f1af2926e9325dfb5467ce40ab1ff13e270d0e805`.
The existing frame RGB565/RGB hashes are
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`
and `723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290`.
See [native standby evidence](no-sim-standby.md) for the original cold run.

Twenty-four focused checks pass with zero skips when
`OT208_UNLOCKED_FIRMWARE` and `OT208_NO_SIM_READY_CHECKPOINT` point to those
external inputs. The positive native replay loads the matching ROM/RAM/SRAM
and registers, proves the hook stops before the return executes, and checks
that no guest write, register change, contact or IRQ modification occurs.
Negative fixtures are explicitly labelled deliberate corruptions of captured
metadata or memory. These checks are not another cold boot or physical-key
acceptance run. Unconfigured optional external evidence skips rather than
passing.
