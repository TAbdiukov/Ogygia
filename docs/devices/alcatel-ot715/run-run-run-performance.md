# Run Run Run callback investigation

## Native observations

The KK188451 image (`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`)
was restored from an external, native Run Run Run checkpoint with SHA-256
`9997168f8be2886749bf6d0d5d904d276c9e2a5866314cc1dcdbd3311c8cb99c`.
The original engine byte at `030DA064` was 1 and framework state at `030DA7B0`
was `40`. No game memory, instructions or input quota were patched.

On an Intel Core i7-8665U, a saturated 7,200-slice replay advanced 7,200 board
phases (4.154 guest seconds) and produced 23 changed LCD frames. Frame dumps
and audio playback were disabled; native sound processing remained enabled.
The release runtime was CPython 3.15.2 with PGO/JIT and Unicorn 2.1.4.

The baseline profile with a headless SDL window recorded 19,705 Python
callbacks from Unicorn. Original LCD writes accounted for 7,449 ordinary
callbacks, alongside 148,161 data bytes already transported through the
native journal. The display window itself accounted for a small part of the
profile; guest execution, device observation and diagnostics dominated.
Profile instrumentation changes throughput, so its timings are not FPS results.

The final profile recorded 16,722 Python callbacks, a reduction of 2,983 (15.1%).
All 155,610 original LCD byte writes still ran. The command journal published
the accepted command bytes through the original controller writer; that replay
does not remove their diagnostic work.

The original `03CF1268` routine uses `STRB` sites `03CF1272` and `03CF127A`
for both command port `02800000` and data port `02880000`. The command bytes
still crossed into Python individually even when their instruction and
controller context were already established.

## Host implementation

Command bytes now have their own optional passive journal, paired with the
existing data journal. At most one journal can contain unpublished history.
Crossing ports falls back through the original callback, publishes earlier
writes first, and rebuilds authorization from the resulting controller state.
Each accepted store still checks live instructions, full CPSR, effective
address, source byte and the selected-panel RAM guard in native code.

Both journals publish before Python observers and at CPU return. Original
partial command/data words, transfer ordering, counters, stream digest,
diagnostics, GRAM and error boundaries remain observable. The native ABI1
extension has its own size check; older helpers retain data batching and
ordinary command callbacks. Journals and their pairing are runtime ownership,
excluded from phone saves and reconstructed on load.

The implementation also reuses the existing immutable ARM register table when
learning passive-store rules, and rejects partial commands before building a
data-write authorization.

## Performance limits and validation

Command batching is retained at the user's request. It reduces callbacks but
does not establish an overall gameplay speedup. Separate-process timings varied
considerably with host load. A more controlled comparison alternated baseline
and candidate execution in the same process every 240 slices, reversing order
each time. The final 30-pair run measured 7.160 versus 7.085 host seconds, with
identical guest CPU/memory, LCD state/history/pixels, trace counts, board phases
and changed-frame count. Median paired-chunk time differed by only 0.3%, and
process CPU totals were 7.047 versus 7.031 seconds. An earlier version measured
9.823 versus 9.855 seconds. These differences do not establish an improvement.

The remaining slowdown includes original guest execution and the surrounding
device/diagnostic callbacks. This change leaves the configured CPU opportunity,
bounded elapsed catch-up, frame deadlines and native keypad admission intact.
Physical CPU frequency and complete handset/game timing fidelity remain unknown.
See [the earlier game responsiveness work](ot715-game-responsiveness.md) for the
input starvation issue that prevents simply advancing board clocks faster.

External captures and profiles are under
`C:\captures\ot715-runner-performance`; firmware and captures are not committed.

The focused native-helper, MMIO, LCD, snapshot, saved-display and pacing suite
passed 440 tests with zero skips. Another 17 validator tests passed, including
checks that only the original player's committed direction stores count as
movement evidence. The full multi-device firmware suite was not
rerun for this scoped change.

The input validator's former 64-slice gestures lasted only 37 ms at the default
one-phase allowance, below the window's 100 ms minimum virtual tap. Events
therefore crossed gesture boundaries, and its 1,500-slice C hold did not reach
Home. The previous LCD path reproduced the same failure. Validator defaults
now allow 320 slices each for hold/release and 6,000/1,000 for C hold/release.
These are fixed validation budgets; no keypad quota or firmware wait is bypassed.

The former direction assertion also treated every 4/6 action as an immediate
facing change. Native `03EEE640`/`03EEE684` instead select branches using the live
game keymap and keyboard-mode flag. The validator now observes the committed
`STRB` at `03EEE650`/`03EEE696` from their next instruction, verifies the original
player and value, and requires both directions during the run. It still requires
every contact to be published, translated, handled, returned and released.

Headless SDL validation then passed in deterministic and real-time modes.
Each trial delivered six mouse and six numpad gestures, exercised both direction
stores (four right, three left), observed 20 game-handler entries and returns,
and returned to native Home with held C. There were 13 published presses
including C, zero rejected presses, and no unfinished handler returns. Protected
NOR and the external firmware remained unchanged. Reports are in the external
`native-controls` capture directory.
