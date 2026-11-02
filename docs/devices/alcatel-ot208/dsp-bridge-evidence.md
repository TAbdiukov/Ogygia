# Bounded MCU-to-DSP bridge copy

The active unlocked run reached a halfword store of `011F` to `68107FA2`
at native PC `08185118`, after62,937,039 instruction admissions. This is a
new address-space owner, separate from the SHERIF/shared-register models and
the guarded unknown word at `60100000`.
The live continuation then completed all31 stores and the separately guarded
debug-control RMW. Its next unsupported bridge store was `0080` to `68107E94`
at `081854FC`, after62,937,273 admissions.

## Source, count and native provenance

CONFIRMED from the external ALNL1 raw image and its real first store:

| Property | Native value |
| --- | --- |
| Parent/helper entry | `081850E4` |
| Source bytes | `08237398..082373D5` |
| Destination bytes | `68107FA2..68107FDF` |
| Count and bus width |31 aligned halfwords |
| Loop store PC | `08185118` |
| Native caller | `080E95F8`, saved Thumb return `080E95FD` |
| Frame |24-byte push; saved LR at `SP+20` |
| Source SHA-256 | `d812b99d982644c2f9e86ba37f522742e9b1d1edb1d021f790883afb282fbbe1` |

At store index0..30, the actual register contract is `R0=30-index`,
`R1=source+2*(index+1)` and `R2=destination+2*index`. The source pointer
has already advanced past the halfword loaded into R3. The loop performs
no bridge read, status poll or acknowledgement.

Original supporting decompiler C `sub_185610`, lines417237–417305,
describes the same31-halfword copy to the same destination. Its original
source is `082374FC`; comparison of the external images confirms the full
62 source bytes equal the unlocked source. This comparison does not assume
a uniform code/data relocation.

The unlocked composed-image SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The live helper/literal window `081850E4..08185223` must match the immutable
external image; its SHA-256 is
`77d42c66099d82242505aebad081d74e7ad706939a3678f55dd4910a8dfee1c4`.
Caller window `080E95EE..080E95FF` has SHA-256
`65e882633ecad6543be10130798757115e2f3314c722e31ffddb209d171e4251`.

## Mapping confidence and compatibility boundary

The [manufacturer memory map, section3.2, pages37–38](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=38)
CONFIRMS the containing MCU/DSP interface region. It does not define these
words or their contents. The related family's
[IDMA map](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L583)
names `68100000` IDMA2_PM0 and computes halfword-addressed
locations as base+page*10000+word*2. This is a STRONG INFERENCE for the
address-space interpretation, not a physical DSP implementation.

The family labels PM/DM are retained without expanding their meanings. An
earlier PM="program memory" expansion lacked source support and is withdrawn;
the full meaning and DSP instruction set remain UNKNOWN. Word width alone
does not establish which payload is executable code.

**EMULATOR POLICY:** `DSPBridgeWrites` captures only one ordered instance
of this native31-word MCU-authored copy. Admission requires the exact external
image, live code/source agreement, the native count/pointers and stable bounded
SRAM frame, exact saved caller, and the completed18-store native audio request.
Every word is checked against its actual external source and retained only
after its native store. Snapshots contain counts and a digest, not payloads.

All bridge reads remain diagnostic, including reads after a captured store.
There is no DSP execution, completion, acknowledgement, interrupt, algorithm
result or reset-memory assumption. Unknown writes stay unowned and reach the
machine's strict diagnostic path.

## Nested RAM-authored parameter copies

CONFIRMED raw code and original supporting C `sub_185934`, lines417482–
417523, establish two additional ordered45-halfword loops in helper
`081854DC`. The actual first `0080` store confirms arrival at the first loop.

| Stage | Ordinary RAM source | Destination bytes | Store PC |
| --- | --- | --- | --- |
| RAM A | `EDAE..EE07` | `68107E94..68107EED` | `081854FC` |
| RAM B | `EFCA..F023` | `68107EEE..68107F47` | `08185512` |

