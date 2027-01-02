# OT-311 runtime milestones

This page lists the current OT-311 bring-up milestones. Native observations,
inferred contracts and labelled virtual or HLE policy stay separate. The
repair dump SHA-256 is
`3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579`; the
original 7z archive SHA-256 is
`5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320`.
[Operating guide](README.md) · [Bring-up policy](bring-up-policy.md) ·
[Runtime discoveries](runtime-discoveries.md) ·
[HLE services](high-window-hle-services.md)

The first useful OT-311 bar is the same sequence used for the earlier Alcatel
ports: load the firmware, execute its bootstrap, reach tasking, draw the first
authentic GUI frame, deliver one physical key, and observe a firmware UI
transition.

## First-key milestones

| ID | Milestone | Current result | Open boundary |
| --- | --- | --- | --- |
| A | Coherent CPU execution from a defensible entry | **Reached.** Reset at file offset 0 enters `0x03C01198`. TI925T/ARMv4T is a STRONG INFERENCE from the observed ARM/Thumb boot. Historical silicon remains UNKNOWN. [Firmware identity](firmware-identification.md) | Exact CPU core and clock |
| B | Bootstrap assertions from firmware execution | **Reached.** Native reset writes the early MMIO block, scatter-loads four copies, remaps low RAM and enters Thumb configuration code at `0x03C0140C`. [Runtime discoveries](runtime-discoveries.md) | Later clears outside the observed ranges |
| C | Tasking: firmware-created tasks exchange a guest message | **Reached.** Firmware tasks and registered callbacks run under guarded HLE. Queue `0x1009` delivers the native UI startup message. Queue `0x1004` later delivers the service flag `16` from `0x03C183F6`. | Native scheduler bodies, and the next UI or service message after those startup flags |
| D | First authentic GUI frame through the `ot311` palette | **Reached.** Native `0x03C1B6C6` clears nine 96-byte pages at `0x03000320` and `0x03C1B680` flushes 864 bytes through serial `0x03C22372`. The captured 96×65 frame uses the `ot311` palette. The first flushed image is the firmware clear. | Later GUI content after the next UI message, timer tick or key |
| D2 | Native no-SIM or idle screen | **Open. Half-milestone not reached.** After 4000 quanta the captured frame is still the firmware clear. UI waits on queue `4105`. Service state `0x03046AD3` remains 3. No `SIM` warning phrase has been identified in this dump. | Native no-SIM draw path, SIM query, and a changed frame |
| E | One physical host key causes a firmware UI transition | **Open.** Drive `0x06000824` and active-low sense `0x06000820` match the native scan. No host key is pressed yet. | Matrix contacts, logical key events and a changed frame |
| F | One firmware setting survives restart | **Open.** The descriptor window at `0x03FA0000` accepts AMD-style program and erase cycles in process memory. No setting is shown to survive a new process. | Durable NOR/NVRAM and a cold-reader check |
| G | Local application or game, if the device has one | **Open.** The first flushed frame is the firmware clear. No application or game route has run. | Application and game routes |

## Bring-up sequence

| ID | Area | Current result | Open boundary |
| --- | --- | --- | --- |
| M0 | Intake and reproducibility | Raw dump and 7z archive load by hash. Identity is independent of filename. | A complete 2 MiB image, if one exists for this KJ155000 build |
| M1 | CPU, endianness, mapping and entry | Little-endian ARM/Thumb execution from the file-0 vectors is established. The image maps at `0x03C00000`. | Competing silicon identifications remain UNKNOWN |
| M2 | Bootstrap and memory map | Firmware performs the observed copies, remap and first Thumb configuration reads. Unknown MMIO still traps. | Incomplete physical memory map; see [memory map](memory-map.csv) |
| M3 | External services and RTOS/HLE | Default `high_window_hle` supplies caller ABIs established from this dump. Caller access is default-allow. Unknown high-window calls trap. There is no return-zero fallback. Save states retain HLE task contexts and queues. [High-window HLE](high-window-hle.md) | Missing library bodies and parked task 6 at `0x03DDA019` |
| M4 | MMIO blockers and deterministic timing | Observed startup polls have labelled handlers: inhibit gate, free counter, serial FIFO, clock-mode, power, idle IRQ pending, frame/timer IRQs, ADC `0xEA`/`0xA8`, auxiliary event `0x0600C314` and keypad sense/drive. | Physical register meanings, conversion latency and a verified SIM serial path |
| M5 | First display output | Native clear and flush publish a 96×65 `ot311` frame from serial pixel writes. Unchanged packed bytes are left alone. | Later firmware-drawn content and a verified refresh after UI messages |
| M6 | Keypad and UI event delivery | Native scan reads idle sense `0x7F` after driving `0x06000824`. | Host press/release and a firmware UI transition |
| M7 | GUI navigation and local applications | Not started. | Native screens, back/exit and scripted navigation |
| M8 | Persistence and RTC | In-process NOR command handling exists for the two 64 KiB descriptor regions. | File-backed NVRAM, RTC and restart persistence |
| M9 | Games, sound and richer peripherals | Not started. | Audio, games and additional interrupt sources |
| M10 | Portability and release engineering | Device definition, profile, CLI selection, firmware tests and headless save states exist. | Packaged milestone checks and shared-window slots |

