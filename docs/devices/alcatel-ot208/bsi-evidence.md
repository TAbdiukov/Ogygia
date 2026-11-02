# BSI boot context, inactive configuration and bounded immediate transmit

**CONFIRMED runtime:** after native scheduler dispatch into the unlocked L1
task, PC `08197FA8` reads a32-bit word from `80220008`. The code retains its
low16 bits in guest global `B9E36`. If the value is `ABCD`, it instead reads
the retained word at+10. This is guest boot context, not a measured RF response.
Original reference C `sub_1984FC`, lines436692–436694, supports that raw sequence.

**CONFIRMED manufacturer map:** `80220000` is the Baseband Serial Interface
(Table5, PDF page41). The
[MT6223 Rev2.10, section4.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=201)
maps+08/+10 to32-bit R/W `D0_DAT/D1_DAT`. Its control bit8 selects active-buffer
writes and bit3 starts an immediate transfer. Those definitions match native
control toggles and the `A7/AF` pair. The data registers' physical reset values
are unspecified.

**EMULATOR POLICY:** two configured unsigned cold-boot values initialize these
retained data latches, with explicit default0. They are virtual board inputs,
not handset reset measurements, factory identity or a transceiver response.
Exact32-bit stores replace only the selected latch; reads have no side effects.
Diagnostics retain configured inputs separately from current register values.

## Native inactive-slot initialization

**CONFIRMED runtime:** native L1 PC `0819855C` reads halfword `BSI_CON` at+00.
**CONFIRMED raw:** routine `08198558` clears SETENV bit8, writes20 to all44
slot-control registers, sets SETENV, repeats the44 inactive writes, programs
control `A7` and writes44 to `PAIR_NUM` at+1A4. The corresponding original C
is `sub_198AE8`, lines437166–437188. Slots0..39 use control offsets
`4+8*n`; slots40..43 use `144+10*n` for n=0..3.

The manufacturer defines CON's R/W-field reset0, data-slot event IDs0..19,
reserved IDs20..30, and ID31 for immediate transfer. SETENV selects the active
control buffer instead of the write buffer. The pair count can select up to44
slots. These definitions support the guest's inactive setup without a transfer.

The component now retains exact halfword CON configuration with IMOD bit3 clear,
the observed inactive slot value20 in separate write/active control banks, and
the observed pair-count write44. Unprogrammed slot/pair-count reads remain
diagnostic. It does not implement event validation or active-buffer data access.
Existing word-wide boot-data latches remain distinct from these halfword forms.

Event masks, other active slot requests and external RF input remain diagnostic.
Initial validation:111 focused BSI checks passed, including the complete native
inactive setup and rejected unprepared transfers.

## Native D0 immediate transmission

**CONFIRMED fresh runtime:** after immediate AFC/BPI configuration and the paired
power-control writes, native helper `080E582C` writes `1A7` to CON, then reaches
the halfword D0 control store `177F` at `080E5838`. Its remaining native stores
are a word to D0 data at `080E583C` and halfword `AF` to CON at `080E5840`.
It then calls its own delay routine with argument 16. There is no receive,
acknowledgement or polling operation in this helper. Original reference C
`sub_192A5C`, lines 431603–431610, supports the data/control sequence; raw code
establishes the extra `1A7` write and exact mixed widths.

Manufacturer section 4.1 and Figure 44 (PDF pages 200–203, visually checked)
define the direct active-buffer write selected by SETENV, the one-shot
write-only IMOD request and MSB-first transmission. Slot control `177F` has
ISB15=0 (device 0), LEN14:8=23 (24 bits), and EVT_ID4:0=31 (immediate).
**STRONG INFERENCE:** the low 24 data bits form the length-limited digital
word. The diagram states MSB-first ordering but does not explicitly specify
right-justification when LEN is smaller than 32. The helper writes its MCU word
unchanged, and the ten actual startup words fit within 24 bits. Diagnostics
therefore distinguish the authoritative 32-bit bus payload from its labelled
right-justified stream projection. Physical pin timing and transceiver
interpretation remain unestablished.

**Contradiction retained:** the detailed MT6223 slot diagram shades bits 7–5
as reserved, but the native `177F` sets bits 6–5. Supporting external family
source [l1d_reg.h, lines 609–615](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L609)
contains both `7F` and `1F` immediate-event encodings for different targets.
This supports retaining the exact observed bus word; it does not authorize
arbitrary reserved-bit writes or establish the target's historical silicon.
The implementation accepts only the observed `177F` immediate format for D0.

