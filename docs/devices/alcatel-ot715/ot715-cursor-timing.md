# Native cursor cadence

The factory compatibility profile selects a half-second caret phase through
resource130C (`virtual-caret-half-second-v1`). Its byte is50, unit3; the original
converter produces109 GSM frames, approximately503.08ms. Native scheduling and
delivery add a small amount of latency. The original physical factory byte is
erased and remains **UNKNOWN**. This is an explicit virtual timing correction
for the user's fast-cursor report, not a recovered factory default or a measured
physical-handset calibration.

The GSM clock, CPU-work allowance, DSP/audio timing and key-contact protocol
retain their existing settings. Strict profiles still reject missing130C data.
Complete archives require the new `display_cursor_timing` identity; old states
must be replaced after Reset because they contain native timers and cached
factory data at the preceding cadence. Persistent NOR is separate.

## Native evidence

The November4 investigation uses the external KK188451 image, SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Raw Thumb instructions establish the following chain:

1. Native `03C31E78` selects the state-one path using byte `03092B1C`.
   `03C31E98/9C` resets its handle and calls the existing guarded130C producer.
2. `03C1FAB2` loads the unsigned factory byte. Original `03C1FAC0` passes it
   with unit3, the real event1302 packet and native timer handle to the RTOS.
   Copied `AF30` performs `floor(13*N/6)+1` frame conversion.
3. `03C31EA0..B8` toggles byte `03092B1E` between zero and one and calls
   `03C35DE0` with the new phase. This is the cursor-phase timer, not merely a
   generic refresh delay. The callback returns to this same native producer.
4. `03C35DE0` selects the active84-byte GUI descriptor. Phase one passes its
   four phase-data bytes from offsets46..49 to original compositor `03C3550E`
   in mode2; phase zero passes null phase data in mode0. The source rectangle
   comes separately from `03092B38+4..7` as width/height/x/y, including the
   panel's two hidden top rows. The unchanged native
   display submission runs before the observed return at `03C31ECC`.

The earlier `130C=01` was the smallest positive bring-up placeholder. It
converts to three frames (13.85ms), with repeated native caret callbacks
observed approximately every32 phases (18.46ms) in the deterministic `*`
editor. Host slowdown can make that excessive cadence appear less extreme.
Doubling the placeholder to02 would still give only a five-frame timer.

The global frame rate is independently consistent with
[ETSI GSM05.10 v5.0.0, clauses3.1–3.2](https://www.etsi.org/deliver/etsi_gts/05/0510/05.00.00_60/gsmts_0510v050000p.pdf):
625 quarter-bit periods per timeslot, eight timeslots per frame and12/13µs
per quarter-bit period imply60/13ms per frame, or650/3Hz. Eight emulator
phases per frame therefore imply5200/3 phases/second. That specification
does not define a text-cursor period or OT-715 ARM frequency. There is no
evidence for halving the whole board clock.

## Headless Star validation

`scripts/validate_ot715_cursor_timing.py` cold-boots the firmware or loads a
compatible complete Home checkpoint, sends a physical Star contact, checks
native press/release consumption and waits for the numeric editor containing
`*`. It allows3000 phases for native view/service settling, then measures a
fixed5200-phase (three modeled seconds) window. Observers only read native
code, state, LCD writes and pixels; no callback, timer, key result or guest
surface is patched. Boot/key handling are excluded from the throughput window.
The recorded route uses the local test SIM inserted before cold boot.

The corrected deterministic run records six alternating phases. Successive
intervals are880/880/880/896/896 phases: approximately507.69–516.92ms,
including native scheduler latency. Each phase adds three native LCD writes.
The two captured100×150 frames differ only at `(13,44)..(14,62)`: the original
one-pixel-wide,18-pixel-high caret next to `*`. The visible text and other
pixels stay unchanged. Protected code/resource NOR also stays unchanged.

Reproduce with a new isolated output directory:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot715_cursor_timing.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/cursor-check
```

An optional `--checkpoint` requires a compatible full Home archive;
`--timing-mode realtime` uses the ordinary elapsed host clock headlessly.
The validator keeps loaded phone-storage/audio/display outputs under its own
output directory. Original inputs and generated reports/images stay ignored.

## Comparable performance

Two before/after deterministic pairs use the same5200-phase editor window,
the same native acceleration helper (SHA-256
`3d20f38fbc8c9ae44ba746c40cdcc46d9388f0ac0131c26d1e89dc764aad73ff`),
the same firmware/profile and the same physical Star route from independently
captured compatible Home states. The older source snapshot retains130C=01;
the corrected source uses50. Both accepted pairs verify identical caret-only
pixel geometry and unchanged protected NOR.

| Trial | Earlier host / process CPU seconds | Corrected host / process CPU seconds |
| --- | --- | --- |
| Accepted pair |18.639 /17.609 |17.831 /16.563 |
| Sequential repeat |17.107 /16.438 |13.791 /13.328 |
| Two-trial median |17.873 /17.023 |15.811 /14.945 |

The corrected policy uses approximately12.2% less process CPU time and11.5%
less host time by these medians. Each individual pair improves. The native
caret toggles162 times with the placeholder and six times with the corrected
cadence in each three-second window. The desktop runs other work, and the
first pair overlaps; these are scoped headless measurements, not a guarantee
of the same gain in every window, editor or host environment.

A separate corrected `realtime` run also passes the native phase/LCD/pixel
checks. Its three modeled seconds take6.152 host /5.906 process CPU seconds;
visible host intervals are0.878–1.149s while native intervals remain
0.508–0.517s. This measured host is still below real time. The timing correction
does not establish real-time handset speed or recover the physical factory byte.

## Regression scope

`test_ot715_cursor_timing.py` executes the original producer, getter, byte load,
phase toggle, phase-data selection and source rectangle for both initial phases. Its isolated
fixture substitutes only the uninitialized timer-start and final compositor
boundaries; it does not claim a whole running phone. Additional cases reject
preceding cadence archives before construction/guest restoration and leave
the strict profile's configuration unchanged. Existing resource tests execute
the original conversion to109 frames, malformed-context guards and in-flight
save/load exactly once.

The final focused three-file selection passed35 tests, zero skips or failures,
in16.07s with the external firmware. A separate18-file selection of frame/action
timers, clocks, pacing, GUI/LCD, text and UI-key tests passed628 tests, zero skips
or failures, in162.58s. These are selected regressions, not a complete repository
suite. The separate whole-phone `*` runs above establish actual rendered behavior.

Early measurement harness attempts failed on transient view binding, an
unsettled alternation window or an incorrect raw-rectangle interpretation.
Those reports remain separate from the accepted/repeat measurements. One copied
baseline lacked device metadata at launch; a subsequent Python-fallback baseline
was canceled after discovering its missing acceleration helper and excluded from
performance claims. Final accepted/repeat reports all succeed with the matching
native helper. The settled-window validator checks the editor before/after,
native LCD progress and the correctly decoded caret-only pixel difference.

Ignored evidence is under
`artifacts/devices/alcatel-ot715/cursor-timing-20261104/`, including compatible
Home checkpoints, native timer logs, reports and phase images. Comparable results
are in `accepted-baseline`, `accepted-candidate`, `repeat-baseline`,
`repeat-candidate` and `accepted-realtime`; selected regression evidence is in
`final-focused-tests.xml` and `broader-tests.xml`.