## Current boot result

With the default profile, a fresh archive boot executes native reset and
scatter-load, continues through guarded high-window HLE, and performs one
TENTATIVE warm restart after the native power-request halt. Factory ready
`0x03047870` becomes 1 after 9,800 NOR programs and 4 erase cycles. The
virtual factory directory at root `0x03DF9810` currently holds 41 records.

The same boot creates the firmware tasks, starts registered callbacks, and
keeps running past the earlier blocked-scheduler stop. Frame and timer IRQs
run. Native timer callback `0x03C08A82` sets `0x03046AA8` to 1. The ADC
status poll completes, and `0x0300014F` stays clear.

Native UI `0x03C088B0` opens the panel, clears the page buffer and flushes
864 serial pixel bytes. Queue `0x1009` then delivers the startup message
from `0x03C09686`. After the RAM-cell send fix, that delivery is a type-0
flag `16`. The UI ignores it because the type is not 2 and flag bit 0 is
clear, then waits on `0x1009` again.

`0x03C183F6` posts flag `16` to queue `0x1004` through `0x03DE0100`.
Service `0x03C0971E` receives that type-0 flag and calls `0x03C090EA`.
Service-bind handlers now run as tasks. `0x03D0823E` consumes the 20480
buffer and waits again. After 2000 quanta the service state byte
`0x03046AD3` is still 3, queue `20483` still holds a type-1 buffer, the UI
and service tasks are waiting again, and the captured frame is still the
firmware clear. The no-SIM screen has not been identified. That idle phone
is the reusable save-state checkpoint.

Setting `high_window_hle` to false restores the earlier missing-image stop at
the first high-window fetch. That strict path does not invent the absent
`0x03DA0000`–`0x03DFFFFF` bytes.

## Current known blockers

| Blocker | Current observation | Needed evidence |
| --- | --- | --- |
| No-SIM / idle screen | Captured frame is still the firmware clear | Native draw path and a changed `ot311` frame |
| UI queue `4105` | Startup type-0 flag `0x10` is ignored; UI waits again | Later type-2 or flag-bit-0 message |
| Service state 3 | Flag 16 reached `0x03C090EA`; channel open `0x03C09578` needs flag bit 0 | Next service flag or a proven delivery of the pending `0x1005` message |
| Queue `0x1005` | Flag 1 from `0x03C09686` remains pending; no task waits on `0x1005` | Native consumer or library delivery rule |
| `0x03DE0100` buffer requests | Word `0xFFFE` and descriptor `00 00 01` still publish only a handle | Type-1 receive ABI for those destinations |
| Later HLE | `0x03DE0558` now returns 0 for the observed callers. `0x03DDF596` is still unimplemented and has not trapped | Caller ABI for `0x03DDF596` if that fetch runs |
| Queue `20483` | Type-1 buffer remains pending; cache `0x03025350` holds handle `20483`; no task is blocked on that queue | Native receiver that later waits on `20483` |
| Parked tasks | Task 6 at `0x03DDA019`; handlers `0x03DDE5A7` and `0x03DDE619` | In-image bodies or established caller messages |
| Panel notify gate | `0x0304C788` remains 0 because tag `0x13` field `0x16` is 0 | Recovered factory byte or a later native write |
| SIM serial | `0x0600C31C=768` written once; `0x0600C314` returns idle 0 | Native SIM command/response traffic |
| Key, persistence, image | Idle keypad sense works; NOR is in-process only; dump ends at `0x03D9FFFF` | Host key transition, durable storage, optional complete image |

## Evidence limits

Native firmware executes the in-image callers. High-window returns, virtual
factory payloads, idle IRQ pending, provisional slot records, mailbox bytes
and NOR completion timing are labelled HLE or virtual inputs. OT-715 register
meanings stay TENTATIVE unless this dump independently matches them.

Unknown MMIO reads and unknown high-window calls trap. The first published
frame is the firmware clear. Later idle-screen content still needs the
native service, UI message, or key path.
