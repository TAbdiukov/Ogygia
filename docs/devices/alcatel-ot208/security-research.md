# Security Engine research record

This records the bounded source and package investigation performed on
2026-11-01. It supplies no cipher implementation or replacement output. The
[current Security Engine boundary](security-engine.md) remains authoritative:
the original image's normal boot requires an unresolved mode2 operation before
the later mode14 SECRO operation.

## Evidence classifications

**CONFIRMED:** the original binary and native execution use the documented
`801700C0/C4/C8/CC/D0` register transport. **UNKNOWN:** the enabled transform,
its internal parameters and authentic output for either original operation.
The [manufacturer MT6223 Rev2.10 datasheet, section3.17](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=165)
describes a chip identity, custom seed and internal reproducible noise; it does
not give executable cipher equations. Its disabled-mode passthrough definition
does not apply to the observed enabled modes.

## Supplied unlocked package

The six files under the user's `208FW/OT208_ALNL1_Unlocked` directory are
byte-identical to the previously examined unlocked package. No new plaintext
was obtained by changing the directory used for the investigation.

Comparisons with the original image's corresponding flash ranges establish
close auxiliary-data provenance:

| External file | Original file offset | Equal bytes | Differences |
| --- | --- | --- | --- |
| `JUMP_TABLE` | `3F9000` | 2,070 / 2,072 | Two product-string bytes: reference `JM76T0B0`, original `JM76S080` |
| `STUDYPARA_ROM` | `3F8000` | 3,411 / 3,436 | One product letter and twelve relocated pointer halves |

The `JUMP_TABLE` differences are at its offsets808 and80A. `STUDYPARA_ROM`
differs at50 and in twelve halfwords betweenD10 andD62. The package's scatter
file identifies these as jump-table and technical-parameter regions. Their
similarity does not identify a clear Security Engine output or reveal engine
parameters. The unlocked main ROM's hidden secure-MAC area contains explicit
flash-tool placeholders rather than the original mode2 plaintext.

The external `SECURE_RO` SHA-256 remains
`68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0`.
No direct match was found for its aligned32-byte blocks in the original image.
Its compatibility with an
authentication-skipping experiment does not authenticate it as plaintext of
the original ciphertext. No payload bytes or input files are stored here.

## Public code and document checks

These are negative findings within the stated inspection scope, not proof
that an implementation cannot exist elsewhere.

