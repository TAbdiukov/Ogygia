# OT-715 status

Updated 2026-09-24. **A fresh reset now renders the original Alcatel startup
screen. An interactive menu or game has not yet been demonstrated.** OT-715
compatibility HLE is enabled by default. LG W5200 and generic CPU production
code remain unchanged against the paused checkpoint c1dec06.

## Boot progress and current boundary

The fresh `ot715-stream-probe` reset reaches tick 7536, 38 native RTOS task
contexts and 431 context switches. Real reset, scatter loading, OS startup,
scheduling, timer IRQs and the startup keypad contact execute. Sixteen DSP
transfers complete through original queues and timers, including the guarded
activation, sound-stream setup and stream-control transfers. No sound playback
completion is fabricated. Protected NOR remains unchanged.

Original graphics code performs 5700 GUI stores and transfers all 15,000 LCD
pixels. The 100x150 frame shows an Alcatel phone and `www.alcatel.com`. Packed
LCD SHA256 is `d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558`.
Furthest visually verified milestone: **MILESTONE_RECOGNIZABLE_FRAME**. The
automatic observer records **MILESTONE_FIRST_FRAMEBUFFER_WRITE**; recognition
comes from inspecting the original captured image, not a nonblank heuristic.
Native menu-key consumption, interactive menus, games and settings persistence
through the UI remain unproven.

That fresh process predates the A800 serial model and stops at its first busy
poll. A retained-guest diagnostic continuation with the current A800 model and
guarded factory baud field131E passes original port initialization: control79,
divisor0029 and line-control70. The original selector-zero sound producer now sends eight guarded093C data
transfers from7552 through7802, completing7804. Their112 bytes exactly match
the original100-byte startup stream plus twelve bytes of native padding. The
firmware continues to8352 with the ring drained and state3 waiting for sound
completion. A bounded silent endpoint now returns one B7/ID0 only after that exact
stream and original EOF state are verified. Native RX and acknowledgement execute, followed by the original0225/2 stop
and0437/1/1CBA/1 release. Their silent transports complete at7820 and7844.
The cleanup batch0243/E0E7 +035E/8300/0 now completes at7850, authorized by
its original successful queue copy. Original sound-service timers and messages
continue. At8891 the next boundary is an unconfigured ADC channel6 request,
CE/36 fromC1BAC0. Its consumer is under investigation. These later continuations remain diagnostic
evidence; the fresh baud reset independently proves port initialization and
startup rendering through7552.

Strict diagnostics (`--no-factory-resource-fallback`) still stop at the erased
resource record03FFE014 for tag10. Earlier blank frames came from a premature
power-contact release and native shutdown; that cause is corrected. A previous
12,000-quantum run stalled behind an unmodeled action timer and did not establish
interactive boot.

## Implemented hardware and deviations

- Separate raw loader, reset vectors, executable aliases and provisional low-RAM
  remap. Original instructions perform scatter loading and RTOS initialization.
- IRQ controller, compare/frame/free-running timers, native software timers,
  18-bit action countdown, idle/wake and delivery after the original outer gate.
- Real keypad matrix and IRQ2, automatic startup contact and passive native
  Select/Down observers. `--no-auto-power-on` disables the automatic contact.
- LCD command/GRAM backend and native 3800-byte GUI allocation observer.
- Delayed NOR command/status lifecycle and atomic sparse persistence, confined
  to fifteen 64-KiB data sectors03A00000..03AF0000. Code/resources are protected.
- Separate A800 serial idle/configuration backend. Byte-width polling and
  configuration are supported; data, error and interrupt status remain explicit
  boundaries. No input bytes, connection success or IRQ identities are invented.

Default OT-only HLE supplies guarded provisional factory resources, battery/ID
ADC inputs, virtual clock selections, silent audio setup, bounded power/serial
handshakes and delayed offline DSP transactions. Original self-tests, queues,
callbacks and task scheduling execute. Field1401 is deliberately invalid so
original checksum failure selects the firmware's defaults. Field131E selects
baud-table entry7, matching the native opener's divisor; it is not recovered
factory data. Synthetic records are outside the original image.

A one-use offline exception omits two uninitialized radio enqueue tails for
2117/2009 in the first sleep callback. Original dirty stores, stack handling,
callback bookkeeping and cleanup remain intact; the native allocation error is
not patched. The virtual NOR query personality20:A0 exposes opaque identity
`OT715EMU00000001`, without expanding write permission. Narrow native resource
writability checks preserve already-zero5102/5103; packed byte loads retain
original data. Unknown fields and device commands still produce diagnostics.

No GUI, application, scheduler, exception, IRQ or flash-status HLE is used.
Physical clock rates, calibration, modem/DSP execution, peripheral identification
and warm-reset retention remain unresolved. Timing uses deterministic instruction
slices rather than exact CPU cycles. Sound is silent. A one-use B7 completion is limited to the exact100-byte
startup stream after112 bytes of native transport and validated EOF. Its
ID comes from the accepted04F5 request; B5 and general audio decoding remain
unmodeled. Original receive dispatch and cleanup execute. A separate one-use
observer authorizes the native1919 cleanup parameter; it does not manufacture
queue entries or replace the producer. The observed contiguous five-word batch
completes silently after two device ticks, without an invented reply.

## Validation and packaging

The broad DSP, stream, endpoint, clock, factory, resource, serial and sound
selection passes **1,044 tests with no skips** using the external image, with
source frozen at7c7ccdf. Later stop/release checks pass283 tests with no skips;
a cleanup/helper and existing mode11 selection passes100, and cleanup transport/
shared mailbox checks pass242 plus two later source-boundary cases, no skips;
a preceding stop/endpoint selection passes328. These are overlapping runs. A800 serial/machine checks pass25 tests with no skips. Baud/factory/range/flag/serial checks pass121 tests with no skips; an
independent54-test review also passes, with one long reset test deselected. A further85 endpoint/native checks and6 mailbox integration cases pass with
no skips, including real staging, ring refill, padding and all14 native B7
dispatch columns. These overlapping selections are not a full-suite total.

Source LG400 validation retains all15 milestones, two key callbacks and frame
SHA256 `a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.

The installed debug/release executables currently contain91f27aa and predate
clock-client6, stream and A800 changes. Both pass runtime self-tests, strict OT
startup, default-HLE1300 checks, LG400 checks and clean-stage package audits.
All five protected installed user files are unchanged. Firmware/reference inputs
are excluded from clean packages and commits. Rebuilding current executables
and repeating package checks remains pending.

Next: model the observed channel6 ADC request, verify the integrated reset and
native menu keys, then rebuild both executables. A current fresh-reset run is
in progress. The saved UI interrupt frame at7848 resumes original pixel drawing;
there is no evidence of a remaining5011 startup wait at that point.
Evidence and HLE details: [handoff](docs/ot715-resume.md),
[sound stream](docs/ot715-dsp-stream.md), [silent endpoint](docs/ot715-sound-endpoint.md),
[stop/release](docs/ot715-dsp-stream-stop.md), [serial](docs/ot715-async-serial.md),
[sound cleanup](docs/ot715-sound-cleanup.md),
[baud field](docs/ot715-serial-baud.md),
[offline sleep](docs/ot715-offline-radio-sleep.md),
[activation clock](docs/ot715-activation-clock.md),
[factory checksum](docs/ot715-dsp-factory-block.md),
[action timer](docs/ot715-action-timer.md), [flash](docs/ot715-flash.md),
[display](docs/ot715-display-input.md) and [keys](docs/ot715-ui-keys.md).
