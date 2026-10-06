# OT-715 native action countdown

The OT compatibility frame device includes a second, independent countdown at
`06006014/06006018`. It releases original frame-scheduled actions, including
the DSP initialization action needed before the sound service can accept UI
playback requests. It does not invoke a guest callback or manufacture a UI
reply. The strict OT profile supplies no completion, and LG W5200 does not use
this device.

## Evidence and register contract

Copied addresses were verified against the external image with SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Their raw file offset is `00507188 + copied_address`.

**CONFIRMED:** native programmer `8716` consumes dirty flags at
`0308504C/4D` and uses the action queue at `0308503C`. Its head index selects
a 12-byte record in `03084E00`. For the observed normal mode, `874E` subtracts
one from the record's delay. Mode one at `03085044` skips that subtraction.
Stores at `877A/877C` write low then high halfwords to `06006014/06006018`.
An empty queue writes low zero and high `8000`.

**CONFIRMED:** original reader `87DE` reads low/high/low, retries an unstable
pair when needed, and keeps only high bits 1:0 at `8818/881A`. The countdown
is therefore 18 bits. The implementation commits on the high-halfword write,
requires a preceding low write, and rejects unknown high bits and unobserved
disable encodings. Both halves remain readable without advancing time.

**STRONG INFERENCE:** expiry corresponds to `0600400C.bit2`. The original
source-zero handler `63F2 -> 61FA` checks this bit at `62F4`, calls the due-action
collector `8622`, and invokes the original registered action callback at
`6326`. In the observed boot that callback is `0000CA2D`, retained at
`03081148+14`. The collector produces event indices in `0308504E`, terminated
by `FF`; it removes due native queue records and reprograms or disables the
countdown itself. The bit also wakes the original frame-based software timer
worker through `BA4A`, independently of the 25-bit countdown's bit-three cause.

**TENTATIVE compatibility timing:** programmed value N expires after N+1
abstract frames, consistent with the native predecrement. It uses the existing
offline frame clock; its physical frequency and electrical timing remain
unknown. Configuration, strict-mode checks, and IRQ delivery are shared with
the [existing frame device](ot715-frame-timer.md). The new timer has separate
pending state. Rearming preserves an unread expiry; the exact empty-queue
disable cancels an unread action cause as described below. Status reads combine
its bit with existing command, reply, and software-timer causes.

An earlier hypothesis that status bits 4/5 were normal event queues was
disproved. Those paths call copied `C5C0`, which invokes error reporting through
`03C387A8`. Neither bit is generated as a normal frame event.

## Why native UI startup needed this countdown

The original UI request for service 1, operation `90`, eventually publishes
native playback event `1905`. The hardware service intentionally leaves these
requests queued while its event set is `1004`: native node `101E` is disabled
and notification bit one is masked. Set `1005` enables it. This was not a lost
scheduler wake or a missing fabricated playback-success reply.

The native sound component receives valid timer event `1922` at `03C0531C`,
then queues a selector change through `03C052F0 -> 03C1E210`. When that request
is accepted, the original code remains in state six and waits for event `1916`.
The latter's handler, `03C043B2`, calls `03C043A2` to restore set `1005` and the
saved next state. The `FFFF` timer slot after `1922` is normal successful
consumption, not evidence of a rejected event.

The selector queue cannot run before its native ready transition:

1. `03CC7BDC` schedules action eight for frame+3. Its native countdown record
   contains remaining two after programming.
2. On countdown expiry, the unchanged action collector and `CA2C` dispatcher
   select table entry `00031FB0`: event eight, mode zero, target `03CC7CE1`.
3. `03CC7CE0` publishes original DSP command `045D,0004,03FE,A000` and queues
   completion callback `03CC7CD9`.
4. That callback reaches `03C1E1D6`, which enables the selector queue. Its
   original completion callback `03C02E78` publishes event `1916`.

The previous implementation retained countdown registers as static shadow
values. Native writes of two/zero therefore stayed unchanged indefinitely and
action eight never ran. In a real-reset probe with the countdown model,
`action_arms=action_expirations=1`, and the firmware published the original
`045D` command at tick 1168. At that checkpoint the command was still an
explicit unsupported DSP transaction; this timer change alone does not claim
completed sound initialization, recognizable pixels, or an interactive menu.

## Regression coverage

`tests/test_ot715_action_timer.py` uses the external original image on both
Python and native hook backends. Ten cases execute unchanged `8716`, `87DE`
and `8622` through the OT machine's actual MMIO routing. They verify:

- normal and mode-one programming, including the native predecrement;
- elapsed-time-dependent readback and reconstruction of both upper bits;
- expiry status bit two without a host-written guest result;
- native action-eight collection, record removal, and empty-queue disable;
- empty-queue disable before an unread expiry, retaining the native error guard;
- unchanged instruction bytes and NOR contents.

The fixture supplies one explicit native queue record and retained register
configuration. It has no patched callback, function return or guest opcode.
It calls the native collector after observing hardware expiry; the full IRQ,
frame dispatcher and DSP publication chain is separately demonstrated by the
real-reset probe. The ten external cases passed with neither backend skipped.

Device-only tests in `tests/test_ot715_action_countdown.py` cover independent
causes, strict mode, programming errors, disable/rearm behavior, and timing.

## Rapid navigation and empty-queue cancellation

The October 4 rapid physical Down continuation exposed an incorrect unread
expiry policy. Ignored evidence is in
`artifacts/devices/alcatel-ot715/menu-sound-guard-20261004/carousel-native-panic/`.
The first passive fatal-entry capture is at tick 62744, original
`03C25118`, caller `03C38776`, task `1B20`. Later serial-transmit activity is
panic reporting, not the initiating error.

**CONFIRMED from raw bytes and the MMIO history:** source-one frame handler
`61CC` first reads `06004010=1`. Its original action programmer then writes
`06006014=0` at `877A` and `06006018=8000` at `877C`, disabling an empty queue.
Only afterward does source-zero handler `63F8` read `0600400C=4`. Collector
`8622` sees both dirty flags clear and queue head `03085040=FF`, count zero.
The original `8644..8662` bounds check returns `10002003`, which the unchanged
`630E -> C5C0` error path reports before entering the fatal handler. This is
neither a corrupt action record nor an audio/serial command failure.

**STRONG runtime inference:** the validated low-zero/high-`8000` action-disable
transaction cancels its still-unread bit-two cause. The previous device left
that cause pending after the native queue was emptied, requesting collection
of a nonexistent head. Electrical acknowledgement details remain **UNKNOWN**.
The OT-local device now clears only `action_pending` on that committed disable
and synchronizes its existing IRQ line. A low write alone or an invalid disable
does not cancel it. The later startup investigation also establishes that a
valid replacement countdown's high-halfword commit cancels its unread old
action cause; see [intermittent startup sound](ot715-startup-sound-initialization.md).
Command, DSP-response, software-timer
and frame causes retain their separate pending state. A status already returned
to the guest cannot be retracted; the collector's native error guard is intact.

Narrow regressions exercise the actual original empty-queue programmer on both
hook backends, an unread expiry followed by frame-first disable, mixed causes,
normal rearming, delivered status and malformed writes. Their explicit queue
fixture is separate from the physical-key runtime capture above.

The final focused action/countdown, native action, frame-timer and IRQ-boundary
selection passed **170 tests, zero skips** in 14.51 seconds with the external
firmware. This verifies the local correction; the rapid navigation continuation
is validated separately, without a whole-phone speed claim.
