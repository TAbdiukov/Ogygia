# Native profile VLB OR8 reassertion

This is a separately observed opaque-read convergence proof and MCU request.
It supplies no physical VLB bit3 value, DSP result, calibration, ADC sample,
completion, interrupt or sound. Other unknown reads remain diagnostic.

After the [native index1 coefficient copy](dsp-runtime-audio-copy.md), the
unchanged helper reads H16`80400018` at`0818552A`. Native code then executes
`MOVS R1,#8`, `ORRS R0,R1`, `STRH R0,[R2]`, followed by its ordinary POP.
Only physical bit3 is unknown: maskFFF7 is known and the other lanes are0.
Either possible read0 or8 therefore produces the same bus request8 and the
same final registers/flags. The read representative0 is confined to this exact
sequence; it is not a physical readback or a general zero fallback.

The existing [VLB set](dsp-runtime-audio-copy.md) and masked-clear owners keep
their first receipts. The initial set is already complete. The new request is
the subsequent index1 helper, with its actual MED frame1/1/1, complete90-store
profile output, task bounds/entry, caller/source code and both native store
observations. The existing opaque execution gate confines the sequence.

The clean normal pre-read archive is
`runs/native-headset-pre-vlb58-20261104/pre-vlb-read.ppst`, SHA256
`0cc3746c3a4bb29171cf3f2393bf9bc61d0d695b15a52894433ffbde4341ff77`,
at CPU209606236/device365624430, PC`0818552A`. All109878 graph nodes restore
exactly. The read remains diagnostic before this extension. The native
earphone popup is still visible; stable timeout back to editor/Idle is not yet
claimed at this checkpoint.

`OpaqueAFEVLBSet` adds nullable `_profile_set`, initiallyNone. Its legacy
issued flag, frame, registers, instruction/store fields and snapshot stay
unchanged when that field isNone. The optional host callback `record_profile`
is excluded from state even whenNone. Missing publication support is diagnostic
before any representative is returned. The profile record binds the original
completed set, complete index1 output, raw MED frame/code/task, AFE source,
ordered native instructions, converged flags and independent Board/global
store confirmations. Retained validation does not reread an expired stack.

`AFEConfiguration.record_vlb_profile_set` admits only the actual next request
from baseline requests2/masked-sets1 to requests3/masked-sets2. The backing
word stays8 and knownFFF7/unknown8 stays unchanged. No new AFE field or physical
knowledge is added. A generic third bus request with masked-sets1 is distinct
and does not require this receipt; masked-sets2 does. Dropping the new receipt
cannot erase that provenance. Later unvisited masked sets remain unsupported.
Fully known passive words continue through their ordinary owner without an
opaque input.

The component/legacy gate passes117cases with0skips in6.86s using the external
unlocked image and `-p no:cacheprovider -p no:faulthandler`. Tests cover strict
and missing-callback behavior, exact source/code/frame/row requirements,
instruction/flag confinement, both store orders, missing store confirmations,
closed retained data, publisher counters and snapshot detachment. An isolated
original-code test executes the native read/MOV/OR/store for each hypothetical
bit value0/8 and compares the resulting registers, flags and store8. These
hypothetical values are test fixtures, not additional live hardware inputs.
The first115-case checkpoint and final two delegation/counter cases are
retained separately. Live native sequence/full-state acceptance follows this
component milestone.

## Actual native request and complete state

The original read/MOV/OR/store/POP executes five native instructions and
returns at `0819CD1E`, CPU209606241/device365624435. Both the Board store and
independent global store are observed. AFE requests3/masked-sets2 are now
owned by the new receipt; backing8 and knownFFF7/unknown8 are unchanged.
The initial90 coefficients and new index1 pair remain separate, and the
single ADC input, plug, Bias3, FF2, SIM and released-key histories do not
change during this sequence.

`runs/native-headset-vlb-profile59-20261104/after-profile-vlb.ppst`, SHA256
`6c9fcaa58b558eac5efc8bb848cfb9b1d4fa24977dde91b138e9444a05518f9b`,
restores its complete110001-node graph exactly. The immutable source is
`research/checked-headset-vlb-profile59-20261104/source`: checked V59 core
plus the frozen117-case component files. All source/import hashes remain
unchanged. No new host action, guest patch, ADC input or DSP result is used.

