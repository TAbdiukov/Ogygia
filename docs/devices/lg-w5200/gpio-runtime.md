# GPIO aliases and the original SIM absence path

The enabled-by-default `mmio.gpio_latches` model preserves the firmware's set/clear register semantics.
This change supplies no GUI event, SIM message, guest-memory patch or replacement
firmware routine.

## Evidence and supported scope

The original generic pin helpers `sub_4F560` and `sub_4F698`, together with
`sub_4F978`, `sub_4FA0C` and `sub_4FA4C`, distinguish these register families
relative to `0x80040000`:

| Offset | Supported behavior | Evidence |
|---|---|---|
| `+0x00` | Data latch | `4FA4C` reads this value |
| `+0x10`, `+0x20` | Write-one set / clear of data latch | Opposite writes in `4F9A0`, `4F9D4`, `531CC` |
| `+0x40` | Separate sampled input; existing configured/shadow value retained | `4FA0C`; fallback branch in `53170` |
| `+0x80` | Direction / output-selection bits | `4F978`; branch in `53170` |
| `+0x90`, `+0xA0` | Write-one set / clear of direction | Generic pin configuration helpers |

The supported 16-bit bank offsets are `0x00, 0x02, 0x04, 0x08, 0x0A`, matching the generic
helpers' pin groups. Byte and word accesses retain their byte lanes. Unidentified
banks and other register families retain their prior shadows. External pin
levels and electrical loopback are not inferred. The `mmio.gpio_latches` option
can disable the aliases for comparison with
`--set mmio.gpio_latches=false`.

The actual BIF's Thumb instructions at file offsets `0x53170` and `0x531CC`
confirm the SIM driver's test and set/clear operations. Runtime addresses are
`code_base + file_offset`, where this BIF's `code_base` is `0x00FFFFF8` because
its container header occupies eight bytes.

## Disproven assumption

An independent shadow at each MMIO address is insufficient for these aliases.
`sub_5326E` configures SIM reset as output through a write to `0x80040092`, bit
`0x80`. Previously a subsequent read of direction at `0x80040082` remained zero.
`sub_53170` therefore selected sampled input `0x80040042`, which also remained
zero, and task 7 repeatedly raised reset and restarted its timers. With alias
state, it selects the data latch `0x80040002` and sees its own reset transition.

Early `0x3405` status-18 messages in older traces were subscription replays from
`sub_773B0` to new subscribers 29 and 72. They did not establish a completed lower
SIM operation or a missed GUI broadcast. The GUI was already the initial
subscriber for category 4 and still awaited the real lower-driver response.

## Recorded GPIO implementation checkpoint

`artifacts/devices/lg-w5200/gpio-runtime` records a run of the external supplied BIF with fresh
writable NVRAM, a 100000-instruction quantum and one virtual tick per quantum.
The probe ran in 200-quanta chunks, with a final bound of 1000 quanta. Observation
hooks never changed CPU registers, guest memory, queue contents or control flow.

At quantum 219, original `sub_53170` returned 1; `sub_531CC(1)` raised reset.
At quantum 225, the same original predicate returned 0. The firmware then
executed the following native queue sequence:

| Trace sequence | Original producer / consumer | Message |
|---:|---|---|
| 8948 | task 7 -> task 20 | `0x1208`, empty payload |
| 9078 | task 20 -> task 61 | `0x1402`, payload `01 00 00 00` |
| 9160 | task 61 -> task 64 | `0x3405`, payload `3D 02 00 00` |
| 12570 | GUI task 64 receives | Same original `0x3405` message |

Original `sub_DFE3C` and `sub_75BD4(2)` were observed. Bootstrap copy, clear,
vector, task and GUI assertions passed; first main and secondary LCD flushes
occurred. The main frame was still white. Status 2 takes the original SIM-dialog
path, so no `0x2313` completion or nonblank frame is claimed here.

At this early GPIO checkpoint, the next blocker was task 8's original
`sub_5515C`, waiting at
`0x01055196..0x0105519A` for bit 2 in channel 4's word at `0x080E4596` to clear.
The routine sets the channel request, flags `0x08007C3E`/`0x08007C3C`, unmasks FIQ,
and busy-waits for the original service worker. This occurs while processing
sound request 78 from the original SIM dialog path. It is a separate device/
interrupt completion dependency, rather than evidence that SIM absence failed.
The later [native audio worker](audio.md#repeated-startup-sound-during-sim-removal)
and [runtime discoveries](runtime-discoveries.md) resolve the evidenced stop
waits; they are not a current default-boot blocker.

The GPIO implementation checkpoint passed ten new alias regressions in
`tests/test_devices_gpio.py` and fourteen existing device checks (24 tests),
including original SIM reset direction
and readback sequencing, partial writes, bank independence and disabled policy.
