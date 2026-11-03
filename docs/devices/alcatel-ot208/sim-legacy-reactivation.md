# Native legacy SIM reactivation (2026-11-04)

CONFIRMED: after the initial SELECT/GET RESPONSE, the actual firmware enters
the legacy reset workflow at080F6DE8. It masks the SIM interrupt, performs a
native DMA quiet STOP/ACK, selects normal baud, then calls0817F1C8. The latter
executes the original native deactivation and initialization before a fresh
CONT read/OR/store at0817EE62/64/66, committed at0817EE68.

The supplied C around266892–266949 corroborates the higher-level reset
sequence; its offsets differ from the composed runtime. In particular,
runtime0817F6A4 is the baud selector, **not** deactivation. A preliminary
look-ahead assigned the wrong name; raw inspection corrected it before
changing that behavior. The reason for this second initialization may involve
voltage selection or driver handoff (TENTATIVE); no physical voltage or chip
electrical behavior has been established.

The already selected local test-card policy supplies its one prepared virtual
deactivation event after actual CONT0. It does not treat retained CONT1 as a
new activation. A second test ATR is now permitted only after the fresh
original native producer and all earlier state agree:

- Both real native APDUs and their DMA transfers/cleanup remain retained.
- The actual legacy reset quiet pair and actual deactivation have completed.
- The controller is off with no FIFO, pending event or IRQ; config43/IRQ122,
  native SIM task, frame/callers and original code match the captured request.
- Both Board and global native-store observations are required, followed by
  the original commit instruction. No request timestamp is reconstructed.

The first activation's entry/frame/proofs/start tick are unchanged. A separate
full token is appended inside the existing complete card history. The chosen
test ATR `3B00` appears only after a further positive virtual activation
interval. Card reset/ATR counters become2; earlier command/data histories are
not reset. A third activation or unproved extra deactivation remains strict.
This is local virtual controller/card behavior, not measured timing, a
physical card, network credentials or authentication.

External captures under `runs/test-sim-cold-20261103-224812/`:

| Boundary | CPU / device ticks | Archive SHA256 |
|---|---|---|
| `legacy-reset-control/pre-store.ppst`, native deactivation setup | 86,276,293 / 97,801,375 | `15d0246813be7db14a5dd4829bdf77b0b9010dfd2857166c6984f343cd1bfd16` |
| `legacy-reactivation-read-clean/pre-store.ppst`, actual new read | 86,286,434 / 97,811,516 | `de0fd5f1ad0e5bd09665595cd32aca0a3792a602aabdb003715c77aa3aa10f34` |
| `legacy-second-atr/pre-store.ppst`, actual native IRQ consumer | 87,731,733 / 99,256,815 | `12a85e9cf65f42a4d68652c26c7d106f5b3305fa100ffc096e4c6d2b2b75e4f4` |

The listed clean continuations report no source changes. An earlier pre-read
capture recorded a concurrent Machine source edit; it remains historical
evidence and is superseded by the clean short replay above.

The original native handler then consumed both second-ATR bytes. Runtime
subsequently staged another `A0 A4 00 00 02` / `7F20` transaction and stopped
at its unsupported next DMA setup. It has **not** reached SIM-present Home.

Thirteen focused tests cover both store-observer orders, missing-observer
refusal, exact prior-state/frame guards, positive deadlines, pending complete
save/load equality, earlier-history preservation and refusal to mint another
ATR. The external native IRQ-consumer capture corroborates the new event;
isolated clock/IRQ doubles are labelled separately in the tests.
