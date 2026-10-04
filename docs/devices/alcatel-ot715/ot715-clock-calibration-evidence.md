# OT-715 clock calibration: measured ratio and physical limits

The original firmware checks a relative timer/CPU relationship. It does not
reveal an absolute ARM frequency. Passing the short native check with zero or
few emulated timer counts is not enough to validate a proposed instruction
budget or a five-second boot.

Evidence below uses the external six-MiB KK188451 image with SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical code address `03A00000 + offset` denotes the raw byte offset;
copied code `60C8` comes from raw `50D250`. The C representation helps locate
callers, but its fixed `FFFF` baseline and `noreturn` propagation are artifacts.
No C was compiled, no clock table was recovered from the erased directory,
and no production timing policy changes are introduced by this investigation.

## Original calibration and callers

**CONFIRMED from raw instructions:** bootstrap calls `03C1C174(1)` at
`03C1C8EC`, then initializes tag `19` clock data at `03C1C8F0 -> 03C023D4`.
Later `03C1C2F4` calls mode zero; a retry can call it again at `03C1C310`.
The later routine does return through `03C1C344`; the decompiler's unconditional
shutdown interpretation omits the real conditional success path.

Mode one clears `8000`, then selector bits `0070` in halfword `06000000`,
and waits ten counts through `03C37A5A`. Both modes then establish timer1
control `(old & FF30) | 0080` at `06009100`, mask controller source 5, wait one
free-counter count, and call `03C41650`. The ARM/Thumb veneer loads literal
`000060C9`, so the measurement executes in **Thumb** state at `60C8`.
Afterward firmware clears enable bit `0080`, unmasks source 5 and, in mode one,
stores its actual halfword result at `030808E4`.

The original measurement is:

| Native PC | Operation |
| --- | --- |
| `60CC` | Enter the original counted interrupt gate through `2ED08` |
| `60D0/60D2` | Load timer1 base `06009100`; read its counter at `+C` as a halfword |
| `60D4..60E0` | Increment a halfword loop variable until it equals `255 + 245 = 500` |
| `60E2` | Read the same counter as a halfword |
| `60E4` | Leave the original gate through `2ED18` |
| `60E8..60EC` | Return `(first_counter - second_counter) & FFFF` |

The gate veneers ultimately use original low kernel entries `344/360`:
`060028C8` increments the modeled inhibit depth and `060028C0` decrements it.
This prevents ordinary modeled interrupt work inside the measured loop.
The compare timers' prescaler/source fields are still unestablished. Calibration
preserves control bits 4/5 and 8..15 while clearing bits 0..3, 6/7 before setting 7;
that mask is evidence of the fields touched, not their electrical divisors.
The fixed-source IRQ mask alone does not identify a timer oscillator.

**CONFIRMED arithmetic:** mode zero reads the retained halfword baseline `B`,
multiplies the new halfword difference `M` by six as a word, and accepts when
`6*M <= B+8` (unsigned upper comparison) and `6*M >= B-8` (signed lower
comparison). Failure is the original literal `10003C00`.
For example, `B=60` accepts `M=9,10,11`; `B=3` accepts both zero and one;
`B=0` also accepts zero and one. The upper bound does not wrap at `FFFF`.

**STRONG, conditional inference:** if timer1's tick rate and measured-loop
memory behavior stay constant, the expected new CPU rate is six times the
baseline rate. The directly established ratio is the timer counts for equal
native loop work; independently proving timer1's clock source is still needed
to turn that into a physical CPU-frequency claim. The current compatibility
board maps selector `0010` to six times CPU work provisionally.

## Work and cycle estimate

