# Native DSP parameter initialization

**CONFIRMED runtime:** the clean unlocked boot completed44 patch records,
three chunk acknowledgements, the eight-halfword MCU trailer, final boot
response and129 post-ready table stores. Its next boundary is H16
`007F -> 5800004A` at native PC `0819787E`. The opaque `60100000` input has
not been issued at this checkpoint.

**CONFIRMED raw/C:** unlocked helper `08197868..081978C6` copies12 halfwords
from external ROM to distinct DSP-facing parameter locations. Original C
`sub_197C9C`, lines436254–436276, supports the same write sequence. With
argument0, the raw code selects table index0. Nonzero arguments instead add
a native RAM index from `BB480`; that indexed behavior remains unsupported.
The helper and literal pool `08197868..081978DC` have SHA256
`bbded84077bc3f1b515273d4087d84b2d4713f868d0672714318db512c33642f`.

| Store PC | Destination | External source for index0 |
| --- | --- | --- |
| `0819787E` | `5800004A` | `0826E3C0` |
| `08197884` | `5800004C` | `0826E3CE` |
| `08197888` | `5800004E` | `0826E3DC` |
| `0819788C` | `58000050` | `0826E3EA` |
| `08197890` | `5800005A` | `0826E3F8` |
| `0819789A` | `580001D2` | `0826E406` |
| `081978A0` | `580001D4` | `0826E414` |
| `081978AE` | `580004FA` | `0826E422` |
| `081978B4` | `580004FC` | `0826E424` |
| `081978B8` | `580004FE` | `0826E426` |
| `081978C0` | `58000500` | `0826E428` |
| `081978C4` | `58000502` | `0826E42A` |

All stores are halfword accesses. No destination overlaps the boot peer's
control/patch ports or its129-record post-ready table. The helper performs no
device read, acknowledgement poll or completion check. Its other reads are
the native ROM parameters/literals and its ordinary SRAM return frame.

The [MT6223 Rev2.10 manufacturer map](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=40)
places this address range in the MCU/DSP interface. Detailed symbolic meanings
of these12 words, physical DSP effects and algorithm responses remain
**UNKNOWN**. No coefficient/filter semantics are inferred from numeric values.

**EMULATOR POLICY:** `DSPNativeConfiguration` retains only one ordered instance
of these12 MCU-authored stores. It derives parameter values from the exact
verified external image. Admission requires the completed boot peer/post-ready
table, unchanged live helper/caller/source data, live R1(index)=0 and a bounded
SRAM frame whose saved LR at`SP+4` is `0819758F`. The native caller at
`08197588` explicitly supplies argument0. Later stores must keep that frame,
exact PC, destination, width and source value. Repeats, indexed calls and
unobserved writes remain diagnostic. Readback requires an earlier actual
MCU-authored store; no reset contents or DSP-produced values are supplied.

API: constructor receives the runtime image, ordinary `memory_read` callback
and `peer_snapshot` callback. Board writes call `write_override` with live
`pc`, `r1` and `sp`; unknown addresses delegate. `read_override` exposes only
the retained halfwords. Snapshots contain counts, hashes and policy metadata.
No machine/profile integration is supplied by this component itself.

## Remaining parent configuration

**CONFIRMED runtime:** the native continuation completed the12-store helper,
then stopped at `E890 -> 50000248`, PC `08197594`, before the unknown DSP word.
**CONFIRMED raw/C:** the remaining path to `081976A6` has18 halfword stores and
three reads of previously MCU-authored configuration. Original C lines436043–
436102 supports this flow; its copied mode setter is `sub_27F20C`, lines600565–
600585. The component derives ROM values and captures actual ordinary RAM.

| Native PC | Operation/source |
| --- | --- |
| `08197594` | `50000248` from low halfword of ROM word`0826DE30` |
| `0819759A` | `5000025E` from ROM halfword`0826EA64` |
| `0819759E/1975A6` | Read `8030000C`, preserve its prior MCU value and set`40` |
| `081975AA/1975B2` | Read `8032000C`, preserve its prior MCU value and set`40` |
| `081975E2/1975E6` | `58000074/76` from actual RAM word`7324` |
| `08197678..19768E` | SHARE1`+18/+1C/+20/+24` from7, RAM`B9E32`, signed bytes`B9E34/35` |
| `08197694..19769E` | The same captured MCU values for SHARE2 |
| `40002B6C` | Read previously authored `58000040` |
| `40002B7E..40002B98` | Native zero-mode copies to`500000A2/58000040/500000AA/5000002A` |

