# W5200 regression evidence during OT-715 bring-up

## SMS validator readiness

The initial W5200 baseline reported 1,156 passing checks and one text-validator
failure: `W did not change original LCD`. An isolated rerun failed identically,
while another isolated run passed. The failing `before.png` and `final.png`
both showed the original **Messages** list with **Write** selected, rather than
the SMS editor. All six physical key callbacks completed, but the observed GUI
semantics contained only one digit `1` before `W`: the next navigation key had
been sent before the destination menu accepted input.

`validate_text_input.py` previously sent Menu, Messages, Write at fixed
150-tick intervals after a startup delay. The validator now follows the existing
read-only UI validation conventions:

- `NativeIdleProbe` requires original home rendering and committed idle input.
- `NativeMenuProbe` requires the original active/rendered eight-item main menu,
  then the nine-item Messages list, a following LCD flush, released keys and
  committed input resources.
- The original SMS editor handler at runtime address `0x01207210` / Thumb
  pointer `0x01207211` comes from raw BIF offset `0x207218`. Its `0x230B` render
  event followed by an LCD flush establishes that typing can start. The active
  handler, handle/state identity and input readiness must still match.
- Character-producer completion alone no longer authorizes captures or final
  delivery assertions. The validator observes the actual original GUI semantic
  dispatches and subsequent LCD flushes for `W` and the complete `WwЖé!` sample.

These observers read guest state and execution only. The change does not modify
LG firmware, device behavior, scheduler timing, native callbacks or input
delivery, and does not increase the existing 50-second validation budget. The
ten-tick physical press/release interval and exactly six physical navigation
callbacks remain unchanged.

The regression report now includes the home, menu and editor readiness evidence.
Synthetic checks reject a menu in place of the editor, unrelated events, a render
without its LCD flush, held keys, deferred layouts and a replaced editor instance.
External firmware remains required through `W5200_FIRMWARE`; it is not bundled.

Evidence is retained in ignored `artifacts/devices/lg-w5200/ot715-lg-text-recheck`,
`artifacts/devices/lg-w5200/ot715-lg-sms-probe` and `artifacts/devices/lg-w5200/ot715-lg-text-gated*`. The initial
gated run passed the external text test and six readiness tests (7 passed).
After tightening character-render capture, the final focused run passed all
seven checks in 14.19 seconds, and a separate repeat of the external text test
also passed. The inspected captures show the empty SMS editor, `W`, then the
complete `WwЖé!` sample rather than the Messages list.

## Integrated run and sequential LG comparison (2026-09-17)

The first integrated OT-715/LG run completed **1,309 passed, 4 failed, no
skips** in **658.01 seconds**. Its failures were the external-firmware Composer,
Converter, Names and updated SMS GUI checks, each reaching its existing wall
budget. This was not a clean full-suite pass.

Converter had posted no keys: its final LCD still showed WELCOME, despite SIM
readiness and local network registration. The live home flag at `081320E4` and
idle key-21 descriptor at `08141AF0` were zero. Composer completed 10 of 12
input steps, including successful note preview, stopped Listen and natural
Listen completion/cleanup, then waited for the next Options input descriptor
at `08141B00`, which was zero. Neither had a CPU trap or a failed conversion
instruction. Converter never reached its conversion-thunk test path.

Both captured machines were running native task 4 with scheduler state
`080C99A0` bytes `01 00 01 00 00 01`. The nonzero native notification depth at
`+5` makes the existing callback safety gate defer work. Pending timer deltas
were 9,826 and 4,619 respectively; timer callbacks were not active, and their
semaphore retained its valid `53` type. These observations establish the
readiness/callback deferral at timeout, without proving why safe opportunities
were not reached often enough.

To distinguish this from a consistent shared-core regression, archived HEAD
`acba5e17f649ed3484da490db43ff130e6ac7408` was tested first, followed by the
current working tree. Each run executed these four tests sequentially on the
same host, using the same Python environment, external `W5200_FIRMWARE`, native
observer DLL and unchanged test budgets. The archived validators imported
their own source tree; snapshot metadata confirmed their own copied native DLL
was loaded. Firmware was never copied into either tree.

| Run | Passed | Failed | Skipped | Duration |
| --- | ---: | ---: | ---: | ---: |
| Archived HEAD, four LG checks | 3 | 1 | 0 | 174.94 s |
| Current tree, same four checks | 4 | 0 | 0 | 148.97 s |

Archived HEAD also timed out in Composer, waiting for Listen's native
completion/cleanup; Converter, Names and its original SMS check passed. The
current run passed all Composer playback/cleanup assertions, all Converter digit
and repeated-edit assertions, Names navigation and the updated SMS route.
Composer, Converter and Names validators/tests were identical across these two
trees. SMS's current validator contains the readiness changes documented above,
so its comparison also includes that test-driver change.

This supports pre-existing realtime readiness variability and found no
reproducible LG failure in the four current checks. It does not prove that the
full suite is free of intermittent failures, nor establish a source-performance
guarantee or reliable speedup. No production LG behavior, semantic assertion or
wall budget was changed to obtain the comparison.

Logs remain in ignored `artifacts/shared/ot715-final-tests.log`,
`artifacts/shared/ot715-oldhead-tests.log` and `artifacts/devices/lg-w5200/ot715-lg-focused-final.log`.