Bounded normal continuation reaches the separate voice-limiter guard at
CPU209690950/device365709144: its pending ToneOn dequeue/source is not yet
admitted in this retained-headset context. That diagnostic and raw evidence
are retained separately; no coherent post-fault archive is claimed. The
earphone popup remains the last rendered frame, so stable return to editor
or Idle is still pending that later path.

The installed native/state gate passes4cases with0skips in89.49s, separately
from the117 component/legacy cases. It reruns this actual native request,
preserves the original receipts and finite input budget, compares the whole
restored graph and publisher binding, and rejects a missing receipt or host
publisher. Set `OT208_VLB_PROFILE_RUN` to the genuine pre-read directory and
`OT208_UNLOCKED_FIRMWARE` to the external unlocked package; run
`tests/test_ot208_vlb_profile_set_machine.py` with
`-p no:cacheprovider -p no:faulthandler`.

## Observed speaker profile2 tail

The native NoSIM Hands-Free path independently reaches the same read and
OR8 tail after its actual90 index2 stores. Its clean pre-read is
`runs/native-nosim-speaker-profile2-copy59-v3-20261104/pre-speaker-vlb-read.ppst`,
SHA256`9784be3908ca6e9196354b96210e5cfa1a6045693f73c355fea57bc00d51b95e`,
CPU209831679/device475951760. The captured frame2/2/2, source addresses
`62542`/`6275E`, complete ordered copy and source hashes identify selection2.
AFE source requests2/masked-sets1 is the same owned baseline as the earlier
profile1 case. No profile1 receipt is overwritten or reused here.

The helper now derives selection1/2 from the exact retained raw frame and
joins it to the copy's selection, source indices, addresses and every row.
Mixed selections and future indices remain diagnostic. The existing record
fields, original completed-set receipt, publisher transition and profile1
snapshot stay unchanged; neither a new state field nor new AFE counter is
introduced. Retained validation still uses owned data after the stack expires.

All five original instructions execute through the ordinary return at
CPU209831684/device475951765. Both stores are confirmed, and the same
knownFFF7/unknown8 masks remain intact. Archive
`runs/native-nosim-speaker-vlb59-20261104/after-profile-vlb.ppst`, SHA256
`0e28ac943f84398f39d97fe2f7076acf8c76bbf9a48faec16ba029b280d68fe4`,
restores its complete21899-node graph exactly. The source is immutable
`research/checked-speaker-vlb59-20261104/source`; source/import hashes stay
unchanged. It includes the exact checked native13 repeated-read owner used
to create the NoSIM seed, separately from this VLB behavior.

A bounded8192×256-admission continuation needs no new host event or hardware
input and stops without error at CPU211833211/device541582208. Its complete
23126-node archive `next-boundary.ppst`, SHA256
`6cad3bc191f398abe950218e9cf7ed112aaffdb180498612b520a620bf9922c0`,
also restores exactly. The last native frame remains63, Dutch
“Luidspreker is aan!”; no later render or physical speaker sound is claimed.
The native keypad history remains24 callbacks and released contacts.

The final combined component gate passes251cases with0skips in17.13s,
including11 new profile2 convergence/source cases and all earlier copy/VLB
contracts. This is separate from the earlier117 and240 checkpoints. The
original bit3 uncertainty, lack of physical processing/samples and strict
future-request behavior remain unchanged.

The final installed gate passes7cases with0skips in97.62s: three execute
and restore the genuine speaker profile2 tail, while four repeat the genuine
profile1 request on the final indexed helper. Missing histories are rejected
and the restored publisher binds the new phone's AFE owner. Use
`OT208_SPEAKER_VLB_RUN` for the clean speaker pre-read directory alongside
the earlier `OT208_VLB_PROFILE_RUN`; the tests are
`test_ot208_vlb_speaker_profile_machine.py` and
`test_ot208_vlb_profile_set_machine.py`. The immutable final source is
`research/checked-speaker-vlb-accept59-20261104/source`. These counts are
separate from the251 component cases and earlier4-case checkpoint.
