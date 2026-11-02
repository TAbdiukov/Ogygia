# Native power-on timer and MMI indication

**CONFIRMED runtime:** the unlocked firmware schedules and later expires its
native UEM power-on timer. The earlier capture
`cold-unlocked-debug-windows-20261102`, at 62,990,205 instruction admissions,
records its native remaining count as 117. The later controlled continuation
below observes the native expiry, UEM callback and NVRAM startup confirmation
send call. The first successful
L4-to-MMI message was `09BA`, a keypad callback notification; it was not the `09D2`
power-on indication. This document records existing guest behavior and adds no
timer, message, task, return value or hardware policy.

Addresses, offsets, spans and message/module IDs below are hexadecimal;
elapsed counts and durations are decimal.

## Captured timer provenance

The earlier `cold-unlocked-nominal-clock-20261102` capture binds the outgoing
BMT power-on parameter to the actual saved DRVBMT frame: pointer `10E50`, length12,
mode0 and remainder595. Native `081B77D2..081B783B` reads GPT3 count1805, adds100,
stops GPT3, and subtracts that value from the 2500 returned by `080DC100`.
It builds message `06E3` from MOD_BMT `2D` to MOD_UEM `0D` and sends it at `081B7838`.
The parameter memory is later reused; the earlier captured value is not treated
as a permanent object or as a source of future messages.

**CONFIRMED raw and runtime:** UEM handler `080BC130` selects mode0 at
`080BC18A`, stores UEM mode0 through `080BBC1C`, then passes parameter+8 directly
to `080BB464`. This build does not subtract a GDI estimate at that branch;
the related family source's optional estimate branch is not imposed on it.
TimerID3 is scheduled with callback `080BB449` through `080BBC50`.
The wrapper divides the duration by10, takes at least1, doubles the result,
and calls native `evshed_set_event` through `080015F0`: 595 becomes 118 event units.

The following fields were read from ordinary RAM/SRAM in the debug-window
capture, without modifying guest state:

| Location | Captured value | Meaning and evidence |
| --- | --- | --- |
| `[AF710]` | `2EAA8` | UEM event scheduler; native BBC7C literal references this slot |
| `[AF720]` | `1FB2C` | TimerID3's saved native eventID |
| `1FB2C+0C/+10/+14/+18` | `080BB449 /3 /118 /2EAA8` | Callback, argument, absolute event time and owner scheduler |
| `[AF8A4+04]` | `2EA58` | UEM base stack-timer's native KAL timer pointer |
| `2EA58+0C/+10` | `54494D45 /UEM_Base` | Native TIMER identity and name |
| `2EA58+20/+24` | `1 /0` | Enabled; no recorded expirations |
| `2EA58+28/+2C` | `118 /0` | Initial count and no periodic reschedule |
| `2EA58+34` | `117` | Native timer's remaining-count field |
| `[40005ED8]` | `1` | Native kernel clock, incremented by ARM code at40000CC8 |
| `[40005EDC]` | `117` | Native timer countdown in that capture |

Family [`event_shed.h`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/stacklib/include/event_shed.h)
defines the event fields, and
[`tm_defs.h`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/nucleus/inc/tm_defs.h)
corroborates the captured Nucleus timer layout. Per-object remaining counts
belong to the native timer list; they are not assumed to be independent clocks.
The matching active countdown and kernel clock establish a pending timer at
this checkpoint. They do not establish its later expiry or a GUI transition.

## Native queue and storage path

The raw instructions establish these boundaries. The controlled runtime proof
below reaches steps1 through5; step6 remains a runtime acceptance requirement:

1. Native timer expiry invokes KAL wrapper `40001F28`, which calls
   `[timer+44]=40003D61` with argument `[timer+48]=AF8A4`.
   `40003D60` builds message `3049`, source MOD_TIMER `44`, destination MOD_UEM `0D`,
   SAP `7A` and local pointer `AF8A4`, then sends it through `40001234`.
2. UEM timer handler `080BC7D0` verifies its own base timer, checks the native
   timeout-valid helper, calls `evshed_timer_handler` through `080015C0`, and
   processes the native stack timeout. This is ordinary L4 task/message work.
3. Due callback `080BB448` stops TimerID3, calls power-latch routine `080DC694`,
   display/filesystem helper `080316CC`, GPIO helper `0818DEC4`, and `080BC04C`.
   That last routine sets mode0, obtains/converts the retained battery status
   and calls `08137058`.
4. `08137058` stores mode in `[ [45CE8]+2D6]`, constructs a six-byte startup
   parameter with access_id0 and poweron_mode0, then sends message `1F7D` to
   MOD_NVRAM `1` through `08130350`. This matches `NVRAM_STARTUP_REQ`.
5. Native confirmation builder `081486A8` allocates14bytes, places result at+5
   and access_id at+4, and sends message `1F7E` at `08148718`.
   The confirmation's successful path also reads the startup cache data.
6. L4C handler `081370FC` skips emission when confirmation byte+5 equals1.
   Otherwise it collects startup fields and calls `0813716E →0807D688 →0807C350`.
   The final wrapper sends `09D2` to MOD_MMI `25` through `0805CC3C`.

