# Completed first-tone receipts and shared audio registers

CONFIRMED: after the native headset popup, unchanged firmware writes audio
configuration `0x93C`. The original second MED owner still retains its actual
`0x900 → 0x100 → 0x900` access history. Its snapshot correctly reports the
current shared word separately. That later value does not invalidate the
already spent first-keytone reply or restore its two-input budget.

The source factory checks live parents and authored control while the reply
is pending. After the reply, it validates the retained idle/request/poll,
Sleep2 call/return and reply receipts, including their source/frame seals,
accepted-store ordinal, saved registers and device/kernel chronology.
It returns the actual current MED snapshot. It does not normalize shared
backing, reconstruct freed packets, rebase a digest or issue another input.
Later playback reads remain diagnostic.

The diagnostic before native coefficient store `081854FC`, at CPU209605597 /
device365623791, reproduced the old save-time failure in
`runs/native-headset-pre-profile-copy57-v2-20261104`. The checked continuation
from the genuine headset-popup archive now saves a complete V57 pre-copy
state in `research/retired-first-tone57-check-20261104`, SHA256
`ca0423340d5c9c5e20ba932dc3415b0626d9d688f11beeb287313d9f2c108512`.
All109779 graph nodes compare equal after restore. Its original two test
inputs, request and reply remain unchanged. The immutable check passes23
focused cases, including altered receipts and preservation of live pending
checks, plus the genuine continuation and complete-state comparison.

These changes repair emulator provenance lifetime. They add no physical
DSP result, headset sample, RF output, call connection or sound completion.

The retained path also avoids recomputing live predecessor snapshots after
its input is spent. A read-only alternating benchmark on the genuine popup
state compares150 calls per implementation, in15 batches of10. Median source
factory time changes from3.074ms to0.887ms, about3.47× for this factory only.
Returned metadata compares exactly, and CPU/device clocks, accepted stores and
input receipts do not change. This is not an overall emulator speed estimate.
Raw timings and historical-source hash remain external in
`research/retired-tone-source-performance-20261104/proof.json`.
