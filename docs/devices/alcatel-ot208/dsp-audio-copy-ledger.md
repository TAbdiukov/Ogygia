# Native audio profile-copy ledger

The NoSIM SOS Cancel action executes its native callback, displays the cancelled
call frame and later requests the original index0 coefficient arrays again.
This is a fresh MCU output request. Matching source bytes do not permit an old
copy receipt to stand in for its new stores. No DSP result, sample, completion,
IRQ, calibration result or physical audio is supplied.

The normal clean pre-store is
`runs/native-nosim-sos-cancel-pre-profile0-20261104-171400/pre-profile0-store.ppst`,
SHA256`8829e74fa255cd24fe36669d986a2b06b453036e20cf8d729adf2b3d5dc1452c`,
CPU215593299/device610674123, before `081854FC`. Its complete24477-node state
restores exactly. The later failed attempt at CPU215593300 is retained
separately; no diagnostic RAM is imported. The source is the checked V59
speakerphone path, with no additional contacts after native Cancel.

The unchanged selector/helper chain is described in
[coefficient-copy evidence](dsp-runtime-audio-copy.md). Actual R0=`62490` is
the advanced input source, R1=`626AA`, and the complete MED frame begins0/0/0.
Saved returns include `0819CD1F`, `0810BD09`, `081B6E7B`, `0810B965` and the
profile caller `081B5437`. That outer caller differs from the retained
bootstrap copy. The native source formula `base+5A*index` selects current RAM
`6248E`/`626AA`. The observed bytes currently match the bootstrap source
digests, but the new request captures both fresh90-byte blocks and every
actual bus store independently.

`DSPRuntimeAudioCopy` adds nullable `_profile_copies`, initiallyNone. V60
migration may add onlyNone to an exact older state; it cannot reconstruct
requests from the current map. The original bootstrap90 words/source/frame/
history/counters and first `_profile_copy` remain unchanged. Existing snapshots
retain their exact shape while the new field isNone.

Each subsequent pair is a closed append-only record with:

- Ordinal starting3 and a typed digest of its entire retained predecessor.
- The complete90-word current map immediately before this request.
- Both actual source addresses and captured90-byte blocks.
- Full MED frame, stack pointer, task/entry, native code and bridge proof.
- Every accepted ordered halfword store and its native operands.

An actually accepted first coefficient store starts a record only after the
preceding90-store pair closes. The source/count/destination/frame/code checks
apply to each store; duplicate stores within a pair and interleaved requests
are rejected. No absent selector history, earlier timestamp or input credit is
invented. Only the observed subsequent selection0/profile caller is supported;
later other selections remain diagnostic. Another genuinely executed complete
selection0 pair can append a new record without resetting previous evidence.

The current authored map is rebuilt for validation from the bootstrap, first
profile and all actual subsequent stores, in order. Each accepted store
overlays only its own address. Public snapshots expose every subsequent
receipt and the current profile separately, with a derived cumulative write
count. Physical DSP readback remains unsupported.

`retained_profile_snapshot()` is an explicitly historical view of the unchanged
bootstrap/first-profile source. It retains that old snapshot's labels and data
for the completed [VLB proof](vlb-profile-reassert.md); it does not describe
the current coefficients after later writes. Public snapshots and save states
still contain the complete new ledger and current map. Retained validation
uses owned source/frame data after the native stack is reused. This lifetime
join grants no repeated OR8 representative or AFE publisher transition; the
next actual control-read tail must be captured separately.

The component gate passes290cases with0skips in56.08s using the external
unlocked image and `-p no:cacheprovider -p no:faulthandler`. The39 new cases
cover source/frame guards, append identity, predecessor ownership, current-map
overlays, partial/interleaved/duplicate-store rejection, closed saved data,
expired-frame validation and detached public/history views. An isolated
original native helper executes all90 profile0 stores and both count45
requests using explicit synthetic ordinary RAM coefficients, with no DSP
reads. The prior251 copy/VLB cases remain in the same gate. Genuine V60
native-store and complete-state acceptance follows this component checkpoint.

## Actual native profile0 request

All90 new stores execute at CPU215593931/device610674755, PC`0818551C`.
The current map is now the actually observed profile0 output, while the
bootstrap and first speakerphone profile2 receipts, frames, counters and
source bytes stay unchanged. The completed first VLB receipt is also
unchanged; its source callback uses the explicitly historical view. Existing
ADC, headset, bias, route, SIM and released-key histories do not change.

`runs/native-nosim-cancel-profile0-copy60-20261104/after-profile0-90.ppst`,
SHA256`d1fe69e4f32db0667d9bae64a7a75d3413e76badc64bcd8d912703a3d8dd597f`,
restores its complete24576-node graph exactly. The immutable source is
`research/checked-profile-copy-ledger60-20261104/source`, based on checked
V60 migration/bindings and the exact frozen component files. Source/import
hashes stay unchanged; no new contacts or hardware input are used.

Seven more native instructions produce the clean next control-read archive
`pre-profile0-vlb-read.ppst`, SHA256
`d05472a9f0d3018c9c22a20ff22261da59eb0cf71a4a86c50780ca5ad6869d1c`,
CPU215593938/device610674762 at`0818552A`. Its complete24576-node graph
also restores exactly. The next read attempt remains diagnostic:
“AFE VLB bit3 readback remains UNKNOWN”. No repeated OR8 representative,
publisher request, hardware result or post-fault archive is claimed here.

The installed gate passes9cases with0skips in99.35s on this exact immutable
source: three execute/restore the genuine new profile0 pair, and six retain
the earlier genuine profile1/2 paths. It checks complete current and historical
data, restored VLB callback binding and rejection of a lost current receipt.
Use `OT208_PROFILE_COPY_LEDGER_RUN` for the clean8829 directory and the
external `OT208_UNLOCKED_FIRMWARE`, with
`tests/test_ot208_dsp_audio_copy_ledger_machine.py`. The old profile fixtures
use their separately documented environment variables. This gate is separate
from the290 component cases and root-owned4 migration/binding checks.