These are copies of actual guest RAM, rather than inferred ROM parameters or
DSP outputs. The first loop's registers are `R0=EDAE+2*(index+1)`,
`R1=EFCA`, `R2=index`. The second loop uses `R0=index`,
`R1=EFCA+2*(index+1)` and `R2=destination+2*index`. Indices are0..44.
The helper pushes16 bytes below the earlier parent frame. Its saved caller
at `SP+12` must be `08185163`; the parent saved return at `SP+36` must
remain `080E95FD`. The guest's own admission flags at `45BA8/45C00` must
be1/0. No host writes or seeds those flags.

The extension captures both90-byte RAM sources at the first RAM A store,
then verifies each actual source halfword remains equal to its capture and
matches the actual bus value. It retains only stores performed by native code.
RAM B requires RAM A completion. Both require the earlier31-word copy and
the exact live helper/caller windows. The68-hex-byte nested helper/literals
`081854DC..08185543` has SHA-256
`b04830368d460a55564f431b78d641e49cad4dc97906af1678fa1395fdcd50bf`;
the12-hex-byte caller at `08185150` has SHA-256
`f124e5f56555a7a4c72a8d7c97b9f1d5810f232406965a64324f8bd2d27c918e`.

The initial `source/destination/writes/expected_writes/complete` fields and
its digest remain permanently scoped to the first31-word copy; the separate
debug-control guard relies on them. Nested stages have separate `ram_copies`
counts/digests and `total_writes`. Completion means all native stores were
captured, without implying acceptance or processing by a DSP.

Subsequent shared-register requests and analog writes have separate owners.

## Later parent ROM-source copies

CONFIRMED raw code and the same original C parent establish two more bounded
loops. The live continuation subsequently completed both captures and reached
AFE initialization after all45 discarded equalizer workaround reads. Completion
of these bus stores does not establish DSP processing.

| Stage | External ROM source bytes | Destination bytes | Count | Store PC |
| --- | --- | --- | --- | --- |
| ROM A | `0823724A..0823732D` | `68216A80..68216B63` |114 halfwords | `0818517E` |
| ROM B | `0823732E..08237387` | `68107F48..68107FA1` |45 halfwords | `0818519A` |

The ROM A source digest is
`65a2e7e47141dd00e95294ea7549b34cf774163d14ae99d72f2b24b5fcf3f5b3`;
ROM B is
`83d7d346926e661f6a807ea8c042eb536bba60477672e4a004a519d62ca4ff7f`.
The corresponding original-image sources `082373AE/08237492` are byte-identical
to the unlocked source blocks. Values always come from the external image.

For both loops, `R0=destination+2*index`, `R1=count-1-index` and
`R2=source+2*(index+1)` at the store. The original parent SP and saved
return must remain unchanged. ROM A requires all31+45+45 earlier writes;
ROM B also requires all114 ROM A writes. Each first store revalidates the
parent helper/caller and full source block, and every store checks the live
instruction and current source word. These stages neither overwrite nor
change the earlier stage's proof fields. Their separate `rom_copies` records
contain counts and digests; `total_writes` reaches280 only after all stages.

The family address formulas suggest ROM A targets the IDMA2_DM1 bank,
whereas the other copies target the IDMA2_PM0 bank. This mapping remains
STRONG INFERENCE; data meanings, physical execution and memory read results
remain UNKNOWN. Nothing is inferred from the table values.

## Later L1SP initialization RAM copies

A fresh run with corrected CTIRQ timing reached a zero halfword store to
`68217F2C` at `081A9C68`, after62,852,163 admissions. The counterR3 is11
at the first store because the loop decrements before copying: the actual
count is12, rather than11. A second loop copies8 halfwords.

| Stage | Ordinary RAM source bytes | Destination bytes | Count | Store PC |
| --- | --- | --- | --- | --- |
| Late RAM A | `EC96..ECAD` | `68217F2C..68217F43` |12 halfwords | `081A9C68` |
| Late RAM B | `ECAE..ECBD` | `68217F44..68217F53` |8 halfwords | `081A9C80` |

