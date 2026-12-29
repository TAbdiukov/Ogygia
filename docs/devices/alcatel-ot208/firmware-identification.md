# OT-208 firmware identification

This report uses read-only static inspection. **Confirmed** identifies bytes
read at the stated offsets or checked input properties. **Inferred** identifies
an interpretation of those observations. **Unknown** means the available bytes
do not establish the value. “Locked” and “unlocked” identify the two inputs.

## Input inventory

**Confirmed.** The inputs under `C:\firmware` match the locked dump and the
unlocked scatter archive recognized by the [firmware input inventory](calibration-input-inventory.md).
The table gives SHA-256 over each whole input, starting at file offset zero.

| Input | Exact path | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| Locked dump | `C:\firmware\JRD23_NEP_08A_PCB01_GSM_MT6223_S00.MAUI_08A_W08_36_SP1_V28_F1.BIN` | 4,194,304 | `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0` |
| Unlocked archive | `C:\firmware\OT208_ALNL1_Unlocked.7z` | 2,044,838 | `6ea75ffe3791f793e8bdb266511de2036b1972e92b1575cfec309d43f03b3d05` |
| Unlocked flash view | Composed in memory from the archive members below | 4,194,304 | `4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb` |

**Confirmed.** The unlocked members were read into memory. The offsets below
come from the archive's `scat.sca`, by subtracting the common flash base
`0x08000000` from each address. The locked file already starts at that base.
For an unlocked finding, subtract the member's start from the displayed offset
to obtain the member file offset. The archive container has its own offsets.

| Archive member | Start in flash view | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| `ROM` | `0x000000` | 2,631,720 | `bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9` |
| `CUSTPACK_ROM` | `0x283800` | 916,948 | `034ce5ac97cd213c9dd827bb8b8d8b77806c4148e91f98fbe6f02a8952a0ea5a` |
| `STUDYPARA_ROM` | `0x3F8000` | 3,436 | `014a7b96b89e7277a0b93587f0b133ee0d4682dce7ebf33eae3d2ee2b7bfa22f` |
| `JUMP_TABLE` | `0x3F9000` | 2,072 | `1560512143f0888b4bc41b1db34b83e0018fdaa26a56170e38ac15422319c0ed` |
| `SECURE_RO` | `0x3FA000` | 2,056 | `68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0` |
| `scat.sca` | Scatter map | 19,859 | `57891b90890309a5fc3abd86f7474f753215bf29fb7595aa5e8f1f0000505f47` |

