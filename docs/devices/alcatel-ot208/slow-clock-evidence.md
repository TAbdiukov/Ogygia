# Slow-clock frequency request

**CONFIRMED runtime:** after the first native frame observer and both bounded
debug-cache windows, the active unlocked run writes halfword `1FFF` to
`80200220` at `0819C6CA`, at62,990,205 instruction admissions. The external
capture is `runs/cold-unlocked-debug-windows-20261102`. The firmware has one
rendered frame and no accepted native host-key event at this checkpoint.

## Manufacturer and family evidence

The [MT6223 Rev2.10 manual, section7.2, pages269–272](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=269)
identifies a slow-clock frequency-measurement unit. It measures a32kHz crystal
against the reference clock before entering pause mode; its overview names
the13MHz reference. This is a clock measurement, not an ADC conversion or RF
calibration result. The relevant exact halfword ports are:

| Address | Name and documented role |
| --- | --- |
| `80200218` | `SM_CON`, write-only; bit0 starts frequency measurement, bit1 starts pause |
| `8020021C` | `SM_STA`, read-only; bit0 measurement requested, bit1 measurement complete |
| `80200220` | `SM_FM_DURATION`,16-bit read/write measurement duration |
| `80200224` | `SM_FM_RESULT_M`, read-only upper10 bits of measurement result |
| `80200228` | `SM_FM_RESULT_L`, read-only lower16 bits of measurement result |
| `8020022C` | `SM_CNF`, configuration including completion interrupt enables |