The loop contains six simple ALU operations and one conditional branch. It
executes exactly **3,500 original Thumb instructions**, with 499 taken branches
and one fall-through. Applying the ARM7TDMI timing tables gives **4,498 core
cycles** for the loop alone when sequential/nonsequential bus accesses are each
one clock. Counter-read latency, bus wait states and boundary sampling add
uncertainty; this is a conditional estimate, not a recovered handset clock.
See [ARM7TDMI TRM, sections 6.2, 6.5, 6.19 and 6.20](https://ww1.microchip.com/downloads/en/DeviceDoc/DDI0029G_7TDMI_R3_trm.pdf).

The [ARM product overview](https://documentation-service.arm.com/static/5eb15edd9931941038e01527)
describes a three-stage pipeline and typical 0.9 MIPS/MHz performance. That
aggregate figure does not convert every emulator instruction into one cycle
or establish OT-715's frequency. Its bus can introduce wait states.

If an independent timer1 frequency `Ftimer` and sufficiently precise nonzero
baseline were established, an approximate relationship would be
`Fcpu / Ftimer ~= measured_cycles / B`. Neither absolute input is recovered
here. The free `0600D000` counter's inferred 32,768 counts per time unit and the
GSM frame conversion `650/3` are separate domains; neither identifies
`0600910C`'s oscillator. Existing virtual phases and requested instruction
budgets must remain separate from committed instructions and host seconds.

## Table programming and later-device hypothesis

**CONFIRMED:** `03C02604` reads 22-byte clock rows from the tag `19` pointer,
normalizes the first two requested classes to their maximum, and packs three
row-selector fields into `06000000`: row bits 4..6 become CPU bits 4..6,
bits 0..2 feed the middle domain and bits 8..10 feed the third domain. Native
halfword stores clear bit 15. On the increasing-class path it writes board
control and eight memory timings before applying `06000004` and `06000000`;
the opposite path writes the selector before waiting/reprogramming timings.
`06000004` combines the selected row with the existing bit `0100` preserved.
This is consistent with ordered clock/memory changes, but reveals no MHz,
PLL-lock semantics or valid missing row contents.

The supplied later [OT-C551/C552 service manual, section 1.3](https://www.scribd.com/document/770163614/E5-L1-OT551-OT552)
identifies BBG513 with an ARM processor and separate radio/melody DSP functions,
plus external flash/SRAM and a radio frequency reference. It provides a
falsifiable family lead for DSP/ARM separation. It neither identifies OT-715's
ASIC nor gives its ARM clock, selector encoding or timer1 prescaler. Similarity
to this later handset is not evidence for assigning OT-715 those components.
The bundled device contract therefore retains ARMv4T execution compatibility,
records original silicon and Hz as unknown, and lists ARM7TDMI as a tentative
hypothesis. Unicorn's selected `TI925T` backend is an implementation choice,
not evidence that the phone contains Texas Instruments silicon.

## Startup waits and work-rate interpretation

The original stream state machine schedules action6 at the current native
frame number plus three for START-to-CONTROL and B7-to-STOP/RELEASE
(`03CD8D4E..5E`, `03CD8E16..24`). Action7 schedules the original byte-table
interval from `03CDD80C[03093E49]`; the observed index 3 gives four frames.
Those intervals are approximately 13.85 and 18.46 ms only under the inferred
`650/3` frame policy. Two-phase DSP transport is a separate provisional delay.
Neither introduces a multi-second cleanup wait. The modeled musical deadline
is the original score's 3.051888-second timeline, including its final silent
wait; see [startup sound evidence](ot715-startup-audio.md).

The GUI timer is independent of that DSP acknowledgement. Original
`03DB4B20..30` schedules `uint16(10*decoded_frame_duration)` with unit 3;
copied `AF30` converts it to `floor(13*N/6)+1` native frame counts. Original
`03DB4D72..8C` advances the seven-frame animation and requests class6 for
view2. The subsequent readiness service query and class transitions are
guest work, not a host audio-completion callback. Decoded frame durations and
the actual service responses must be observed when attributing a long stage;
an earlier countdown snapshot alone cannot identify the animation timer.

Fresh-image runs can also perform native NOR initialization. The NOR policy
completes a transaction after either two board phases or four busy status
reads followed by the next read, whichever occurs first. A completed-operation
count therefore does not establish a fixed two-phase delay per word. Compare
an uninterrupted PC-zero boot with a copied, natively initialized NOR image
before treating first-use formatting work as an ordinary handset startup
delay. Exact physical program/erase durations remain unknown.

Experimental CPU work scaling and slice subdivision preserve rational
remainders and integer device deadlines. They alter requested work per board
phase, not electrical Hz. A cooperative IRQ or device yield can commit fewer
instructions than its requested budget; each completed slice still uses the
specified phase fraction. Realtime board time can also fall behind host time
while firmware consumes a pending frame or serial cause. Requested budgets,
committed work, guest time, host time and measurement resolution must therefore
be reported separately.

## Validation and next measurement

`test_ot715_clock.py` executes the external image's unchanged comparison with
ordinary, degenerate and halfword-boundary measurements. These isolated fixtures
prove actual branch arithmetic; they do not perform physical calibration or
claim successful boot. A separate isolated fixture executes the unchanged
500-iteration measurement loop and observes all 3,500 original instructions.
The complete clock and device-contract selection passes 120 cases with the
external firmware, including 14 native calibration and 39 contract cases
(no skips). Existing reset tests observe the native counter reads,
baseline store, selector application and later comparison separately.

Rate experiments should record both actual timer reads and deltas, selector,
timer control, committed loop work, host/board time and original comparison
result. A passing zero measurement should be reported as under-resolved,
not evidence that a chosen rate is correct. Obtain a clock-domain reference or
better physical measurement before claiming MHz or additional selector rates.