The request/confirmation layouts and result0=success, result1=fail are
corroborated by family
[`nvram_struct.h`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/interface/ps/nvram_struct.h#L123)
and [`nvram_enums.h`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/interface/ps/nvram_enums.h#L97).
Raw constants confirm the actual `1F7D/1F7E` message IDs for this image.
The family UEM implementation supports the timer/queue sequence, but its
optional branches and other builds' numeric IDs remain secondary evidence.

At the earlier debug-window checkpoint, expiry, NVRAM startup completion and
the resulting `09D2`/UI transition had not yet been observed.
Later display, RTC, filesystem or storage accesses can introduce real blockers.
No direct radio-calibration-ready gate was found on the inspected producer
chain; this does not prove that every future callee is independent of hardware.

## Observed expiry and startup confirmation send

**CONFIRMED controlled continuation of a source-cold run:** session75676 starts
from the source-cold sleep checkpoint and continues after the separately
validated recovery fence. An external, read-only observer records the following
actual code arrivals in `runs/cold-unlocked-native-sleep-20261102/`.
CPU admissions and device ticks remain distinct because native sleep advances
existing devices while admitting no CPU instructions.

| Native boundary | CPU admissions | Device ticks | Captured evidence |
| --- | ---: | ---: | --- |
| `40001F28` KAL timer expiry | 70,185,377 | 81,710,457 | R0 is the UEM base timer `2EA58` |
| `40003D60` stack timeout builder | 70,185,382 | 81,710,462 | R0 is `AF8A4`; native message-builder path `3049` |
| `080BC7D0` UEM timeout handler | 70,186,054 | 81,711,134 | Validated native L4 TASK; argument `AF8A4` |
| `080BB448` TimerID3 callback | 70,186,181 | 81,711,261 | R0 is3; validated L4 TASK |
| `080BC04C` power-on report | 70,193,688 | 81,718,768 | Native L4 TASK; mode0 |
| `08137058` NVRAM startup request entry | 70,193,762 | 81,718,842 | Native L4 TASK; mode0 |
| `08137084` startup request send call | 70,194,062 | 81,719,142 | R0=`1F7D`, R1=`109EC`, parameter length6 |
| `081486A8` confirmation builder | 70,195,176 | 81,720,256 | Validated native NVRAM TASK; original request pointer `109EC` |
| `08148718` confirmation send call | 70,241,883 | 81,766,963 | R1=`1F7E`, R2=`10E50`, parameter length14 |

At expiry, the TIMER magic and `UEM_Base` name validate. Its fields show
enabled0, expirations1, initial118, reschedule0 and remaining0; native kernel
clock is118. Callback `40003D61`, argument `AF8A4`, and the still-live event's
callback `080BB449`, argument3, absolute time118 and scheduler `2EAA8` match the
earlier pending objects. The first two hook arrivals have no validated TASK
identity, so this note does not assign them to a task. The later UEM boundaries
validate L4, priority160, entry `081387B5`; the confirmation builder/send validate
NVRAM, priority240, entry `081F7421`.

The actual six-byte request has access_id0 and mode0 at bytes4/5; its SHA256 is
`a27270ef55deca22fe69961b534a9472b33135d11d64796f6fdf99e6372e4a6d`.
The actual14-byte confirmation has access_id0, result0 and zero bytes6..13;
its SHA256 is
`8f1f9fce0be273829e4c861198ff7371a5299d9cfa2c61e001bec17b41d5971a`.
The confirmation send wrapper's destination argument is `0A`; this is recorded
as the wrapper argument rather than equated with a final ILM destination.

These are actual native call boundaries and parameter values, not host-created
messages. The subsequent UEM and NVRAM task arrivals corroborate native progress
through the request path. The observer does not inspect each queue-send return
status, and a confirmation send-call arrival alone does not prove delivery.
`081370FC`, the L4C confirmation handler, has not arrived in this capture.
No `09D2` send, Home frame or host-key UI transition is claimed. Execution next
stops at an unsupported repeated native DSP bridge copy at `081A9C68`, with
70,548,933 CPU admissions and82,074,013 device ticks; one startup logo remains.

After callback cleanup, `[AF720]` is0. The observer's old `event_fields` entries
after that point are reads from address0 and are **not** a live event object;
only the earlier nonzero, validated object is used above. This rejects treating
readable low memory as evidence that a freed event still exists.

The external observer verifies the exact composed unlocked image hash and
32-byte live code prefixes at17 sparse sites. Prefix equality identifies these
boundaries; it is not a whole-function control-flow proof. No callback writes
memory/registers, stops execution, changes a queue/timer or supplies hardware
data. Local evidence errors are recorded rather than propagated to the guest.
The saved observation has no disabled sites or callback errors, and each of the
nine boundaries above is recorded once. A read-only fixture self-check matches
all17 prefixes to the capture, replays the nine observer callbacks without
changing memory/registers, and removes all owned hooks. That self-check is
observer validation, not a second firmware run.

External provenance:

| Artifact | SHA256 |
| --- | --- |
| Earlier `power-on-observer.json` checkpoint version | `cf89cc4cd98406b26a3f5949381fb1a4e8ce7a612b2c18eeb65b5e9268aa2c8f` |
| `research/power_on_observer.py` used for that capture | `dbdb714e9b0414c661781b20b94ba96467d4f8eb574e9d9e8bd1b76fa5c95989` |

The observer, capture and self-check report remain external to Git. This adds
evidence only; no compatibility behavior or input policy changes follow.

## Later native confirmation and MMI power-on indication

**CONFIRMED subsequent controlled continuation:** after the separately guarded
MCU coefficient copies and VLB request, the same external observer records the
previously future L4C and MMI boundaries:

| Native boundary | CPU admissions | Device ticks | Actual ordinary state/arguments |
| --- | ---: | ---: | --- |
| `081370FC` L4C confirmation handler | 70,558,450 | 82,083,530 | L4 TASK; R0=`109FC`,14-byte parameter, access_id0/result0 |
| `0813716E` native success path | 70,558,747 | 82,083,827 | L4 TASK; actual call toward the MMI producer |
| `0807C374` MMI send call | 70,558,779 | 82,083,859 | R0=source `0A`, R1=MMI `25`, R2=message `09D2`, R3=0 |
| `08031EFC` UI internal branch | 70,567,474 | 82,092,554 | Validated MMI TASK; R0/R3=`09D2`, local parameter `11664` |
| `0802EBA0` UI routine entry | 70,567,519 | 82,092,599 | Same MMI TASK; R0=0 |

The confirmation parameter's SHA256 is
`305defa27c69ca31373c8fdff6202079c1d5bd1de932e914baf17e86fe13a556`.
The actual MMI parameter's SHA256 is
`b7a85b454e4aac25055358fc511245284fd4fd57b1798c1c0c0df54b47d42fe4`.
These are snapshots at their own boundaries, not an assumption that the
earlier send-call allocation survives unchanged. MMI TASK identity validates
at pointer `29490`, entry `08031D99`, priority220. All selected live code
prefix checks succeed and the observer records no error or disabled site.

This establishes that the native timer path does produce `09D2` and reaches
the native MMI consumer, without a host-created message or expiry. In
particular, release-after-logo did not prevent this native path in the run.
It does not establish a Home frame, completion of all initialization or a key
transition: the later checkpoint still has one logo frame and zero UI keys.
Execution stops at an unknown essential SecSi byte at offset10A, copied PC
`00002A88`, at73,969,508 CPU admissions and85,494,588 device ticks.

The later external `power-on-observer.json` version has SHA256
`8deb775c8832cb2371d0557e9301237c2406a32cb90296c672692b2026d1da86`.
The earlier checkpoint's hash above remains historical provenance rather than
the hash of this updated file. The UI labels remain code-arrival observations;
they cannot substitute for rendered-frame acceptance.

## Clock and power-contact corrections

**REJECTED inference:** zero GPT1 expirations alone proves that the UEM timer
cannot have expired. GPT driver timers and the native kernel/event scheduler
are separate paths. The ordinary CTIRQ1 handler reaches ARM `40000CC8`, whose
first instructions increment `[40005ED8]`. The pending native timer object,
kernel clock and native countdown provide the stronger evidence above.
No CPU-frequency estimate or host-wall-clock deadline is used.

**CONFIRMED host policy:** `frame_received()` releases the initially held power
contact after the first native frame. It does not change BMT mode, timer state
or message data. The inspected UEM keypad handler forwards a keypad callback;
the power-on timer path has no demonstrated key-held recheck or cancellation.
The captures retain RTC_BBPU430F and native A357/67D2 signatures, but the timing
of that latch write relative to the first frame is not established here.
The [manufacturer power sequence, page315](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=315)
requires holding PWRKEY until PWRBB is raised. Electrical consequences of an
earlier release remain **UNKNOWN**. Release-after-logo is not established as
the reason `09D2` has not appeared; no input-policy change follows from this audit.

## Identity and validation

The external unlocked ROM SHA256 is
`bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9`.
Selected raw spans and SHA256 fingerprints are:

| Native span | SHA256 |
| --- | --- |
| `080BC130+9E` power-on handler | `424b1b1f63f3f2da69471cfe40b76d1d3002f158ddf202fc891302b89782aadc` |
| `080BB448+1A` timer callback | `91c9f543f1db589c52ea8317e8130c966389f93d7d94fc8ffa9664a91e048e52` |
| `08137058+40` startup request | `854a0b90490ef9c0bc5fc8d5ad8dc14519c59c2bcd1832fa22e3b96c0654876b` |
| `081370FC+B4` confirmation handler | `812ea7594c773cc87cb412ec4d54a16b94d148ccdb352919d490c4af296ebf4d` |
| `081486A8+78` confirmation builder | `41421400dbc58078a7058ea8626cc243acc32960b1344882213eddaf067de519` |

Validation was read-only: raw ARM/Thumb decoding, matching family headers/source,
and ordinary RAM/SRAM field checks in the two named captures. All firmware,
reference code and capture inputs remain external. No source behavior, event,
queue, timer, hardware output or firmware memory was changed by this audit.