The public family header
[l1d_reg.h, lines1825–1845](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L1825)
corroborates the frequency start/status/result fields and the same SM offsets.
Its [FM_DURATION defaults](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_rf.h#L1066)
include8191. These descriptions do not establish this board's physical
oscillator phase/frequency, precise counter edge convention, a new measured
result or a completion time for the current request.

## Native request provenance

**CONFIRMED raw:** helper `0819C6B0..0819C704` first tests the native pending
byte at `FAD0`, sets it to1, invokes its preceding native helper, and reads
the external ROM halfword `0826DBEA=1FFF`. It then performs:

| PC | Exact operation |
| --- | --- |
| `0819C6CA` | H16 write `1FFF` to `80200220` |
| `0819C6D0` | H16 read of `80200218` |
| `0819C6D2` | OR the control word with1 |
| `0819C6D4` | H16 write of that frequency-start request to `80200218` |

It returns without polling status or consuming a new measurement. Original
reference C `sub_19CBC0`, lines441227–441250, supports this sequence. The
complete helper and literals have SHA-256
`252ee563ddf747e3a4f299f49d9db29760b1c24b037dbebc92a75b7186a3814e`.
The native caller's BL at `0819C734` saves `0819C739` at `SP+04`. The
captured outer return at `SP+44` is `080EF05B`; SP is `40005C2C` in this run.

**UNKNOWN:** physical readback of write-only `SM_CON`. The raw firmware
deliberately uses a read/OR/write sequence, while the selected manual gives
no physical value for the read. This contradiction is preserved explicitly.
It does not justify treating a request-shadow value as hardware status.

## Implemented strict boundary

`SlowClockFrequencyRequest` stays dormant during the earlier bootstrap
duration0 policy. It activates only for the exact new native duration write,
requiring the verified external unlocked image, unchanged live helper,
caller prefix and source halfword, the bounded SRAM frame and both saved
returns, native pending byte1, and exact PC/width/value. Immediately after
that write, it invalidates all old status/result reuse at `21C/224/228`.
It never falls through to the earlier seed's ready flag or result.

**EMULATOR POLICY:** an optional explicit `known_control_request` callback
permits exactly one request-shadow echo1 at `0819C6D0`, using an already
actually MCU-authored control request1. Without that callback, or when it
supplies any other value/type, the write-only read stays diagnostic. The
following start write must be1 at `0819C6D4` in the same guarded frame and
must follow that scoped read. The callback is rechecked before accepting the
store. No pause bit or other control request is accepted.

The component records the duration/start and can expose the actually written
R/W duration. Every new status/result read remains diagnostic before and
after the start. It supplies no busy/completed status, measured frequency,
elapsed-time completion, IRQ or pause behavior. The physical counter/clock
contract requires further evidence if the guest actually needs it.

API:

```python
SlowClockFrequencyRequest(
    firmware_data,
    memory_read=ordinary_memory_read,
    known_control_request=lambda: board.config[0x80200218],
)
```

The callback is optional and has no fallback. Board routes the component's
`read_override(address, width, pc=..., sp=...)` and
`write_override(address, width, value, pc=..., sp=...)` before the legacy seed
owner. `outputs_invalidated` and `snapshot()` expose the new request boundary.
No boot history is replayed and no initial bootstrap result is changed.

Validation:41 checks pass with the external unlocked package configured.
The real request tail executes its actual duration write, single scoped
control read and start write, then returns normally without receiving a new
status/result or interrupt. Negative checks cover changed source/caller
code and literals, caller frames, missing request-shadow policy, wrong or
pause-selecting prior request, types/widths/values/order and repeated requests.
Status/result reuse is rejected immediately after the new duration write.
Full-machine continuation is separate from these component checks. The later
fresh run`cold-unlocked-failure-restore-20261102` confirms phase`requested`,
one actual start request and invalidated old outputs at63,148,761 admissions;
it reaches the separate frame-control assertion without consuming a new slow-
clock status/result or receiving its completion IRQ. Changes
remain uncommitted under the user's milestone freeze.

## Counter relation and a possible nominal digital model

The selected MT6223 manual identifies the measurement ports and reference
clock but omits the detailed terminal-count relation. A related manufacturer
[MT6205B Rev1.03 manual, section8.2.2, page162](https://manuals.plus/m/914fc12ecb8a1f280213707e880a18e5b3bde5db0b5a5ac285c3170b3f32c04b)
describes two simultaneously zeroed counters. The slow counter measures
`2 * (N + 1)` periods of32768Hz for duration field N; the fast counter counts
the13MHz reference. A start sets request and clears complete; the terminal
event latches the fast count, stops the counters, clears request and sets
complete. These are **CONFIRMED related-part documentation**, not a direct
MT6223 timing trace. The selected part's edge ordering and synchronizer phase
remain **UNKNOWN**.

**STRONG INFERENCE for the selected image:** the same two-cycle relation is
corroborated by two independent supplied-firmware behaviors. Duration0 in
the native startup routine accepts a result strictly between650 and950;
two nominal slow periods correspond to approximately793.46 fast cycles.
The runtime completion arithmetic is centered near6.5million cycles for
duration8191, consistent with a half-second window. A single-period reading
would predict3.25million, which produces a wrapped, unusably large scale
under the native arithmetic. Available family source
[pwic.c, lines653–692](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/src/pwic.c#L653)
also uses duration0,13MHz calibration and that acceptance range.

An explicit nominal virtual-board counter could therefore derive:

```text
slow periods = 2 * (8191 + 1) = 16384
window       = 16384 / 32768 = 1/2 second
fast count   = 13000000 / 2 = 6500000
```

This would be a digital result derived from selected virtual clock sources,
not an observed physical crystal frequency, ADC output or RF measurement.
The [existing clock-domain policy](clock-domain-evidence.md) uses32 admission
units per nominal quarter-bit, with the latter treated as13MHz/12. On that
same rational time base, this window spans `52000000/3` admission units; the
first whole-admission deadline would be17,333,334 after the trigger. The
rounded34667-unit GPT tick must not be silently substituted for the exact
reference/qbit ratio. No CPU instructions-per-cycle estimate is required.

Such a model still needs an explicit virtual phase and rounding/edge policy;
the authentic handset's edge convention is not recovered. It would reset its
own request/result epoch on each actual native start, with pending status
until the derived deadline, then latch a new high/low pair. It must never
reuse the initial bootstrap seed or directly write the guest's completion
globals. No counter result, deadline or completion has been enabled by this
research; the implemented request slice remains strict on all outputs.

## Native asynchronous completion and remaining interrupt uncertainty

**CONFIRMED raw and captured RAM:** initializer `0819CA70` configures native
logical interrupt6 and installs callback `0819CACC`. The live native inverse
map at `E5D8+6` contains5; the hardware5 IRQTABLE entry holds callback
`0819CACD` and its native ROM description pointer. In the captured controller,
hardware5 is unmasked and IRQ_SENS bit5 is1, selecting a level-sensitive input.
No mapping is seeded by the emulator.

The callback reads `SM_STA` at `0819CAD0`, tests complete bit1 and, when set,
calls the native completion consumer `080F0E7C`. Its normal branch reads the
high result at `080F0E8E` and low result at `080F0E90`, combines them and stores
the actual word to `FACC`. It then computes scale `FAD8`, releases its native
clock-inhibit request, clears guest pending byte `FAD0`, and sets the native
completion flag at `FAC0`. The next frame's ordinary native logic can use
these globals for pause duration calculations. The emulator should expose
only modeled registers/interrupts and let this native code perform those RAM
updates and scheduler effects.

The real completion prefix implements the following unsigned32-bit arithmetic,
where M is the newly read result:

```text
FAD8 = (0x25D39 - 6 * (((M - 6497000) mod 2^32) >> 8) - 16) mod 2^32
```

The decompiler's constant assignment is disproved by the raw instructions.
An isolated execution of unchanged external code `080F0E8C..080F0EB0` with
explicitly hypothetical counter values confirms:

| Hypothetical M | Native stored FACC | Native scale FAD8 |
| --- | --- | --- |
| `3250000` | `3250000` | `4194535025` |
| `6497000` | `6497000` | `154921` |
| `6500000` | `6500000` | `154855` |
| `6500001` | `6500001` | `154855` |

This experiment validates consumption arithmetic, not an authentic result.
External report:`research/slow-clock-contract-proof.json`. No reference C
was compiled and no source model result was enabled.

**UNKNOWN:** how the physical SM interrupt withdraws. The inspected selected
and related manuals do not establish a clear-on-read action for the status
or result words. The native callback has no explicit peripheral-clear write;
generic CIRQ end-of-interrupt is not proof that the device level deasserts.
An IRQ pulse width, status-read clear, result-read clear or permanently held
device level must not be inferred from the mapping alone. A future nominal
counter policy needs this separate bounded interrupt contract before claiming
the asynchronous native completion path works.
