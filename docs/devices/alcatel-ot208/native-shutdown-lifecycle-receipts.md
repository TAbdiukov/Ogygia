# Native shutdown lifecycle receipts

The passive `NativeShutdownLifecycle` observer records a continuously observed
native shutdown call chain and its accepted RTC configuration writes. It does
not execute a call, flush storage, provide a hardware input, emit an off event,
halt the CPU or declare storage success. Its intrinsic default is disabled.

## Native route and acceptance boundaries

The route was established from matching original unlocked instructions,
supplied decompiler C and family source. Its native checkpoints and two RTC
stores are now **CONFIRMED executed** in the external captures below. Returned
software calls and accepted configuration latches do not establish physical
PMIC completion. The blank screen, MIDI stop and native audio state are not
the final virtual board-off event.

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

## Actual native runtime receipts, 2026-11-04

Following the original long-End path and finite resource99 cleanup, the
unchanged firmware completes the final SIM masked fast return. No additional
SIM command, event, card response or IRQ is supplied. The normal V43 archive
`native-shutdown-after-sim-next-boundary-20261104-051300/pre-boundary.ppst`
then reaches `0808069C`, CPU222102619/device546463451, in the genuine L4 task
25BF4. Its continuously installed observer records the actual entry.

`native-shutdown-storage-next-boundary-20261104-051700/pre-boundary.ppst`
continues from the earlier fast-return archive through all seven native
checkpoints and stops after the driver's PUSH at `080DC646`,
CPU227234931/device551595763. The relevant raw return values are:

| Native return | Recorded R0 | Native NOR program requests |
| --- | --- | --- |
| NVRAM handler `080806AC` | 8 | 286288 |
| Clear disk flag `080806B0` | 0 | 286550 |
| Filesystem shutdown `080806B4` | 433224 | 286550 |

These values remain raw evidence; they are not mapped to success codes.
There are nine native erase requests. Before the driver, NOR is ARRAY with
no temporary flash windows, pending codec/security work or device transaction.
Volume and codec-registry hashes are captured with that quiescence receipt.
The registered NVRAM/disk/FS functions actually execute; no call is stubbed.

Two further immutable continuations capture the native RTC request:

| External archive | Actual boundary | CPU / device |
| --- | --- | --- |
| `native-shutdown-pre-bbpu-20261104-052100/pre-boundary.ppst` | Before `080DC686`; PDN2 store accepted, BBPU still430E | 227402970 / 551763802 |
| `native-shutdown-rtc-next-boundary-20261104-051900/pre-boundary.ppst` | `080DC688`, after BBPU store; both RTC receipts complete | 227402971 / 551763803 |

The first archive SHA256 is
`bc3cb8aec263a9a3c9f243aa1e70502ad3f65bdd4322de62949f0611057b8ded`;
the second is
`956595576f8727fe1cf70b702a1d9103eaaee75d4c8b42b0a8e5f730c2fc20ce`.
Actual outputs are H16 PDN2=0080 and BBPU430E→4308, with power keysA357/67D2.
BBPU's KEY43/AUTO1/BBPU0/WRITE_EN0/PWREN0 are the native command, not an
acknowledgment. The RTC owner accepts its ordinary latch writes before the
observer seals each receipt. All archives save normally and each immutable
runtime reports no source changes, guest patches or reconstructed history.
These continuations inject no contacts.

The strict latch model continues into the native reset fallback, where
`native-shutdown-terminal-next-boundary-20261104-052200` stops diagnostically
on H16 `80000108=0` at `080DC812`, CPU227408010/device551768842. The static
terminal loop at `080DC81A` is not reached. No reset-controller value is
invented or ignored. An explicitly labelled virtual board power cut can
instead use the completed documented BBPU command; physical off acknowledgment
is not supplied by this observer. The separate
[virtual RTC power-cut policy](virtual-rtc-power-off.md) now accepts that
boundary and has verified host flush/fresh-reset data restoration.

## Continuous observer scope

The seven exact native code hooks record the entry, pre-NVRAM call, three
returns, pre-driver point and driver entry. The observer pins the original ROM
windows, records the actual current TASK identity and registered stack bounds,
and validates the native PUSH/saved-return chain thereafter. It does not
hardcode an unvisited TCB or stack pointer. Missing entry, reordered checkpoints
or a late RTC arrival stays diagnostic; no history is reconstructed from RAM.

A normal save can pause after a read-only checkpoint hook observes its PC but
before that original instruction executes. The observer now treats only an
exact replay of its latest receipt at the same device tick, registers, task,
frame, code and storage state as idempotent. Device ticks advance with every
native admission; a later duplicate or any changed source still rejects.
This creates no second receipt, return, completion or budget. The genuine
saved `0808069C` entry resumes its original PUSH exactly once and its complete
state roundtrips without reconstructing the entry or minting a NVRAM return.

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

62 focused checks passed with zero skips; compile and whitespace checks passed.
The earlier entry/task/storage-return contexts in these tests are explicitly
synthetic metadata doubles, not execution of the filesystem/NVRAM functions.
The positive native leaf test executes only the unchanged RTC instruction window
and observes its exact two H16 stores. No library call or return is stubbed.
Other checks cover default-off behavior, wrong task/frame/code/order, busy
storage, wrong widths/formulas/keys, missing normal-latch publication, replay
and malformed saved chronology. The genuine saved-entry replay test uses
`OT208_SHUTDOWN_ENTRY_STATE`; it executes the original PUSH and compares the
complete saved/restored graph. The actual full runtime receipts above are
separate from those metadata doubles. Virtual board-off and host storage-flush
acceptance are owned by the separate
[virtual board actuator](virtual-rtc-power-off.md), not inferred from this
passive observer.