CONFIRMED raw helper `081A9C58` and wrapper `081A9C2C` establish this
contract. Supporting original C `sub_1AA4C0`, lines456387–456392, calls
`sub_FF910` with the same two RAM pointers. That helper, lines276615ff,
also contains12/8-halfword loops and matching destinations. Its substantially
different original code address is not treated as a uniform relocation.

The first loop uses `R0=EC96+2*(index+1)`, `R1=ECAE`,
`R2=destination+2*index`, `R3=11-index`. The second usesR0 as destination,
R1 as advanced source, R2=`7-index`, andR3 as the actual stored source word.
The API therefore accepts optionalR3 metadata, required only by these new
stages. Both source blocks are captured at the first Late RAM A store; every
current RAM halfword and actual bus value must continue to match the capture.

CONFIRMED current frame `SP=40007980` contains saved returns at+4/+8/+24:
`081A9C43`, `080F1219`, `080E9605`. These correspond to helper push8,
wrapper push4, and outer initialization push16. The resulting SP is exactly
four bytes below the earlier24-byte initial-copy frame. All three native
returns, the SP relation, and the unchanged helper/wrapper/outer caller code
are guarded. All280 previous bridge writes are required before admission.

The64-hex-byte helper/wrapper/literals at `081A9C2C` have SHA-256
`c4bc30f93a8528910b4679771651287844f47270ac99c412b36ef38f65d5c67d`.
Outer caller `080F11DC`,58 hex bytes, has SHA-256
`be5cc5aac4063064c6470faa4bc873615337a274f1afacc1557f0bb91fa88c96`.
The12-hex-byte task caller at `080E95FC` has SHA-256
`5fabe6cd334c81223861c547c76e4f622356665039205df008f6b4dd5aa0fb48`.

The additional `late_ram_copies` counts/digests leave every earlier stage's
proof fields unchanged. `total_writes` becomes300 only after both new loops.
The family mapping suggests the IDMA2_DM1 bank, without identifying any
physical result or interpreting these RAM values. Reads, results and
acknowledgements remain unsupported throughout.

## Distinct runtime MED parameter copy

**CONFIRMED runtime:** after native timer/UEM/NVRAM work, execution reaches
`081A9C68` again at70,548,933 admissions. This is not the original12+8-word
initialization instance. Its source is ordinary RAM `45C14`, its secondary
source is null, and its stack is now low RAM `2802C` in the native MED task.
The native current-TCB pointer is `280AC`, with name`MED`; the original
initialization frame was SRAM`40007980`.

**DISPROVED interpretation of this stop:** resetting the old late-copy indices
would not admit an equivalent initialization. The actual source and caller
chain are different, and R1=0 means the eight-word secondary loop is skipped.
All300 original bridge-store proof records must remain historical evidence.

**CONFIRMED raw:** `080F123C` copies24 bytes into `45C14`, calls
`081AAF84(1)`, then calls the existing `081A9C58` helper with R0=`45C14`,
R1=R2=0. Supporting original C `sub_19D1C8`, lines441631–441637, describes
that same copy/call/null-secondary sequence through its original helper
`sub_FF910`; no uniform relocation is assumed. The actual twelve stores are:

| Property | Native value |
| --- | --- |
| Ordinary RAM source | `45C14..45C2B` (24 bytes) |
| Destination | `68217F2C..68217F43` |
| Bus width/count |12 H16 stores |
| Store PC | `081A9C68` |
| Registers at indexi | R0=`45C14+2*(i+1)`, R1=0, R2=`68217F2C+2*i`, R3=`11-i` |
| Saved frame fields | SP+0=`45C14`, +4=`080F125B`, +C=`081B6FFB`, +14=`0813CE6D` |

Required native caller windows `080F123C+24`, `081B6FE8+58`, `0813CE5E+1C`
(hex sizes) have SHA256:

