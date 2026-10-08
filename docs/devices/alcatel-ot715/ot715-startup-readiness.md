# OT-715 startup service waits and host cost

This page records October 5 measurements at the configurations stated for each
trial. Its scale-1 work allowances and diagnostic totals are historical. The
current scale-1/2 profile and bounded elapsed input policy are described in
[ringtone pacing](ot715-ringtone-pacing.md) and [current status](../../../OT715_STATUS.md).

## Fresh-reset evidence, October 5

These measurements execute the external KK188451 image (SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`)
from PC/time zero, with the local SIM inserted and isolated writable NOR.
The origin excludes executable/image loading. Guest seconds are the current
compatibility conversion, phases times `3/5200`; they are not an electrical
ARM clock measurement. Captures and machine-readable reports are ignored under
`artifacts/devices/alcatel-ot715/startup-readiness-20261005/`.

One normal-window run with passive original-code probes measured:

| Stage | Guest seconds | Host wall seconds |
| --- | ---: | ---: |
| First nonuniform LCD output | 3.775 | 7.634 |
| Startup audio requested | 5.738 | 12.866 |
| Native startup audio completion | 8.790 | 17.694 |
| Seven-frame startup animation ends | 8.825 | 17.749 |
| Native Home visibly rendered | 24.531 | 48.428 |

The run used 47.516 process CPU seconds. The supplied real-phone observation
is roughly two seconds blank, three seconds of animation/audio, and about one
second to Home, with overlap. Both modeled elapsed startup and host throughput
are wrong in this capture. The three-second score is not the total boot time.

The actual LCD images confirm the reported clock: it appears before the
startup score and again after the first animation. Native descriptors pass
through pending classes 5, 6, 7 and 9, then state23/class11 repeats phone
artwork before state25/class12 Home. The explicit `DA23E8` waiting-view entry
was **not** reached in this run. Absence of that hook does not prove absence
of clock artwork. No image is hidden or substituted by the host.

## Late native readiness producer

**CONFIRMED:** `D13AD8` publishes masks to halfword `030E4458`; `D13AEC`
clears its argument mask. `D13A44` snapshots it, clears transient bits `0E00`,
and dispatches the saved mask to providers. Provider13 at `CF99C2`, among
others, requires `(mask & 7C) == 7C`. Its native availability publication at
`D0B044` remains delayed until bit08 arrives. Original manager replies6 mean
unavailable, and the original UI retains/repeats pending artwork.

Bit08 comes from original `D111B8 -> D13AD8` when the cold SIM/file-cache
chain reaches its terminal zero opcode. In this run it arrived at phase40960,
23.631 modeled seconds / 47.625 host seconds. The manager at `030D6DEC`
had initialization state0, queue count0 and queue pointer0; this was not the
separate `D136EC/D10250` queued-refresh path. In particular, bytes at manager
`+2A0` belong to the next provider object, not the initialization-state field.

Observed incoming native opcodes include `5243`, `521D`, `5215`, `5216`,
`521B`, `5211`, `520F`, `521C`, `5213`, `5212`, `5217` through `521A`,
`521E`, `5210`, more `5243`, `521F`, then zero. The raw jump table at
`D1113C` preserves incoming R1 for cold states0/1/5. The terminal chain and
notification execute natively; neither a provider reply nor readiness bit
is supplied by HLE.

Cold baseline NOR required 6,974 original delayed word programs. A separate
PC/time-zero process loading only naturally saved NOR still required 5,249
programs and reached Home at 24.380 modeled / 38.621 host seconds. First-time
formatting alone therefore does not explain the long startup. Flash command
completion, original settings and protected resources remain unchanged.

The local SIM byte cadence is still a provisional peripheral model. Original
`CF0BC0` supports a multi-byte count, but `C24D8A` uses distinct ATR/procedure
and bulk modes. Increasing FIFO depth without verifying their boundaries
could deliver bytes into the wrong T=0 phase. No baud rate or unconditional
SIM success was inferred from this observation.

## Host attribution and separate timing experiment

A deliberately expensive full-boot profile recorded 51.7 million Python calls.
Of 80.5 profiled seconds, MMIO reads and writes consumed 24.4 and 17.2 cumulative
seconds; bounded history recording accounted for 12.5, context construction
8.4, LCD writes 8.5 and NOR overlay restoration 3.9. These nested cumulative
times must not be added. The run is attribution evidence, not release speed.
Frequent counted IRQ-gate accesses dominate the routed read count.

The compact history implementation retains original PC/CPSR/time/width/value
as immutable tuples and materializes dictionaries only for an observer,
enabled trace or warning. Unknown MMIO, polling limits and original device
transactions remain strict. Whole-phone comparison results belong in
[host performance](ot715-host-performance.md), separately from microbenchmarks.

In elapsed mode a slow host can advance several peripheral phases for one
CPU-work quantum. The now-default `--elapsed-work-pacing` policy bounds
ordinary catch-up by existing fractional CPU opportunities while allowing
independent devices to progress during genuine waits/sleep. One fresh trial
reached Home at **5.461 modeled / 72.032 host seconds**. Audio began at
1.621 modeled / 14.076 host seconds and completed at 4.673 / 56.866.
That historical trial improves the modeled timeline while making the real-time
display/audio experience slower; it did not independently justify promotion or
solve host throughput. Modeled seconds are time inside the phone; host seconds
are actual waiting time measured by the computer. A 5.461 / 72.032 result means
the phone's modeled 5.461-second boot took about 72 real seconds. Bounding
catch-up restores CPU/peripheral balance and responsive keys; it does not make
host instruction execution faster and can stretch animation on a slow host.
The later [game starvation reproduction](ot715-game-responsiveness.md)
establishes the correctness reason for promoting the bound.

Guarded original-load host batching is now enabled on the supported OT path
after whole-phone equivalence/speed checks; `--no-native-irq-gate` disables it
in the measurement tool. It changes no CPU work allowance or peripheral deadline. See its
[guard contract](ot715-native-irq-gate-read-filter.md). Unsupported selectors,
source bit8000 and unknown reset values remain explicit blockers. No physical
CPU frequency follows from a throughput experiment or GSM frame timing.

## Timer0 domain and native wake ordering

**CONFIRMED original instructions:** the Thumb veneer at `03C41520` reaches
copied `00008AEA` (raw image offset `50FC72`). Between critical-section entry
and IRQ unmask, it reads halfword `0600900C`, writes `counter - 3 * delay`
to halfword `06009014`, and enables comparator B at `06009000`, retaining
the original control masks. Native SIM continuations at `C21E7E` and
`C21EC6` request delay15; the partial-transmit path at `C24E6A` requests30.
The timer0 IRQ handler `C25B48` reads status bit4 at `06009004`, disables
that comparator and calls `C21EF2`; its retained original packet is sent
through native `C3A70C`. This is a peripheral continuation rather than the
timer1 CPU-calibration consumer. The delay arguments' absolute units and
the physical timer0 source/prescaler are **UNKNOWN**. Multiplication by3
does not independently establish milliseconds, a CPU clock or a divider.

The elapsed implementation previously advanced all three compare timers from
CPU-work quanta, even when independent board time advanced during a wait.
`timer0_board_clock: true` is now the **default compatibility policy**.
It selects existing board-phase time for timer0 only, retaining
the existing one-decrement count policy; timer1 calibration and timer2 remain
on CPU-work time. No new rate, prescaler, selector encoding, reset value or
PLL flag is supplied. Elapsed catch-up clips at the next unlatched timer0
compare cause before advancing peripherals. Masking retains the cause;
reading does not acknowledge it or advance time; normal native disable/rearm
still controls acknowledgement. Snapshots distinguish the timer0 domain and
its accumulated source ticks from the timer1/2 `compare_ticks` work total.
The setting and fractional work state round-trip through save states; a
different selection rejects before replacing the live phone. Older version2
work-domain archives without the new field require an explicitly matching
`timer0_board_clock: false` profile; they are never silently retimed on load.

Two explicitly marked runtime diagnostics preceded this implementation:

- `timer0-board-diagnostic-window/measurement.json` changed only timer0's
  domain. It stopped at 2.729 guest /5.866 host seconds on the former host
  SIM-presence predicate in DSP audio wake. This is a **rejected boot trial**.
- `timer0-board-native-wake-window/measurement.json` also removed only those
  two host-presence predicates in `validate_wake` and
  `validate_radio_after_wake`, retaining the card backend and every original
  packet, source, clock, generation and lifecycle check. Function hashes and
  exact substitutions are recorded in `stages.runtime_override`; the ignored
  wrapper is `diagnose_timer0_board_native_wake.py`. Source hashes alone do
  not identify these earlier runtime overrides.

Both paths are beneath the capture directory stated above. The second trial
executed native `CB44 -> 14122`, with original return address `CB49`, before
radio activation, despite a physically inserted local card. Its direct queue
producer/classifier and mutable DSP state establish that the former host-card
condition was too narrow. The production correction uses exact native code
and awake-state guards; see [native wake evidence](ot715-no-sim-dsp-startup.md).
Action7, audio STOP and RELEASE guards remain intact. It does not add a
universally successful DSP response or bypass original SIM/file initialization.

That single instrumented successful trial measured:

| Stage | Guest seconds | Host wall seconds |
| --- | ---: | ---: |
| Startup audio requested | 2.997 | 5.707 |
| First genuinely nonblank captured LCD | 3.162 | 5.991 |
| Native startup audio completion | 6.048 | 10.153 |
| Startup animation ends | 6.166 | 10.373 |
| Original cold-SIM readiness bit08 | 7.422 | 15.500 |
| Native Home visibly rendered | 7.951 | 16.423 |

The original score still spans5290 phases (3.0519 compatibility seconds).
One audio wake, subsequent native radio activation, eight data frames and
one START/STOP/RELEASE/cleanup sequence completed, along with the original
89-APDU card/file chain to Home. This result identifies a causal timing-domain
lead, not a physical-frequency measurement or a release performance benchmark.
Repeated uninterrupted finalists, batching checks, audio/UI synchronization,
games and native persistence remain necessary validation of this policy. It
still exceeds the approximate real-device total and does not prove
the clock artwork has disappeared.

## Repeated independent-timer0 trials

Two quiet actual-window fresh resets, with the supported native helper,
isolated baseline NOR, inserted SIM, work scale1 and slice divisor1, measured:

| Stage | Run1 guest / host seconds | Run2 guest / host seconds |
| --- | ---: | ---: |
| Audio begins | 2.757 / 4.855 | 2.798 / 4.628 |
| First nonblank | 2.894 / 5.122 | 2.908 / 4.866 |
| Native audio completion | 5.808 / 9.191 | 5.850 / 8.941 |
| Animation ends | 5.869 / 9.369 | 5.880 / 9.009 |
| Visible native Home | 7.542 / 14.813 | 7.532 / 14.506 |

These reports are `candidate-timer0-official-window-1/2` beneath the ignored
directory above. They record source tree
`8d08846d45f4f11e59e46d595a54bba60ff959b0114ba30fce5471f233a96d60`
and helper `120d6b81cfc0dc2db9093110058993d484b5561b0986e30becfa281770539889`,
unchanged during each run. Instrumentation and frame dumps were disabled.
The score, eight data packets and original action7/STOP/RELEASE/cleanup
sequence remain unchanged. These precede the later sound-ordering fixes.

Two deterministic resets of the same source reached Home at5.501538 guest
seconds in30.534/31.592 host seconds, with identical private CPU banks,
mapped memory/NOR and canonical startup PCM to the preceding work-domain
default. The independent domain primarily fixes elapsed peripheral lateness;
it is separate from the proved host callback reduction.

A fixed-intended-rate trial with divisor2 reached9.2625 guest /9.776 host
seconds. This significant guest-time sensitivity demonstrates residual
batching/scheduling effects. It is not a valid physical clock estimate or
a reason to promote a smaller batch at that checkpoint. Its default allowance
was 1,000/6,000 requested instructions and divisor 1; neither the three-second score nor the shortened
SIM wait establishes MHz. Complete-boot bisection still lacks a monotonic
residual, and no exact physical frequency was inferred.

## Final diagnostic configuration, October5

The requested collection configuration enables both `timer0_board_clock` and
`sound_diagnostics` by default. It includes the native pending-START1918 and
command-transport-readiness corrections. Two optimized-Python actual-window
fresh resets, with baseline NOR, inserted SIM, scale1/divisor1, no detailed
traces, no committed-instruction meter and no frame dumps, measured:

| Stage | Run1 guest / host seconds | Run2 guest / host seconds |
| --- | ---: | ---: |
| Audio begins | 2.900 / 8.471 | 2.660 / 4.919 |
| First nonblank | 2.982 / 8.969 | 2.823 / 5.179 |
| Native audio completion | 5.952 / 16.889 | 5.712 / 9.476 |
| Animation ends | 5.940 / 16.877 | 5.709 / 9.472 |
| Visible native Home | 7.722 / 24.250 | 7.493 / 15.219 |

Home's host median is19.735 seconds with a wide15.219–24.250 range;
process CPU time at Home is23.047/15.219 seconds. Loading is separate,
0.587/0.617 seconds; the measurement origin is first PC0 execution. No
other emulator/test/build worker was run concurrently, but background host
activity and clock/thermal variation were not controlled. Do not discard the
slower run or attribute this variance to an unmeasured antivirus cause.
The preceding work-domain window reached24.433 guest /29.082 host seconds,
but it is a different-source single run, not a paired performance benchmark.
The callback-filter equivalence/performance experiment remains separate.

Two unthrottled deterministic fresh resets reached5.501538 guest seconds in
35.600/39.472 host seconds (CPU34.625/38.734), with exactly matching private
CPU banks, mapped RAM and NOR between those repetitions. Earlier strict
sound-source identities do not match this diagnostic configuration: original
failure handling deliberately replaces non-startup requests, and transport
eligibility has been corrected. No full-state equivalence across that policy
change is claimed. All five final runs retained eight startup packets, one
original STOP/RELEASE/cleanup and the same canonical67294-frame WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.

A bounded no-SIM actual-window run completed16000 quanta without a trap. Its
RAM-only terminal observation retained depth02, stack0102 and native descriptor
`08000604`, distinguishing the original SIM warning from inserted-SIM Home's
`19000c1c`. It intentionally exhausts the Home-oriented measurement budget;
that is not a failed boot or a forced Home milestone. Audio/STOP/RELEASE also
completed. This resolves the missing terminal-view observation in the earlier
audit, without reading MMIO or changing guest state.

Reports are `final-diagnostic-window-1/2`,
`final-diagnostic-deterministic-1/2`, `final-diagnostic-no-sim-window` and
`final-diagnostic-measurements.json` beneath the ignored directory above.
Source tree SHA256 is
`5a84c5cb68d76bf745be71c7843ab42284d121d6cd89f67415fff76c6d06f7c9`;
the helper hash is the same120d6b81… value stated above. Every run verified
unchanged source/image identity. The native game and separate-process NOR
checks are documented independently, not counted as these quiet timing runs.

## Remaining work

The read filter's whole-phone host gain is proved separately. Recheck cold and initialized NOR, SIM
transport phases, provider notification latency, display/audio overlap and
physical menu input. The raw binary remains authoritative: several decompiled
functions in this area have incorrect constant bodies or missing arguments.
Do not replace the clock artwork, force provider availability, skip native
storage work or accelerate the score to disguise the unresolved timing.
