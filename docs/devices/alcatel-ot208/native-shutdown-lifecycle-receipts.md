# Native shutdown lifecycle receipts

The passive `NativeShutdownLifecycle` observer records a continuously observed
native shutdown call chain and its accepted RTC configuration writes. It does
not execute a call, flush storage, provide a hardware input, emit an off event,
halt the CPU or declare storage success. Its intrinsic default is disabled.

## Static evidence; final runtime path unvisited

The following route is **STRONG INFERENCE from matching original unlocked
instructions, supplied decompiler C and family source**. Its checkpoints and
final RTC writes are still **UNVISITED** at this revision: current runtime is
waiting in the separately guarded Feeling_Off audio-start sequence. The blank
shutdown screen, selected MIDI asset or native audio-stop state is not a
completed phone shutdown.

Native `0808069C` has the following order:

| Call | Native call / return observer | Corroborating role |
| --- | --- | --- |
| NVRAM shutdown handler | `080806A8` → `081F7270`; return `080806AC` | Iterates registered native NVRAM data/callbacks |
| Clear disk flag | `080806AC` → `080E1BD0` → `080FE37C(0)`; return `080806B0` | Family `FS_ClearDiskFlag` route |
| Filesystem shutdown | `080806B0` → `0818DED0` → `080FE5B4`; return `080806B4` | Family `FS_ShutDown` route |
| GPIO/LCD off configuration | `081C91B8(0,0)` then `081E89A8(1,0)` | Native outputs, not a host display shortcut |
| Driver power-off | pre-call `080806C4` → `080DC644` | RTC command path below |
| Reset/fallback | `080806C8` → `080DC7EC` | Later behavior must be observed independently |

Original C `sub_80250`, around lines149620–149631, corroborates this order with
different code addresses. Its `sub_1F70D4` body iterates an actual NVRAM callback
table. `sub_E1BD4` and `sub_18E0FC` are the corresponding filesystem wrappers.
The family `l4cuem_power_off_req` names support these roles. C message2512
(`09D0`) dispatches through `sub_177268` to `sub_1399D4(1)`; that static message
route alone does not establish final-off runtime acceptance.

The original C is supporting evidence only and is never built. The actual
unlocked instruction widths, caller order and runtime state determine guards.

## RTC command semantics

`080DC644` calls `081883DC` and `080F4050`, executes its native1000-iteration
delay, and masks IRQ14 through `08192AA4`. It then performs two H16 RMW stores:

| Address / store PC | Native formula |
| --- | --- |
| RTC_PDN2 `8021005C` / `080DC672` | `(old | 0080) & ~0010` |
| RTC_BBPU `80210000` / `080DC686` | `(old | 4308) & ~0006` |

The MT6223C primary manual, printed page168, defines KEY_BBPU=43 as necessary
for a bus write, with low bits3=AUTO,2=BBPU,1=WRITE_EN,0=PWREN. The second
formula therefore requests AUTO1, BBPU0 and WRITE_EN0 while retaining PWREN.
BBPU0 is the documented PMIC power-down request when the two power-key latches
are A357 and67D2. The manual's RTC_POWERKEY/PDN descriptions identify PDN2 as
software spare information; its bit80/clear10 convention is firmware behavior.
No reserved-bit RAZ behavior, physical PMIC transition, oscillator timing or
completed shutdown is inferred from a model latch alone.

## Continuous observer scope

The seven exact native code hooks record the entry, pre-NVRAM call, three
returns, pre-driver point and driver entry. The observer pins the original ROM
windows, records the actual current TASK identity and registered stack bounds,
and validates the native PUSH/saved-return chain thereafter. It does not
hardcode an unvisited TCB or stack pointer. Missing entry, reordered checkpoints
or a late RTC arrival stays diagnostic; no history is reconstructed from RAM.

Every library-return R0 is retained raw. A returned call does not establish its
success. Before the driver call, the observer requires the recorded NOR array
state, no pending flash restoration windows, no pending codec/security work and
no active native device transaction. It retains current volume/codec hashes and
native operation counters. At an RTC store a device transaction may legitimately
be active; the earlier quiescence receipt and current raw status are separate.

RTC preflight creates only an unaccepted proposal. The ordinary RTC owner must
accept the exact H16 latch update before a command receipt is recorded. Both
power keys, the preceding native-call digest, task/frame, raw before/after word,
RTC metadata hashes and device clock are preserved. An archive cannot interrupt
that host transaction. Even two accepted commands are not an off/halt event or
a `drained_success` flag. Host persistence can only be considered after later
genuine final-command runtime evidence and its own validation.

## Validation

44 focused checks passed with zero skips; compile and whitespace checks passed.
The earlier entry/task/storage-return contexts in these tests are explicitly
synthetic metadata doubles, not execution of the filesystem/NVRAM functions.
The positive native leaf test executes only the unchanged RTC instruction window
and observes its exact two H16 stores. No library call or return is stubbed.
Other checks cover default-off behavior, wrong task/frame/code/order, busy
storage, wrong widths/formulas/keys, missing normal-latch publication, replay
and malformed saved chronology. Final-path runtime acceptance remains open.
