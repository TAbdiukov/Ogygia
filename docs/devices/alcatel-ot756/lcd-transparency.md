# Native ARM transparency transfers

Native123 draws new wallpaper, date/time and Russian soft-key output, then
stops during a subsequent ARM redraw. The LCD endpoint's code catalogue lacks
three original transparency-transfer routines. These routines now use the
existing LCD bus model; their pixel processing executes as instructions.

The supported16MiB image has SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Ranges below are half-open. The original scatter copy maps raw
`[FCC624,FE77A0)` to executable low`[D0C8,28244)`.

**CONFIRMED — original binary:**

| Runtime ARM instructions | Raw source | Comparison including literal pool | Native transfer |
| --- | --- | --- | --- |
| `[10BA4,10C6C)` | `FD0100` | `D4` bytes |32-pixel rows,256-byte source pitch|
| `[10C78,10D40)` | `FD01D4` | `D4` bytes |64-pixel rows,256-byte source pitch|
| `[10D4C,10E80)` | `FD02A8` | `140` bytes |Contiguous8-pixel iterations|

Container offsets equal raw offsets. The corresponding C analysis starts are
`30FD0100/30FD01D4/30FD02A8`; they are not runtime aliases. These bytes occupy
writable copied executable RAM after native scatterload and are checked against
their original backing on traffic. Reset/restoration reconstructs that backing;
the existing [mapping record](reset-evidence.md#native-copy-and-clear-tables)
defines its lifetime and separate source/destination ranges.

Original caller`03BBAFD0` reads rectangle/buffer descriptors, computes total
pixels and sets R2=`02480000`. Equal pitches select the contiguous path through
veneer`03BBAD74`; widths64/32 select the other veneers`03BBAD80/03BBAD8C`.
The code loads a transparency word through`0315F674`. The row routines save
R0-R12, keep LR unchanged and emit two32-bit words per4 pixels. The contiguous
routine additionally saves LR and emits four32-bit words per8 pixels; its
live LR holds pixel data. Each final POP/BX restores the saved registers and
return; flags may change normally.

The merge follows ordered native branches: a whole-word key match selects the
whole background word; otherwise a front upper-half match against the key's
lower half replaces the upper half; otherwise a front lower-half match against
the key's upper half replaces the lower half. Both partial replacements do not
run for the same word. This behavior is executed, not reproduced by an HLE
graphics replacement.

The change admits all three complete original routines, comparing their code
and literal pools against the hash-checked external image. Image identity,
ARM/SVC state, copied-code lifetime, selector, access widths, wire extents,
bus mode and existing logical projection checks remain. No caller LR/task
catalogue is added. Logical orientation, window wrapping and RGB wiring remain
the existing **virtual policy**, not recovered physical panel properties.
The model still restricts traffic to validated original driver code; this is
not general support for an arbitrary guest LCD driver.

See the [preceding interrupt correction and original123 failure](irq-registers.md)
and [display performance limits](performance.md).

## Validation and native124

With external `OT756_FIRMWARE`,35 distinct selected checks pass across049 and
its affected-only repair run; there are no remaining failures, errors or skips.
The wrapper uses `.venv/Scripts/python.exe -m pytest -p no:faulthandler`, explicit
selectors and `--junitxml=<report>.xml -q`:

- `lcd-chromakey-focused-20261023-049`: new20-case
  `test_ot756_lcd_chromakey.py`, plus14 existing unsupported-form checks and
  the existing paired666 raw-wire check from`test_ot756_lcd.py`:28PASS/7FAIL.
- `lcd-chromakey-focused-20261023-049-r2`: only the seven cases in
  `test_complete_original_arm_copies_merge_key_and_preserve_sources_and_registers`:
  7PASS.

All seven original failures occur after the native pixel, source, register,
flag and window assertions pass. Their final fixture assertion incorrectly
expects the NOR clock to freeze during ordinary `Machine.run`. The test-only
repair expects its exact elapsed-tick delta to equal the board's actual delta;
all other flash snapshot fields, sector contents, immutable baseline identity
and IRQ state remain unchanged. No runtime behavior or native pixel assertion
changes. New cases also cover row pitch, ordered partial-key matches, native
register/flag results, unchanged-pixel RGB-cache retention with real bus counts,
replacement/resaved state and eleven pre-effect execution/bus failures.

Ignored JSON reports under`artifacts/shared/ot756-port/` have SHA256s
`4482e4b2b18a998ae5cb736bbd6128e9cb3ad470bfde670f0e8ded431df5359f`
and`312ef7aecb84c306585196ac39ba7fe645809f2759246fe3cfb86fa8f4ec94d1`.
Each keeps global/scoped hashes unchanged during execution. Initial tests and
native124 validate fingerprint
`29c32ee867dc8d6304055a8814e0020308890e4a470d23db6f0e60300d59b422`;
the fixture repair validates
`dd54b121742f99d2d8e8d382e6d8201cdf2d488cf83c82efebe11525a14be678`.
Production source is identical across those two trees.

**CONFIRMED — ordinary saved-reset continuation with HLE:** native124 normally
loads unchanged123p6 and passes the original ARM redraw store. All6000 requested
opportunities execute without a Trap, ending141992Q/42392845 instruction entries/
5559 IRQ entries. The whole result remains **BUDGET_EXHAUSTED2**, with no
finalization errors; it is not an automatic completed-boot pass. Logical GRAM
has221184 native pixel writes and no invalidation/pending sample. The final
wallpaper/date/time/soft-key PNG is
`a2bb9bdebf970b5a63ee9995aa04a91bb95b410b4f86ed9f6769359b55d4e52f`.
This confirms native GUI output beyond startup; completed Home application
identity, native key admission and fresh-storage full boot remain unverified.
Card state remains113 commands/14 read file IDs and NOR3246 completed operations,
with no pending card/NOR work. No presence/CPU/guest flag/message is injected.

The ignored manifest`native-sim-resume-124/run-manifest.json` has SHA256
`526367ef22c6368561cf02fc84442ad784e9606792831a68f98178856125f813`.
Latest safe124p12 archive SHA256 is
`67a084ab595ce9eee9563cec317a5a9bb2994f5ef0cc807ac5e2caad627a6e43`,
sidecar`c2192b7e1a913f780cccfdba6ec982ae36734e21091367d637f2ac800c6b7539`.
Reproduce the run using the reviewed ignored runner, SHA256
`5063f827ce35b5c0360d36438773dc5a4062ce4e81dab1de29cf385ad89622c1`:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/sim-production-candidate-2026-10-23/run_native_sim_resume_124.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-sim-resume-123/progress-0006.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-sim-resume-123/progress-0006.json --output artifacts/devices/alcatel-ot756/native-sim-reproduction-new --max-quanta 6000 --progress-every 500 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel
```

No frame-rate improvement is claimed from the155.67 host seconds, which include
capture, diagnostics and concurrent focused tests. Full regression stays deferred.