The three read values come from the already completed and hash-validated
post-ready table; no reset value is assumed. The native parent initializes
`BB42A` to0 before the copied mode setter. Nonzero modes remain unsupported.
The SRAM code at`40002B68..40002BA8` must match its external ROM source
`0827F0F8..0827F138`; its saved caller must be`081976A5`. The parent frame
must retain saved LR`0819800F`, and current PCs/order/source captures are
checked. No DSP interrupt, acknowledgement or algorithm output is generated.

Family source at public commit`98370766a36fffb8b0dde1cc6dd144599ea184f6`
names SHARE`+0C` the
[DSP-to-MCU interrupt control register](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L848).
Retaining its MCU configuration does not create a DSP interrupt producer.
The same family's
[IDMA map](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L563)
names`60100000` IDMA_PM0. The header does not expand PM as program memory.
This supports the address-space
interpretation but supplies no physical word value.

This distinct parent stage overlaps eight prior table-owned addresses. Earlier
table stores at PC`0819757E` delegate to the peer. The new component must be
routed before the peer for later exact native setters; read calls now include
live`pc` and`sp`. Only new actually authored values replace prior table data.
Unknown prior words, unobserved setters and repeated parent initialization
remain diagnostic.

Initial validation:41 checks passed, including two external native-code executions:
the isolated12-store helper, and its real parent through all30 combined stores
and three device reads, stopping before`60100000` is executed. This proves
neither a physical DSP result nor full-machine acceptance of the remaining
parent stage. Files remain uncommitted under the user's milestone freeze.

## Later audio interrupt-enable configuration

**CONFIRMED runtime:** after the bounded opaque-word tail, native audio setup
and all280 MCU-to-DSP bridge stores, execution read the already retained
`0040` at `8032000C` and requested H16 `0050` at PC `081851DC`. This is a later
control-register setter, distinct from the completed18-store parent stage.

**CONFIRMED raw:** the native instructions at `081851D6..081851E2` load
`8032000C`, read its halfword, OR`10`, write it, read it again, OR`20`, then
write it. An isolated execution of the unchanged external code performs only
these two device reads and two stores: `0040 -> 0050 -> 0070`.