- `158e0c3cf9f0cc66616710e3ce555e586effba5189d9acbbd813c465dab43ace`
- `d3b72fbf72c36e966fb74c3adf684be66d817cb0fa521f799bd051631c37084a`
- `740939814879234e4a5f480d48ff7d3339f011dc95db878b09f0648540aa876c`

The actual `081A9C58+38` helper has SHA256
`86f69a152ce3c4a5c60adcd92a25ada021efe6aa4b12a5bd77aa342501dc13cc`;
the model continues to guard the whole previously verified`081A9C2C+64`
helper/wrapper/literal span. Every source halfword comes from the current
native ordinary RAM, not ROM assumptions or host-invented parameters.

**EMULATOR POLICY:** a separate default-off
`configure_runtime_parameters(enabled=True)` option admits only this exact
twelve-word, null-secondary caller path after all300 original stores completed.
It captures a fresh24-byte source at each first store, checks every current
source word and native bus value, preserves exact count/address/order, and
requires a stable bounded ordinary writable frame with all four saved fields
and unchanged code at every store. Other pointer/caller variants, source
mutation, partial/reordered writes and all device reads remain diagnostic.
Configuration cannot change during an incomplete twelve-word call.

The option can initialize empty new metadata on a held pre-extension object;
it does not read/change guest memory, replay a bus store, reset a prior counter
or reconstruct an earlier runtime copy. The source machine arms it only under
the explicit active unlocked frame policy. Initial `late_ram_copies`, their
digests and `total_writes=300` retain their original meaning. New
`runtime_parameters`, `runtime_parameter_writes` and `all_captured_writes`
report current-call progress, completed-call metadata, and cumulative counts.
The retained destination words change only after the actual MCU stores.

A controlled continuation completed all12 stores with source SHA256
`a9b4bf57cc42c7af67a9e3a3cf013019454bd0dab8dbdf1923d0a50b5975c9f0`.
Its next stop is a separate two45-word request at `081854FC`, now from
`6248E/626AA`; this is owned separately rather than reopening the initialization
captures. No DSP processing/read response or new GUI/key milestone follows
merely from completing this twelve-word capture.

## Validation

141 configured checks pass:131 component checks (including32 new runtime-path
checks) and10 independent runtime-machine integration checks. Independent synthetic inputs cover order, exact
width, native pointer/count/frame/caller guards, live code/source changes,
completed-audio admission, identity checks and strict read/unknown-address
behavior. An external-image regression executes actual `0818510C..08185120`
instructions and captures exactly31 halfword stores with zero device reads.
It supplies no DSP responses. A second external-image regression executes the
actual nested helper through both45-word loops, using independent ordinary-RAM
fixtures. It records90 bridge stores and two SHERIF length stores with zero
device reads, and verifies the first31-copy proof fields remain unchanged.
The later parent fragment `08185162..081851A2` executes separately and captures
159 more ROM-source stores plus three SHERIF configuration writes, again
without device reads. Its intervening shared-control/analog operations are
outside this component's isolated test; no CPU continuation around them is
provided by the emulator. All earlier proof fields remain unchanged.
The same external regression separately executes the actual late wrapper and
helper with independent ordinary-RAM fixtures, captures12+8 more stores plus
two SHERIF zero writes, and verifies unchanged earlier proof records. It
supplies a bounded native caller-frame fixture and performs no device reads.
The runtime extension tests fresh changed sources across repeated calls,
immutable original300-store proof fields, disabled/default/type constraints,
held metadata initialization without guest mutation, null-secondary and
three-caller provenance, and source/frame/code/order failures. The independent
native runtime regression executes `080F1250` through `081A9C58` and returns to
`080F125A`, captures exactly12 stores, repeats with new source words and verifies
that all DSP read ports still reject. This is an isolated copy fragment, not
a synthetic continuation around preceding initialization or DSP algorithms.
These isolated checks do not establish whole-run copy completion, DSP operation,
a Home screen or a GUI key event.

No firmware, source-table bytes or runtime captures are committed. The new
component, tests and evidence remain in the working tree under the user's
milestone commit hold.