- [mtek-hack-hack/mtk-open-tools](https://github.com/mtek-hack-hack/mtk-open-tools)
  exposes bootloader/download-agent transport tools. The examined repository
  does not provide the legacy BCON/BSRC cipher formula.
- [ilyakurdyukov/mediatek_flash](https://github.com/ilyakurdyukov/mediatek_flash)
  documents an MT6260/MT6261 firmware dumper and physical-device transport.
  This is not an offline implementation of the observed MT6223 transform.
- [mtek-hack-hack/mtktest at98370766a36fffb8b0dde1cc6dd144599ea184f6](https://github.com/mtek-hack-hack/mtktest/tree/98370766a36fffb8b0dde1cc6dd144599ea184f6)
  was downloaded outside the repository. The archive's
  `mtk_lib/MT6225/S00/gprs/sst.lib` contains an ELF member
  `SST_secure.obj`; its `i.SST_Secure_Algo` executable section is four bytes
  containing a return and padding. Its MoDIS counterpart has no corresponding
  security implementation/export. This nonsecure build supplies no enabled
  transform and cannot justify returning successfully in the OT208 emulator.
- The public repository trees for
  [hyperion70/HSPA_MOLY.WR8.W1449.MD.WG.MP.V16](https://github.com/hyperion70/HSPA_MOLY.WR8.W1449.MD.WG.MP.V16)
  and [dhohasaizo/modem89](https://github.com/dhohasaizo/modem89) expose SST
  security interfaces and binary `libsst_sec.a` libraries. The inspected source
  inventory did not expose a legacy hardware-transform formula. This does not
  claim the binaries were fully reverse-engineered.
- [cuu/SP-Flash-Tool-src](https://github.com/cuu/SP-Flash-Tool-src) exposes
  UI/API source and binary libraries. Its
  [flashtool_api.h](https://github.com/cuu/SP-Flash-Tool-src/blob/master/BootRom/flashtool_api.h)
  declares SECRO read/write APIs, while `FlashTool_DecryptINI` explicitly takes
  an AES key. The inspected API descriptions and library strings do not
  establish that these package-encryption APIs implement the old SE cipher.
- [MediaTek patent US20070055859A1](https://patents.google.com/patent/US20070055859A1/en)
  discusses boot protection using chip identity, seed and counter parameters.
  It mentions an LFSR as one possible counter construction, without supplying
  this transform's equations or identifying the observed silicon. Treating it
  as a cipher recipe would be **TENTATIVE** and insufficient for implementation.

The two externally inspected `mtktest` library identities are:

| Library | Bytes | SHA-256 |
| --- | --- | --- |
| Target `sst.lib` | 40,300 | `c5ddafba38dfa0f4abd1ec4d19be7860c9ddd165e2cd504691eda92a627eb873` |
| MoDIS `sst.lib` | 40,784 | `dc5b4c6adc5b2968ed565a26fdc13a54fc8bd68a878ed47572c66c6ab652d1af` |

## Legacy download-agent follow-up

The public [MTKClient IoT download-agent container](https://github.com/bkerler/mtkclient/blob/main/mtkclient/Loader/MTK_AllInOne_DA_iot.bin)
was downloaded and statically inspected outside this repository. It identifies
itself as `MTK_AllInOne_DA_v5.1624.00.00`, is6,396,452 bytes, contains48 chip
records, and has
SHA-256 `b14620c0131a269279e89830f661e39dc4f5a773d700ce56561c6f9e8e84dc8a`.
Record6 is MT6223. Part1 lies at container offset`0xA75FC`, length`0x10B44`,
with declared load address`0x08020000` and SHA-256
`426f8ed1994916037373d513b4fb4a3b3c11f01fa659f0e6b8363bc2a49a183f`.
No downloaded executable or download-agent code was run on the host or a phone.

**CONFIRMED raw code:** its Thumb wrapper`08027254` accepts direction, seed,
control, source, length and destination. It stores the seed at`801700C8`
(`0802726C`), control at`801700C0` (`08027276`), and source words at`801700C4`
(`08027282`). It then reads`801700CC` for encryption or`801700D0` for decryption
(`08027288`/`0802728C`) and stores those hardware results in the destination.
This wrapper contains no software implementation of the transform.

The paired SECRO paths are particularly useful:

- Routine`08028ABE` copies/prepares its input, selects seed`FEDCBA98`
  at`08028AF6`, and decrypts mode14 in place through that hardware wrapper
  at`08028B08`.
- Routine`08028C26` receives bytes through a transport callback at`08028C94`
  and checks an additive16-bit transport checksum. At`08028CD4` it encrypts
  mode14 in place with the saved seed, then calls storage writer`08026740`.

This is **STRONG INFERENCE** that a clear SECRO file distributed to a flashing
host is provisioning input which the target encrypts before storage. It does
not make the supplied file authentic plaintext of the original dump. It also
does not supply the internal parameters or make the wrapper's hardware result
available to an emulator. Only these inspected routines are classified; the
entire DA and host libraries have not been exhaustively reverse-engineered.

A second public [FlashTool5.1420 package](https://github.com/MediatekInfo/DZ09/blob/master/Tools/FlashTool_v5.1420.00%20%20Azeem.zip)
contains a similar MT6223 DA hardware wrapper. Its DA container SHA-256 is
`8bdae2f6f5cc21ca5e8df43a0b186012aa4dc12eb539a9136501e2fd6e71dd8b`.
The newer smartphone DA bundled with `cuu/SP-Flash-Tool-src` contains no MT6223
record, so its filename alone does not establish chipset compatibility.

## Implementation consequence

No examined source supports a new enabled-output behavior. No AES, fixed XOR,
LFSR, identity, zero-output or reconstructed validation metadata is introduced.
Modern hardware-driver examples do not establish compatibility with this older
word-at-a-time interface. Faithful original-image continuation still requires
an established transform with the required parameters, or authentic ordered
responses captured from the appropriate hardware. Related external reference
outputs remain separately labelled experiments.
