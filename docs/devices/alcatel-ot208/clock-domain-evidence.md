# GPT and TDMA clock-domain evidence

This audit identifies a relative timing error in the earlier bring-up settings.
It does not establish CPU frequency or show that timer interrupts caused task
starvation. The existing GPT/TDMA models already accept separate instruction
ratios. Component defaults remain unchanged; the explicit unlocked profile
selects the rounded nominal ratio after a native cold-boot experiment.
Native GUI/input acceptance remains separate from these regressions.

## Documented clocks and confidence

**CONFIRMED documentation:** manufacturer MT6223 Rev2.10 section 3.15,
[PDF pages 158–160](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=158),
defines GPT prescaler codes 0–7 as nominal 16kHz, 8kHz, 4kHz, 2kHz, 1kHz,
500Hz, 250Hz and 125Hz. All three prescaler registers reset to 4. The tables were
visually checked; some codes are missing from the extracted PDF text.
Section 4.3, [page 220](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=220),
explicitly calls 1.0833MHz the quarter-bit rate. A prescaler 4 GPT tick therefore
spans about 1083.3 quarter-bits using the documented nominal frequencies.
This relationship requires no instructions-per-cycle or CPU-frequency estimate.

**STRONG INFERENCE:** the GPT input is the 32.768kHz slow domain and prescaler 4
divides it by 32, giving 1024Hz rather than exactly 1000Hz.
[Section 8.2, page 278](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=278)
names 13MHz and 32768Hz as the two major time bases. Family
[`gpt_hw.h`, lines 150–158](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/include/gpt_hw.h#L150)
names the prescaler settings divide2 through divide256; family
[`gpt.c`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/src/gpt.c#L794)
calls the divide32 setting 1kHz. Figure 70 does not explicitly identify the GPT
source tap, so the exact 1024Hz interpretation is not promoted to CONFIRMED.
It must not be silently conflated with the nominal 1kHz experiment below.

The inspected manufacturer PDF has SHA256
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
Physical oscillator calibration, instruction throughput and the precise GPT
source tap on this handset remain **UNKNOWN**.

## Native configuration

**CONFIRMED raw:** in the external ALNL1 unlocked ROM, `0818FA84/86/88` load
repeat=1, period=9 and timer=1 before calling `080E37C8`. Its store at `080E37D4`
writes the supplied period directly to `80100004`; there is no subtract-one
translation. Prescaler helper `0818FABC` accepts codes 0–7 and stores the selected
code at `0818FAFE`. No alternate GPT source selector was established in this path.

The external `live-unlocked-cal-setup-20261102/diagnostic.json` capture at
62,989,912 admissions has GPT1 control `C000`, period9 and all three prescalers4.
The unlocked ROM SHA256 is
`bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9`.
The initializer bytes `0818FA60+3E` have SHA256
`f28c7f8565a4e2966d6c479b4ab72f5971e901a74e4a2293709ba74c7e27cc0a`;
the period helper `080E37C8+32` has SHA256
`8ffb3c4c43167dad4c62f2e534bdf27f1c4c8c01ddf435b068296b0cd8055445`.

## Rejected ratio and explicit experiment

**DISPROVED hypothesis:** one prescaler 4 GPT tick and one TDMA quarter-bit
represent the same elapsed time. Earlier settings used 32 instruction admissions
for each. That 1:1 domain ratio contradicts the documented nominal frequencies
by approximately 1083.3 times. Relative power-of-two GPT prescaling was consistent;
the inter-domain ratio was not. This finding does not prove a scheduler failure
or justify changing guest state, interrupt status or task priorities.

**EMULATOR POLICY, explicit unlocked profile:** retain 32 admissions/qbit
and use 34667 admissions/GPT tick at prescaler 4. Treating the nominal qbit rate
as 13MHz/12 and GPT as 1kHz yields 34666⅔ admissions/tick; 34667 is an explicit
integer rounding, approximately 9.6 parts-per-million longer. It does not claim
physical CPU timing or resolve the exact 1024Hz possibility.

The cold run `cold-unlocked-nominal-clock-20261102` reached a new native EINT7
registration path at `080DD242`, rather than the earlier calibration boundary.
At that stop the parent recorded 24 task creations, 17 validated task dispatches
and one successful native MMI-queue send; no matching receive or GUI-key
transition was accepted. This is bounded native progress, not proof that the
earlier ratio caused starvation. The active `profiles/ot208-unlocked.toml`
now selects `instructions_per_tick=34667` and `tdma_divisor=32`.
The component/profile-class defaults remain 32, and an explicit timing override
can reproduce historical captures.

| Interpretation | GPT tick at prescaler 4 | Period9 in quarter-bits | Period9 in admissions |
| --- | --- | --- | --- |
| Rejected earlier 1:1 ratio | 1 qbit | 9 | 288 |
| Nominal 1kHz, before rounding | 1083⅓ qbits | 9750 | 312000 |
| Explicit rounded nominal policy | 1083.34375 qbits | 9750.09375 | 312003 |
| Inferred 1024Hz alternative | 1057.942708… qbits | 9521.484375 | 304687.5 |

The current 4999 inclusive wrap gives 5000 qbits/frame. The rounded nominal
period9 therefore spans 1.95001875 frames, close to the nominal 1.95 frames.
All ratios use the shared admission clock only as a deterministic scale.

## Validation scope

`tests/test_ot208_clock_domains.py` exercises the existing GPT and TDMA models
together with those explicit ratios. It checks the period9/frame relationship,
all eight prescaler deadline ceilings, fractional phase across repeated periods,
independent channel periods and the free counter, and deferred reload after
one TDMA frame. Component defaults remain 32 for historical regressions.
These tests establish model timing relationships, not native scheduler, GUI,
host-key or physical handset acceptance.

Validation: all 13 cross-domain tests pass. Together with the existing GPT and
timer-delivery suites, 48 tests pass. No firmware-dependent checks are involved
in this component validation; native cold-boot results are recorded separately.

## Device time during verified native IDLE sleep

**CONFIRMED raw/primary:** native IDLE writes SLEEP_CON`3` at `40000F10` on its
deep-idle path, or`1` at `40000F16` on its fallback path. There is no WFI
instruction in this tail. Primary printed page281 defines SLEEP_CON bit0 as
MCU stop and bit1 as AHB stop, with MCU/AHB clocks resumed by an interrupt
request. This is distinct from its unsupported DSP stop bits and AHB-only
bus-request wake behavior.

Native LockIRQ at `40000E08` saves CPSR and masks I/F before the request. After
the store, the firmware continues through `40000F12/18` and restores CPSR via
`40000E28`. Wake eligibility must therefore be independent of the CPU I bit:
the existing CIRQ can have an eligible unmasked request while architectural
exception entry is still masked. The firmware must resume to restore its own
flags before normal CPU IRQ delivery. The machine neither skips those
instructions nor acknowledges a source during wake.

**EMULATOR POLICY:** the prepared sleep boundary separates two clocks:

```
instruction_clock = pre-instruction CPU admissions
device_clock      = instruction_clock + sleep_elapsed_ticks
```

During ordinary execution the additional offset is0 and the existing ratios
above are unchanged. After an exact guarded native sleep store commits, the
CPU remains at its first post-store PC and executes no guest instructions.
The machine advances the peripheral offset only to an existing positive GPT
or TDMA deadline, processes its actual modeled device events and repeats until
the actual CIRQ reports an eligible request. It does not consume the remaining
CPU admission budget, create an interrupt, invent a peripheral result or claim
a physical CPU cycle rate. A missing modeled wake deadline stays diagnostic.

GPT, TDMA and the timestamp port now use that same device clock. Selected
nominal ratios are still34667 ticks/GPT tick and32 ticks/qbit in the active
profile; MCU clock-selector writes do not silently recalibrate them. Existing
TDMA validation boundaries, pulse edges and ADC timing notifications occur at
their actual model deadlines during sleep. Pending host contact IRQs are
published before searching later deadlines, so an already-arrived contact can
wake without an artificial extra time jump. The native interrupt map remains
firmware-owned.

Wake changes only the host sleep state. CPU I masking remains authoritative
for architectural IRQ entry; native CPSR restoration executes before the
normal exception vector when necessary. CIRQ pending/level/active/EOI state
is preserved. Diagnostics expose `instruction_admissions`, `device_clock_ticks`
and `sleep_elapsed_ticks` separately. Existing TDMA event records retain the
field name`instruction`, whose value is now the source device-clock tick;
CPU admission traces still report their own admission count. This distinction
matters after the first sleep interval and is not a physical timing claim.

The Board's SLEEP_CON read convention is explicitly a **native request-shadow
policy**, not physical status readback. Primary SLEEP_CON is WO. The model
retains a historical native request1/3 until firmware changes it; it does not
claim a physical read value or hardware autoclear. The actual IRQ code at
`0812702C..32` reads that shadow, ANDs with`FFFC`, and writes0 when only the
known MCU/AHB request bits were selected. The sleep controller itself supplies
no register read value. This policy does not establish other sleep, lock,
DSP-stop or bus-request behavior.

Read-only review found a queued-contact ordering gap and it was corrected
before the new regression: the pending contact is published before device-time
fast-forward. After that change,37 configured checks in
`test_ot208_sleep_device_clock.py`, `test_ot208_deadline_reschedule.py` and
`test_ot208_clock_domains.py` passed, including the real unlocked TDMA
constructor, native CPSR unmask/IRQ entry, unchanged CPU budget, exact wake
deadline, already-pending/queued-contact zero-time wake, masked-source rejection
and no-deadline diagnostics. Exact native sleep admission has separate guarded
component tests. Full source cold-run and GUI acceptance are separate from
these timing checks.

**CONFIRMED controlled continuation:** the held native IDLE request subsequently
sleeps for87,323 device ticks and wakes from an actual TDMA CIRQ line1 request
at device tick70,008,192. Native code restores CPSR and enters its normal IRQ
path. It stops at the next unsupported recovery fence `40000F7E`, with
69,920,908 CPU admissions and70,008,231 device ticks; their difference is the
same87,323 sleep ticks. This confirms that one guarded sleep/wake interval,
not a whole fresh source boot, physical sleep latency, or Home/input milestone.

The subsequent fresh source run independently reaches the same recovery PC
with69,920,903 admissions and70,008,231 device ticks, hence87,328 sleep ticks;
its actual CIRQ wake remains70,008,192. Five fewer trap/retry admissions before
sleep are compensated by five more sleeping ticks before the same real device
deadline. This confirms the separation of the two virtual counters through
that cold stop; the recovery read itself still requires its separate guard.