**STRONG INFERENCE from family source:** public source identifies this port
as [SHARE2_D2MCON, the DSP-to-MCU interrupt control register](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L856).
The adjacent `+04/+08` ports are MCU-to-DSP interrupt requests and `+10` is
DSP-to-MCU interrupt status. Family definitions name masks`0010/0020`
[voice-memo and audio/video-sync interrupt enables](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L671).
The [audio initializer's IO4/IO5 macros](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/am.c#L1147)
perform these same two RMW operations and are invoked together at lines3322–
3323. The port's physical enable effects are not exercised by retention.

**EMULATOR POLICY:** the component accepts exactly these two ordered halfword
updates, preserving the previously authored`0040`, then`0050`. Each admission
requires completed12/18 configuration, all18 audio request stores, all280
bridge stores with source hashes, unchanged live helper/caller and ROM data,
and the same bounded native SRAM frame with saved LR`080E95FD` at`SP+20`.
Current RAM bridge sources must still match their captured hashes. This
stage has separate counts and leaves the original12/18 completion metadata
unchanged. No DSP execution, interrupt request, interrupt delivery, status,
acknowledgement or audio result is generated. Unknown/repeated setters and
all status/trigger outputs remain unsupported.

API: call `configure_audio_interrupts(audio_snapshot=..., bridge_snapshot=...)`
after constructing those later components, or provide both optional callbacks
to the constructor. This installs proof callbacks without changing retained
APB data. It also supports an already stopped first store whose native read
has completed: the exact previous value must still be the known`0040`.
Pass live`pc` and`sp` to reads and writes. Snapshot fields prefixed
`audio_interrupt_` describe only this separate stage.

Validation:68 component checks passed with the supplied external unlocked
package, including the earlier two native-code tests and the original two-RMW
audio-control sequence. Negative checks cover width, order, prior value,
bootstrap/audio/bridge completion, changed live code/data, source hashes and
caller frames. Full native continuation beyond the new stage remains the
parent runner's next check. All changes remain uncommitted under the user's
milestone freeze.

## Repeated native frame zero-mode setter

**CONFIRMED runtime:** after the later calibration setup and mode-3 CLR4
request, the unlocked image reaches halfword `0000 -> 500000A2` at copied PC
`40002B7E`. This is the same copied mode setter used by the original boot
parent, now invoked by the native per-frame caller at `4000320A`. The current
frame has saved return addresses `4000320F`, `400017FB`, and `0819A267` at
`SP+04`, `SP+1C`, and `SP+34` respectively. The selected mode byte `BB42A`
is zero and bit1 in the caller's control halfword `BB544` is set.

**CONFIRMED raw/C:** the unchanged helper `40002B68..40002BA8`, copied from
external ROM `0827F0F8..0827F138`, performs the following four halfword stores
for mode0. Original C `sub_27F20C`, lines600565–600585, supports this sequence.
The caller `400031F8..400032EC` is copied from `0827F788..0827F87C`; its
selected branch calls the setter before continuing the rest of the frame.

| Store PC | Destination | Mode0 MCU value |
| --- | --- | --- |
| `40002B7E` | `500000A2` | `0000` |
| `40002B80` | `58000040` | Prior fully known MCU word AND `FFFC` |
| `40002B94` | `500000AA` | `0000` |
| `40002B98` | `5000002A` | `000D` |

The helper reads only its ordinary caller frame, literals and mode byte,
plus the already MCU-authored shared word `58000040`. No DSP acknowledgement,
measurement or other output is required by this setter. The nonzero mode
paths remain unsupported by this extension.

**EMULATOR POLICY:** a separate repeatable stage validates these exact four
requests after the original12/18 configuration is complete. Every store
requires the verified external image, completed boot-peer/post-table proof,
unchanged live copied helper and both frame callers, the three saved return
addresses, a bounded and stable SRAM frame, mode0, the selected caller branch,
and exact PC/destination/width/value/order. Caller `400017A4..40001868` must
also match external source `0827DD34..0827DDF8`. A new call can begin only
after all four requests from the previous call have been validated.

The first request captures `58000040` from the authoritative known-MCU SHERIF
callback. It never substitutes the configuration component's older boot
shadow for current shared data. `500000A2/AA` remain reserved from generic
SHERIF access and retain only the exact bounded MCU requests. The two ordinary
shared writes are validated by preflight and then delegated to SHERIF for
actual retention. No additional reserved range, readback, reset, DSP mutation,
acknowledgement or algorithm result is introduced.

API: explicitly call `configure_runtime_zero_mode(known_word=...)` after
constructing authoritative SHERIF. For only the four PCs above, Board calls
`runtime_zero_mode_preflight(address, width, value, pc=..., sp=...)` before
SHERIF routing. `True` means the reserved request was handled; `False` after
validation delegates an ordinary shared write. Before parent completion or
without the callback, preflight returns `False` without changing stage state,
so original bootstrap routing remains authoritative. Runtime snapshot counts
are labeled `runtime_zero_mode_validated_requests`, `runtime_zero_mode_calls`,
and `runtime_zero_mode_pending_index`; the original12/18 proof keys are unchanged.

Validation:100 configuration checks pass with the external unlocked package
configured. Three real native-code cases start the copied frame caller with
known prior words `0000`, `D5B7`, and `FFFF`; each executes the actual helper
twice, preserves the prior upper bits, and performs exactly the one known
read and four ordered halfword stores per call. Negative checks cover changed
live source/caller code, each saved return, mode/branch guards, unknown prior
data, widths/values/PCs/order and a changed frame. The unit fixture also proves
that later authoritative data supersedes stale configuration shadows. This
component test is distinct from the parent runner's next cold native check.
Changes remain uncommitted under the user's milestone freeze.

## Repeated native SHARE APB requests

**CONFIRMED runtime:** after the complete four-store zero-mode call, the next
copied helper reaches H16 `0007 -> 80300018` at `40002BAE`. Its saved native
return at `SP+04` is `40003213`, while the outer returns remain `400017FB`
and `0819A267`. This is the next selected call in the same native frame.

**CONFIRMED raw/C:** helper `40002BA8..40002C20` matches external source
`0827F138..0827F1B0`. Original C `sub_27F24C`, lines600589–600611, supports
its sequence, with exact native halfword widths and sign extension established
by the supplied raw image. It performs no device read, acknowledgement poll
or DSP-result check.

| Store PC | APB destination | MCU request source |
| --- | --- | --- |
| `40002BAE` | `80300018` | `0007` |
| `40002BB4` | `8030001C` | RAM halfword `B9E32` |
| `40002BBE` | `80300020` | Sign-extended RAM byte `B9E34` |
| `40002BC8` | `80300024` | Sign-extended RAM byte `B9E35` |
| `40002BCE` | `80320018` | `0007` |
| `40002BD0` | `8032001C` | Same captured RAM halfword |
| `40002BD6` | `80320020` | Same captured signed byte |
| `40002BD8` | `80320024` | Same captured signed byte |

The helper then clamps two ordinary MCU counter bytes at `BB432/BB433` to6
when they exceed3, combines them into one halfword, writes that value to
ordinary shared words `50000028` and `58000022`, and increments each counter.
Those shared writes remain owned by authoritative SHERIF. The APB component
does not generate or preseed them.

**UNKNOWN:** the physical bit meanings, readback, reset and DSP effects of
SHARE `+18/+1C/+20/+24`. The selected
[MT6223 manufacturer map, page40](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=40)
identifies the SHARE register regions. Available family
[l1audio_def.h, lines845–858](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L845)
identifies MCU-to-DSP interrupt ports at `+04/+08`, but does not define these
later ports. Neither source establishes that writing7 at `+18` is itself an
interrupt trigger. Its payload is therefore recorded as an exact MCU APB
request, without claiming a register field layout or successful DSP operation.

**EMULATOR POLICY:** the configuration owner captures exactly these eight
ordered halfword requests. A new eight-request call requires its immediately
preceding completed zero-mode call, the same bounded SRAM frame, verified
external image and completed boot-peer proof, unchanged live helper/caller
copies and source ROM, the three saved return addresses, mode0 and the selected
native caller branch. It captures the actual four ordinary RAM source bytes
and validates both banks against that capture. Unsupported widths, values,
PCs, caller frames, order and missing prior calls remain diagnostic.

After the first accepted runtime APB request, every read of these eight ports
stops with unknown readback. Previously stored boot payloads must not become
hardware status or successful readback after the request. Capturing the MCU
bus words generates no acknowledgement, completion, DSP execution, measurement
or interrupt. Original12/18 completion keys remain unchanged; new diagnostic
keys are `runtime_share_validated_requests`, `runtime_share_calls`, and
`runtime_share_pending_index`.

Existing Board APB routing calls `write_override` and needs no new broad owner.
An already held first-call object can call
`initialize_runtime_share_requests(last_zero_frame=...)`; this requires its
actual completed first zero-mode proof (one call/four validated requests), the
next native return frame, and no already initialized SHARE-stage state. It
initializes only the previously unattempted stage and never resets or
reconstructs zero-mode history. Fresh construction/configuration already
initializes this state.

Validation:135 configuration checks pass with the external unlocked input.
The real copied frame caller executes zero-mode plus all eight APB requests
and both ordinary counter stores twice for each known prior shared word
`0000`, `D5B7`, and `FFFF`. Native signed-source values and all ten later
stores match the captured sequence; no hardware read is supplied by this APB
stage. Focused negative checks verify source/caller changes, order, widths,
values, unknown readback and held-state initializer restrictions. Full-machine
continuation is reported separately by the parent runner. No files are staged
or committed under the user's milestone freeze.
