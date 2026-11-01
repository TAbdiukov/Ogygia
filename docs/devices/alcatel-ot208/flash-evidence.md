# Native NOR program and erase evidence

The configured manufacturer/device pair `01/227E` selects the first native
flash driver. This identifies an emulated compatibility profile, not the flash
chip historically fitted to the dumped handset. Physical chip identity and
timing remain **UNKNOWN**. The original strict image currently encounters the
[Security Engine boundary](security-engine.md) before filesystem programming.
The executable program/erase evidence below comes from the external unlocked
variant, checked against corresponding code and data in the original image.

## Identity and selected driver

**CONFIRMED:** original routine `080DD2C8` searches the three manufacturer/device
pairs at `0822DB00`. The first pair is `01/227E`. The supporting decompiler C is
`sub_DD2C8`, lines240240–240267 of the original reference; the raw table and
native selection take precedence over its guessed types.

The original binary names
`EMI_GEN_flash_mtd.amd_S71GL032N80BFW0P.c` at `0823030C` and the corresponding
non-AMD wrapper at `082303F8`. This selects the S71GL032N80BFW0P driver rather
than proving historical hardware. The manufacturer's
[S71GL-N MCP datasheet, table5.1](https://datasheet.octopart.com/S71GL032N80BFW0P0-Cypress-Semiconductor-datasheet-181239067.pdf#page=8)
identifies the `S71GL032N80` model `0P` as top boot. It is not a uniform-sector
part. The constituent-family
[S29GL032N datasheet, table4](https://www.infineon.com/assets/row/public/documents/10/49/infineon-s29gl064n-s29gl032n-64-mbit-32-mbit-3-v-page-mode-mirrorbit-flash-datasheet-en.pdf#page=21)
describes63 sectors of64KiB followed by eight sectors of8KiB.

## Executed RAM overlay and storage allocation

The external unlocked capture `unlocked-variant-loader-2` stopped at low
PC`0000222E` on an architectural16-bit store ofAA to `083A0AAA`. Its executable
overlay begins at RAM`2000`. RAM`2000..20FF` matches original file
offset`26F7A4`; the program store corresponds to original address`0826F9D2`
and unlocked address`0826F8BE`. Absolute literals differ between builds, so an
entire overlay must not be assumed byte-identical.

**CONFIRMED:** the captured live descriptor is `D=000035A4`:

| Field | Value | Observed native use |
| --- | --- | --- |
| `D+0` | `FFFFD09F` | Complement of the region-table pointer; integrity check |
| `D+4` | `083A0000` | Allocation base |
| `D+8` | `00002F60` | Region-table pointer |
| `D+0C` | `083A0000` at the program stop | Current operation sector/base |

The region table at RAM`2F60`, also present at original address`08270704`, is
`{size10000,count5}, {size2000,count4}, {0,0}`. Native mapper RAM`2DDC`
(original`08270580`) accumulates each size multiplied by its count, then adds
`D+4`. The resolver at RAM`2E1C` stores the selected address in `D+0C`.
The last cached block is native block8 at`083F6000`.

This establishes nine filesystem sectors and a narrow writable allocation:

| File-offset interval, end exclusive | Sector size | Count |
| --- | --- | --- |
| `3A0000..3F0000` | `10000` | 5 |
| `3F0000..3F8000` | `2000` | 4 |

The allocation ends before technical parameters/jump tables, SECRO and
flash-tool/customer configuration. Supporting original C `sub_1A43C8`
(lines449629–449654) also traverses a size/count table through its argument+8;
its missing stores and guessed types make the raw mapper stronger evidence.

## Program transport and polling

Native program entry RAM`20CC` corresponds to original`0826F870`. It receives
a descriptor, destination, source and length; it fetches the command base from
`D+0C`. The executed aligned-halfword loop is:

1. Write16 `AA` to base+`AAA`.
2. Write16 `55` to base+`554`.
3. Write16 `A0` to base+`AAA`.
4. Load the source halfword and write16 the destination halfword.
5. Poll the destination through native RAM`200C`.

RAM`222E/2234/223A/2242` are the respective stores in the observed loop.
Sector-relative unlock addresses are intentional. The manufacturer's
[x16 command table17 and note4](https://www.infineon.com/assets/row/public/documents/10/49/infineon-s29gl064n-s29gl032n-64-mbit-32-mbit-3-v-page-mode-mirrorbit-flash-datasheet-en.pdf#page=48)
permit upper unlock-address bits to vary; word addresses555/2AA become byte
offsetsAAA/554 on the16-bit bus.

**CONFIRMED:** poll helper RAM`200C` (original`0826F7B0`) reads16 the target
twice and tests DQ6 toggling. Once stable, it checks DQ7 against the requested
data, then verifies full16-bit equality. It returns1 for success,0 while busy,
andFFFFFFFF for failure. A DQ5/error path can issue16-bit F0 at the target.
The helper also supports resuming a previously suspended operation when a
separate guest-owned flag is set. Those guest RAM flags remain guest state.

Programming can clear bits; it cannot set a zero bit back to one. The
[manufacturer word-program description, section10.4.1](https://www.infineon.com/assets/row/public/documents/10/49/infineon-s29gl064n-s29gl032n-64-mbit-32-mbit-3-v-page-mode-mirrorbit-flash-datasheet-en.pdf#page=41)
supports preserving already-cleared bits. Returning the actual updated array
data after a completed operation satisfies the native success path. Immediate
completion is an explicit virtual timing policy, not measured chip timing or
a fabricated success status.

## Erase and suspend paths

**CONFIRMED raw code:** selected erase entry RAM`27BC` (original`0826FF60`)
uses `D+0C` and writes16:
`AA@base+AAA, 55@base+554, 80@base+AAA, AA@base+AAA, 55@base+554,
30@sectorbase`. This agrees with the manufacturer command table. Its native
poll helper RAM`2644` checks DQ6, DQ5 and DQ7 at sectorbase+2, and verifies
FFFF before returning0;FFFFFF87 denotes a still-busy operation.

The overlay also contains16-bit B0 suspend and30 resume stores. Their presence
does not require pretending an instantaneous operation is busy. Additional
hardware protection modes, write buffers, chip erase, asynchronous timing and
unobserved command sequences remain diagnostic until required and supported.
No function result or native flash-manager state is patched by this evidence.

## Implemented boundary and validation

The model implements bounded AMD halfword programming only when a caller
explicitly supplies writable regions. Identification-only remains the original
profile's default. Program transport requires the ordered unlock sequence and
an aligned destination entirely inside an allowed range. A zero-to-one request
stops diagnostically rather than pretending programming succeeded.

The executable bus keeps a separate mutable array; accepted data stores change
that array and command stores are repaired before the next instruction or run
boundary. The external input and immutable FirmwareImage data stay unchanged.
No persistence file is written. Erase, suspend and resume remain unsupported.
The snapshot distinguishes protocol program requests from successful array
commits; a rejected zero-to-one request does not count as programmed data.
Rejected stores crossing the mapped image end restore their entire mapped
intersection, including the path before the remap enables NOR commands.

Validation:53 flash/protocol/guest-store checks pass. Synthetic guest code
verifies actual data readback, command restoration at instruction and stop
boundaries, immutable input, and rejected zero-to-one writes. A controlled
unlocked-image continuation with the confirmed allocation and retained EMI
configuration completes801 native program halfwords, then reaches enabled SE
mode14 at080D68DC. That experiment does not establish later filesystem mounts,
Home, key transitions or original-image cipher outputs.