Unprovided offsets use `FF` for the comparison, as in the documented
[scatter layout](unlocked-variant.md#run-and-input-identity). A difference
against a gap means that the locked byte differs from this fill. The underlying
unlocked flash content there is **Unknown**.

## Version and identity strings

The sibling [OT-715 identification](../alcatel-ot715/wap-transport-recon.md#identification)
and [OT-756 image layout](../alcatel-ot756/memory.md) pointed first to resource
headers. **Confirmed in the sibling reference images.** `BF51G-1CALCN1` is at
raw offset `0x0F0028`, and `TH42V-3EALRU1` is at `0x800048`. Both follow a
short record header, at `0x0F0000` and `0x800000` respectively. The OT-208 search
started with its own header and section boundaries, then covered the whole
locked file and every supplied unlocked member.

| Record | Locked | Unlocked | Comparison |
| --- | --- | --- | --- |
| Alcatel-style identity | **Confirmed.** `208X-2BALAP1` at `0x3A5C9E` and `0x3FE0C2`, in two copies of a storage record. | **Unknown.** No corresponding delimited identity was found in the supplied members. Both locked locations fall in archive gaps. The archive name contains `ALNL1`. The literal `ALNL` was absent from the supplied members in ASCII and UTF-16. | The locked identity is present only in the locked input. |
| MAUI version | **Confirmed.** `MAUI.08A.W08.36.SP1.V28.F1` at `0x0011D0` in `MTK_ROMINFO_v05`, and at `0x283800` in the customization header. | **Confirmed.** Same string at the same offsets, at `ROM+0x11D0` and `CUSTPACK_ROM+0x0`. | Identical version text. |
| Customization record ID | **Confirmed.** `CM76BM81` at `0x28A340`. The customization header word at `0x283834` points to it. | **Confirmed.** `CM76AHB0` at `0x28A340` (`CUSTPACK_ROM+0x6B40`), named by the same pointer. | The last four bytes differ. |
| Study-parameter record ID | **Confirmed.** `SM76S015` at `0x3F804C`. | **Confirmed.** `SM76T015` at `0x3F804C` (`STUDYPARA_ROM+0x4C`). | The `S` or `T` byte differs at `0x3F8050`. |
| Build-record timestamp | **Confirmed.** `2010/09/02 15:45` at `0x272D38`, following the version and `JRD23_NEP_08A_HW`. | **Confirmed.** `2010/09/08 09:02` at `0x272C24` in `ROM`, in the equivalent record. | Different timestamp text despite the shared version. |

**Confirmed.** The locked identity is a 12-byte ASCII field followed by `FF`
at `0x3A5CAA` and `0x3FE0CE`. The surrounding 270 bytes starting at `0x3A5C3B`
and `0x3FE05F` also match between the two copies.

**Inferred.** Based on the same dash position relative to the model token and
the seven-character tails in the sibling examples, `208X` is the locked
model ID. `2B / AL / AP / 1` is a possible subdivision of its tail by sibling
field widths. **Unknown.** The bytes only delimit `208X` and `2BALAP1`.
The `ALAP` characters could also be a combined customization code. The tail's
field assignments and code meanings have no independent mapping in these two
inputs.

## Aligned byte comparison

**Confirmed.** The equal-sized views differ at 3,253,561 of 4,194,304 offsets,
in 95,954 maximal runs of consecutive differences. Of those differing bytes,
2,956,809 are at supplied unlocked offsets and 296,752 are against gap fill.
The table covers every difference. Its half-open ranges are grouped by flash
section, nearby differences and identifiable records. Each span can contain
equal bytes. The [exact CSV procedure](#emit-the-exact-diff-table) prints one
row per maximal run when individual offsets are needed.

| Aligned offset range (end excluded) | Span bytes | Different bytes | First look |
| --- | ---: | ---: | --- |
| `0x0001A4–0x000365` | 449 | 15 | ARM bootstrap code |
| `0x001038–0x0012F2` | 698 | 25 | Header words and pointers around the shared ASCII version |
| `0x0014E8–0x249F58` | 2,394,736 | 2,271,286 | Mixed ARM/Thumb code, tables and strings |
| `0x24AEDC–0x24B357` | 1,147 | 364 | Binary in the main ROM |
| `0x24C7FE–0x282828` | 221,226 | 175,292 | Main ROM data, strings and code |
| `0x282828–0x283800` | 4,056 | 4,021 | Locked mixed binary against gap fill |
| `0x283864–0x283867` | 3 | 3 | Customization header pointer bytes |
| `0x287E1C–0x287E37` | 27 | 12 | Customization pointer table |
| `0x28865D–0x2886C0` | 99 | 13 | Sparse differences in customization records |
| `0x288954–0x288A75` | 289 | 5 | Sparse differences in customization records |
| `0x28A14F–0x28A152` | 3 | 3 | Customization record bytes, purpose unclear |
| `0x28A344–0x28A348` | 4 | 4 | ASCII customization ID |
| `0x294EE4–0x295011` | 301 | 13 | Customization records and binary resources |
| `0x296BCC–0x296CBD` | 241 | 9 | Customization records and binary resources |
| `0x296E60–0x296E61` | 1 | 1 | Customization record byte, purpose unclear |
| `0x297018–0x29711D` | 261 | 9 | Customization records and binary resources |
| `0x29739C–0x297429` | 141 | 3 | Customization records and binary resources |
| `0x297928–0x297929` | 1 | 1 | Customization record byte, purpose unclear |
| `0x297AB8–0x297B1D` | 101 | 4 | Customization records and binary resources |
| `0x297D38–0x297D61` | 41 | 3 | Customization records and binary resources |
| `0x2E479E–0x3078F0` | 143,698 | 137,816 | Resource data with embedded operator names |
| `0x3078F0–0x307A40` | 336 | 252 | Locked locale records at these offsets |
| `0x307A40–0x30B8F4` | 16,052 | 15,582 | Resource data with embedded text |
| `0x30B8F4–0x30BA98` | 420 | 414 | Unlocked locale records at these offsets |
| `0x30BA98–0x3635D3` | 359,227 | 353,602 | Mixed customization resource data |
| `0x3635D4–0x37C198` | 101,316 | 101,188 | Locked resource tail against gap fill |
| `0x3A0000–0x3C0000` | 131,072 | 114,159 | Locked storage records with first ASCII identity against gap fill |
| `0x3C0000–0x3C0004` | 4 | 4 | Locked binary word against gap fill |
| `0x3D0000–0x3E0000` | 65,536 | 60,861 | Locked storage records with ASCII model name against gap fill |
| `0x3E0000–0x3E0004` | 4 | 4 | Locked binary word against gap fill |
| `0x3F0000–0x3F4004` | 16,388 | 12,439 | Locked binary records against gap fill |
| `0x3F6000–0x3F6004` | 4 | 4 | Locked binary word against gap fill |
| `0x3F8050–0x3F8051` | 1 | 1 | ASCII study-parameter ID |
| `0x3F8D10–0x3F8D62` | 82 | 24 | Binary study-parameter table |
| `0x3F9808–0x3F980B` | 3 | 2 | Binary jump-table tail |
| `0x3FA000–0x3FA808` | 2,056 | 2,051 | Opaque binary section |
| `0x3FE000–0x3FF278` | 4,728 | 4,072 | Locked storage records with second ASCII identity against gap fill |

**Inferred.** Some large same-offset differences reflect shifted content.
For example, the same build path beginning
`..\lc_sys\custom\system\JRD23_NEP_08A_BB\EMI_GEN` moves from `0x23030C`
to `0x2301A8`, and the MAUI version copy moves from `0x231020` to `0x230EBC`.
Both anchors shift by `0x164`. The table keeps the common flash alignment.

## Field results

| Field | Locked | Unlocked | Agreement |
| --- | --- | --- | --- |
| Model ID | **Inferred.** `208X`, the confirmed prefix at `0x3A5C9E` and `0x3FE0C2`, by the sibling model-prefix convention. | **Unknown.** `208X` was absent from supplied members. The shared MTK header at `0x001150` identifies the `JRD23` project. `OT-208` in `CUSTPACK_ROM` establishes the model name. | The model name agrees. The short ID is recoverable only in the locked dump. |
| Model Number | **Confirmed.** `OT-208` at `0x287EBA` (fixed-size model field) and `0x289236` (branding record). | **Confirmed.** `OT-208` at the same offsets (`CUSTPACK_ROM+0x46BA` and `+0x5A36`). | Same. |
| Retail-or-OEM status | **Unknown.** No explicit build-type field was identified. **Confirmed.** `Alcatel` and `OT-208` at `0x287E9C` and `0x287EBA`, and `FactoryModeSrc.c` at `0x25640A`. **Inferred.** The branding supports a consumer customization. | **Unknown.** No explicit build-type field was identified. **Confirmed.** Same branding at the same offsets and `FactoryModeSrc.c` at `0x2562F6`. **Inferred.** The branding supports a consumer customization. | Same branding and diagnostic source name. The status comparison remains unknown. |
| Country of sale | **Unknown.** The identity tail at `0x3A5CA3` and `0x3FE0C7` has no evidenced sale-country mapping. No separate sales record was identified. | **Unknown.** No sales record was identified in the supplied members. | Unknown in both. |
| Target country | **Unknown.** Confirmed locale tags are `en-US` at `0x30793C`, `fr-FR` at `0x307990`, `tr-TR` at `0x3079E4` and `ar-SA` at `0x307A38`. `AP` at `0x3A5CA7` and `0x3FE0CB` has no evidenced country mapping. | **Unknown.** Confirmed locale tags are `en-US` at `0x30B940`, `fr-FR` at `0x30B994`, `de-DE` at `0x30B9E8`, `nl-NL` at `0x30BA3C` and `tr-TR` at `0x30BA90`. `Nederlands` at `0x30B9F0` is the UTF-16LE language label. | The locale tables differ. Neither establishes one target country. |
| Target mobile operator | **Unknown.** No target selector was identified. **Confirmed.** The resource bytes contain `movistar`, `DIGICEL` and `Vodafone IN` at `0x2E479E`, `0x2E4A41` and `0x2E4BF9`. A separate list of names and network codes includes `China Telecom` at `0x265338`. | **Unknown.** No target selector was identified. **Confirmed.** The same examples appear at `0x2E47B5`, `0x2E4A42`, `0x2E4BFB` and `0x265224`. | Shared examples support an **Inferred** multi-operator resource set. A target assignment remains unknown. |
| Revision number | **Confirmed.** The MAUI version contains `V28` at `0x0011E4`. The branding record includes `v122` at `0x28926B`, referenced by the little-endian pointer at `0x28A380`. **Unknown.** The identity string ends in `1` at `0x3A5CA9` and `0x3FE0CD`. Its role as a revision is unverified. | **Confirmed.** The same `V28` and `v122` at the same offsets. **Unknown.** No Alcatel-style suffix was found. | Same platform revision token and branding version tag. The Alcatel suffix is recoverable only in the locked dump. |

## Reusable procedure

1. Hash each input and record its length. Compare flat dumps using the same
   flash base. For scatter inputs, read members in memory, map each by its
   declared address and track supplied extents separately from gap fill.
2. Convert known sibling addresses to raw file offsets. Inspect the analogous
   resource headers first, then scan every supplied byte for a delimited ASCII
   identity. The byte pattern `(?<![A-Z0-9])[A-Z0-9]{3,7}-[A-Z0-9]{5,12}(?![A-Z0-9])`
   allows digit-led model IDs. Check ASCII and UTF-16 for known tokens, and
   confirm candidate field boundaries against the stored bytes.
3. Compare every offset and report extra tails when dump lengths differ. Count
   contiguous differences and group them for inspection by section and record.
   Check identical fields and repeated strings too. Use shifted anchors to
   distinguish moved content from changed values while keeping the base-aligned
   diff intact.
4. Check model fields, version records, locale tables and operator resources
   separately. Look for a flag, table selector or other independent evidence
   that assigns a value to the build. A list of supported locales or operator
   names leaves the selected market or operator unknown.

Hashing, string searches and aligned diffing transfer to other images. The
4 MiB flash view, `0x08000000` base, scatter member names, storage-record
locations and customization and study-parameter offsets are specific to these
OT-208 inputs.

### Emit the exact diff table

Set `OT208_FIRMWARE` and `OT208_UNLOCKED_FIRMWARE` to the verified files above.
Run this Python with `py7zr` installed and redirect stdout to a CSV outside the
source tree or under its ignored `artifacts` directory. Each row gives a
half-open range of consecutive differences, its count, the archive coverage
and a preliminary content classification. The short ASCII test is a heuristic.

```python
import csv
import os
import re
import sys
from io import BytesIO
from itertools import groupby, zip_longest
from pathlib import Path

from py7zr import SevenZipFile
from py7zr.io import BytesIOFactory

locked = Path(os.environ["OT208_FIRMWARE"]).read_bytes()
archive = Path(os.environ["OT208_UNLOCKED_FIRMWARE"]).read_bytes()
base, size = 0x08000000, 0x400000
scatter_names = {
    "ROM": "ROM",
    "CUSTPACK_ROM": "CUSTPACK_ROM",
    "STUDYPARA_ROM": "STUDYPARA_ROM",
    "JUMP_TABLE": "JUMP_TABLE",
    "SECURE_RO": "__HIDDEN_SECURE_RO",
}
factory = BytesIOFactory(limit=size)
with SevenZipFile(BytesIO(archive)) as package:
    package.extract(targets=["scat.sca", *scatter_names], factory=factory)
scatter = factory.get("scat.sca").read().decode("utf-8-sig")
unlocked = bytearray(b"\xff" * size)
extents = []
for name, key in scatter_names.items():
    address = re.search(rf"^\s*{key}\s+(0x[0-9a-f]+)\b", scatter, re.I | re.M)
    content = factory.get(name).read()
    start = int(address[1], 16) - base
    end = start + len(content)
    assert 0 <= start < end <= size
    assert all(end <= left or start >= right for left, right, _ in extents)
    unlocked[start:end] = content
    extents.append((start, end, name))

writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["start", "end_exclusive", "bytes", "unlocked_source", "first_look"])
equal = (left == right for left, right in zip_longest(locked, unlocked))
offset = 0
for same, run in groupby(equal):
    count = sum(1 for _ in run)
    end = offset + count
    if not same:
        sources = []
        supplied = 0
        for left, right, name in sorted(extents):
            overlap = min(end, right) - max(offset, left)
            if overlap > 0:
                sources.append(name)
                supplied += overlap
        if supplied < count:
            sources.append("gap or missing tail")
        has_ascii = any(re.search(rb"[ -~]{4,}", image[offset:end])
                        for image in (locked, unlocked))
        first_look = "contains printable sequence" if has_ascii else "binary or short fragment"
        writer.writerow([f"0x{offset:06X}", f"0x{end:06X}", count,
                         " + ".join(sources), first_look])
    offset = end
```

Static checks covered the input and member hashes, reported strings and locale
offsets, and the exact and grouped diff totals. Firmware-backed runtime checks
were skipped for this static-only task.