The bounded transmit path requires the native `1A7` staging control, fresh D0
control and word stores, PAIR_NUM44, and all other active controls explicitly
programmed to inactive ID20. `AF` consumes this prepared request once. It emits
an ordered record of the MCU-authored data, 24 MSB-first bits, selected device
and configured clock/polarity fields. Active data remains separate from the
configured write-buffer boot context. Other data formats, uninitialized peers,
active reads and re-triggering without new staging/data remain diagnostic.

**EMULATOR POLICY:** transmission is captured atomically as digital output;
physical serial timing is not simulated. Diagnostics retain the latest 64
records and a total count; an optional observer receives every ordered record.
CON retains its documented R/W fields (`A7` after the trigger), with zero used
for the write-only IMOD lane. This is a read-mask policy, not a completion flag.
No IRQ, ready status, external reply, sampled RF signal or transceiver success
is produced. Receive/IO ports remain unsupported even after transmission.

Regression checks cover the ordered staging/trigger, exact mixed widths,
MSB-first data, ignored observer return values, buffer separation, missing or
additional active slots, repeated/stale requests and strict receive ports.
The external-image regression executes the unchanged helper through all four
stores to its native delay entry. It does not skip a guest delay in production
or claim an integrated RF or GUI milestone.

## Programmed event enables after immediate transmit

**CONFIRMED runtime:** after ten native D0 transmissions, helper `080E57F8`
writes CON `A7` at `080E57FC` and halfword `FFFF` to `80220190` at `080E5802`.
**CONFIRMED raw:** its next halfword store at `080E5806` writes `F` to
`80220194`, before selecting BPI control `E` at `080E580C`. Original C
`sub_192A1C`, lines 431583–431592, supports the same sequence.

Manufacturer section 4.1.1, PDF pages 207–208, defines these registers as
`BSI_ENA_0` (event bits 0–15) and `BSI_ENA_1` (event bits 16–19, low four
register bits). The manual specifies reset ones and automatic setting by
TDMA_EVTVAL. This bounded slice exposes only explicitly programmed halfword
readback, rather than applying an unobserved reset or inventing a validation
event. Reserved high bits at `194` reject writes. The defined enable fields
retain written values; reads do not create events or reset the fields.

Enable writes require all 44 active slot controls to be known ID20, except
the separately supported immediate D0 ID31 format. Thus they cannot silently
enable an unmodeled timed transfer. There is no timed slot/TDMA validation
model, automatic re-enable, additional transmit, IRQ, acknowledgement or RF
reply. The external-image regression executes the exact native enable stores
and reaches the next BPI operation with the transmit count unchanged.

## First native timed-slot pair: guarded write-bank retention

**CONFIRMED runtime:** following the receive-setup TDMA position stores, the
unlocked run reaches halfword `1700` to `80220004` at `0819875C`,
admission96,584,115 / device tick108,109,197, with127,176 native flash writes.
The captured BSI control is `A7`, so SETENV bit8 is clear and this is a write-bank
store. PAIR_NUM is44 and the44 write-bank controls were initialized to inactive20.
The external diagnostic SHA256 is
`ec17c846462f317fe71bcdeaab4e6867531eaa83e19a3aa8afe7bfe89dab3165`.

**CONFIRMED raw/native:** helper `08198724` reads only ordinary MCU state and
external ROM. In the captured branch, native bytes at `45A28/29` are0/2 and
the two phase bits at `D9D7/D9D8` select phase0. The external halfword at
`08247F50` selects external word `08247F40=6184`. The helper then executes:

| PC | Exact native write | Source |
| --- | --- | --- |
| `0819875C` | H16 `1700` to `80220004` | Native event/length arithmetic |
| `08198768` | W32 `6184` to `80220008` | External ROM word |
| `0819876C` | H16 `1700` to `8022000C` | Same native event/length arithmetic |
| `08198772` | W32 `731586` to `80220010` | Actual ordinary MCU word at `45A3C` |

There is no CON write, IMOD request, hardware input, ready poll or acknowledged
RF result in this helper. Its bank selection is established by the captured
prior control, rather than inferred from the helper's address alone.
**DISPROVED:** this `1700` store immediately transmits a word. It is a native
timed-slot write into the write bank, and no immediate trigger occurs here.

The visually checked [manufacturer section4.1.1, PDF pages202–203](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=202)
identifies `1700` as device0, LEN23 (24 bits), timed event0, with reserved
bits7:5 clear. SETENV0 selects the write buffer; EVTVAL can later latch it
into the active buffer. TDMA's separate EVTENA2/3 banks gate BSI timing
requests. Their being disabled prevents a configured slot from silently
requesting an unsupported timed transfer.

The supplied original C and analysis were searched before this extension.
Unlocked helper entry `08198724` matches original binary `00198C78`.
Original C `sub_198C78`, lines437278–437289, corroborates the native source
selection, slot arithmetic and four mixed-width stores. The generated supplied
`c_call_tokens.csv` indexes the helper; the absolute-access index adds no
active/write-bank evidence for this path. Raw executed stores and captured
CON take precedence over inferred C types. The C is not built.

`BSIRegisters` now has an explicit optional disabled-TDMA owner callback,
`tdma_enable_snapshot`. It must return actual retained exact integer zeros
for both `80200158/15C`; missing banks, booleans, nonzero values and failed
snapshots stop before mutation. There is no guessed reset fallback. Without
this callback the intrinsic default remains diagnostic. The active profile
must preserve the Board's existing zero-only guard on all off-chip TDMA enable
writes; a nonzero enable is essential unsupported behavior, not an ignored
request.

The extension admits only D0/D1 controls `1700`, CON `A7`, PAIR_NUM44, and a
complete write bank whose other controls remain native inactive20. Existing
D0/D1 data ports keep exact32-bit access and ordinary MCU-authored storage;
new data writes recheck the disabled TDMA banks. No other slot, device, event,
length or reserved encoding is enabled. Diagnostics retain the exact controls,
write count and last actual disabled-enable snapshot. This supplies no RF
response, wire waveform, ready value, IRQ or successful transfer.

Active-buffer validation is still unmodeled. This initial timed-slot slice
rejected active control reads, new immediate staging and IMOD triggers rather
than supplying a stale active-bank view. A later [direct D0 extension](bsi-post-timed-immediate-evidence.md)
admits only fresh immediate staging/output with known non-immediate peer
possibilities and an unchanged actual validation epoch; exact active timed
readback remains diagnostic. Write-bank
readback remains the MCU's retained data. No validation copy or active-buffer
data is synthesized. `initialize_passive_timed_slots()` can add the new empty
ledger and explicit callback to a held object without invoking the callback,
replaying events, changing existing banks or clearing captured history.

External-image SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `08198724+64h` | `ce18ca0434aab321a56c9e5a53846a03dbfdbb9949a54df42e05bdea617c0a86` |
| `08247F38+14h` | `3f8cd3dbbe190f679cc9894e5f9570696b054d0c20e45c8fd3dbc728412f1347` |
| `08247F4C+28h` | `7a852b7b7ccb5d194c00b86e3c4b310a0b575395794f41bd2a16d06b967ccaba` |

Validation:195 configured BSI checks pass with no skips, including unchanged
native execution of all four stores, no hardware reads, unchanged ROM,
strict defaults/activation, separate banks, exact widths, context/owner failure
guards, stale active-read/IMOD rejection and held initialization. Compile and
whitespace checks pass. This is further boot configuration, not a new GUI/key
acceptance milestone. No commit is made under the user's major-milestone hold.

## Complete bounded native receive batch

**CONFIRMED runtime:** the preceding D0/D1 extension is accepted by the real
image. The next diagnostic is exact H16 `1708` to `80220064`, D12_CON, at
`081987EA`, admission96,584,168 / device tick108,109,250. CON remains `A7`,
PAIR_NUM remains44, and TDMA BSI enables remain explicitly disabled. The
external diagnostic SHA256 is
`b1147d9617f198e7e7656af117cf3a47e5e0ce97f52c573ed37c6badf9ba6ad9`.
The native D0/D1 data payloads are `0x6184` and `0x731586` (decimal24,964 and
7,542,150); hex/decimal notation does not indicate a different firmware write.

**CONFIRMED binary/captured context:** the selected caller row at `0826E924`
is slot indices0,1,2,3 followed by timing indices0,2,4,6,9 and tail99. Native
`080EDE22` loads the initial index0, `080EDF24` loads the slot index, and
`080EE01E/2C` publish those indices to `45A28/2A`. `080EE050` advances the
index and `080EE054/58` tests the timing-row9 terminator. Queue-empty and
special-mode checks can terminate earlier. Thus this captured batch programs
a **prefix of at most four groups**, rather than proving four groups must run.
No arbitrary global index bound is assumed.

The three native BSI helpers collectively program exactly these standard
32-bit data slots and corresponding halfword controls for that bounded row:

| Group | First helper slots / controls | Third helper slot / control / data | Second helper slots / controls |
| --- | --- | --- | --- |
| 0 | D0,D1 / `1700` | D2 / `1101` / `0x184` | D12,D13 / `1708` |
| 1 | D3,D4 / `1702` | D5 / `1103` / `0x184` | D14,D15 / `1709` |
| 2 | D6,D7 / `1704` | D8 / `1105` / `0x184` | D16,D17 / `170A` |
| 3 | D9,D10 / `1706` | D11 / `1107` / `0x184` | D18,D19 / `170B` |

This extends the initial D0/D1-only boundary above. It admits the whole
evidenced D0..D19 format map, rather than introducing successive individual
register exceptions. Each control must match its exact slot's native format;
all other device/event/length/reserved encodings remain diagnostic.

**CONFIRMED raw/native second helper:** `08198788` loads index `45A2A`,
constructs slots `12+2*b` and `13+2*b`, and event `8+b`. In the actually
selected branch, it writes at `081987EA/F0/F4/8806`. For current group0 these
are `1708/0x685/1708/0x6384` to `80220064/68/6C/70`, with exact H16/W32/H16/W32
widths. The first word comes from ordinary MCU address `45A44`; the last comes
from the external ROM-selected word `0x6184` OR the native constant `0x200`.
The native code authors both words; neither is a transceiver output.

The helper's alternate branch at `081987B6/BC/C4/8806` writes the same first
control and MCU word, then exact second controls `001C/001D/001E/001F` and zero
data for groups0..3. These are **not normalized to inactive20** or treated as
the documented timed formats. Their physical semantics are **UNKNOWN**;
the implementation stops on the exact second control before accepting the
following data store. Even `001F` is not permission for an immediate transfer.

**CONFIRMED raw/native third helper:** actual target `080EC578` computes slot
`3*i+2`, writes H16 `1100|(2*i+1)` at `080EC592`, then W32 `0x184` at
`080EC59A`. Its MOV/ADD instructions construct that word directly. The
documented length field is17 (18 bits), distinct from the other helpers'
23 (24 bits); device0 and the exact native event remain unchanged. There is
no hardware read, CON store, IMOD request or RF result in these helpers.

The supplied original C and analysis were searched before this extension.
Second helper `08198788` matches original `sub_198CDC`, lines437293–437321.
Third helper `080EC578` matches original body `000EC3D0`, also duplicated at
`00198D74`; C `sub_198D74`, lines437324–437330, corroborates control/data
addresses and the authored decimal388 constant. The caller corresponds to
the earlier original `sub_EDC4C`. These matches support the store arithmetic,
not guessed register responses. The reference C remains external and unbuilt.

The existing [manufacturer BSI register map and data-width definitions](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=204)
cover these standard D0..D19 pairs. New data ports are owned only when the
explicit disabled-TDMA callback is installed, have no cold/reset input, and
require their own prior exact native write-bank control before a word write.
Unprogrammed reads stay diagnostic. Fresh data and BSI enable writes recheck
both actual zero TDMA enable banks. The complete44-control initialized bank,
PAIR_NUM44 and CON `A7` guards remain in force. D20 and later data ports stay
diagnostic, as do arbitrary same-length events at an admitted slot.

The ledger creates no validation copy, active buffer, timed transfer,
RF/DSP response, IRQ or completion. Prior active-bank/IMOD uncertainty guards
remain intact. Held initialization adds an extended-data counter without
clearing the already captured D0/D1 writes or altering configured data. An
upgraded counter starts at0 and does not claim reconstructed history.

Additional external-image SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `08198788+9Ch` | `1f269185bb081c4835a4c29e825c360e9362f908fff1841a9ec0f26f011f88fa` |
| `080EC578+28h` | `107e23f7b2513fe0c56990cfe37bc3a6773df724386a87e2cc76039fec8ff463` |
| `080EE036+10h` | `94c3ace31a8ff280f244fbbc63625dd9578c1f10f630e57e7c08be3e7ee95fe9` |
| `0826E924+0Ah` | `752979f58aca4381ae6b89f13c4de67d4cd447d552ee6e448952108b23dc56c6` |

Validation:273 configured BSI checks pass with no skips. The unchanged native
caller BL chain executes all three actual helpers for each independently
supplied bounded index0..3:40 exact mixed-width stores,20 exact controls,
zero hardware reads, no transmission/active-copy result and unchanged ROM.
These component fixtures establish the whole admitted batch, not that the
continuing real runtime has already completed later groups. Four additional
native executions stop at the alternate branch's exact reserved controls.
Checks also cover strict field/slot/width/default boundaries, missing prior
controls, TDMA reactivation, held history and existing immediate regressions.
Compile and whitespace checks pass. No commit is made under the user's hold.
