# Original tag31 directory reconnection

The task startup's next tag31 lookup does not require fabricated data. The
supplied raw image contains a complete native record at `03C00A14`, at the
head of the separate compiled resource chain. In the original erased image,
the active directory reaches `03FFE014` before it can find tag31. The current
virtual directory fills that linked tail and ends at the existing compiled chain.

The original record is confirmed directly from the binary:

| Offset | Native contents |
| --- | --- |
| `+0` | Next pointer `03F0BFB8`, the original tag10 index record |
| `+4` | Tag `0031` |
| `+6` | Kind `1000` |
| `+8` | One field |
| `+10`, `+12` | Halfword offsets `10`, `16`, relative to record `+4` |
| `+14` | Six original bytes `20 20 20 31 30 33`, or `"   103"` |

With factory-resource compatibility enabled, the original traversal follows
the final virtual link to `03C00A14`; no register redirect is installed.
Tag31 has no synthetic record and no entry in `ALLOWED_FIELDS`. Construction
checks the exact image, original incoming link, compiled chain and complete
20-byte tag31 record. Physical NOR and firmware instructions stay intact.
The earlier R2-only redirect was removed on2026-10-07 when the complete
[virtual factory tail](ot715-factory-resources.md) became natively linked.
Native open, descriptor creation, getter and length lookup then execute against
the original record. The directory reconnection is a default OT-715
compatibility assumption, disabled by `--no-factory-resource-fallback`;
the real hardware's directory-selection mechanism is
not established.

Copied native task code at `00022C50` opens tag31. Its call at `00022C6A`
passes ID `3100`, offset three, length two and destination `030B430C` to the
original copy wrapper `000226B2`. The wrapper invokes the original getter and
copies bytes `31 30`, producing cached little-endian halfword `3031`. It is
not a guessed numeric selector. The subsequent tag33 record already exists in
the active original directory.

The identified cached consumer at `03C8C38A` reads both bytes separately,
combines them in big-endian order, and inserts their low digit nibbles into
an output structure: byte eight's high nibble becomes one, byte nine becomes
`F0`; byte eight's existing low nibble survives. The wider semantic identity of
this serialized field remains unclassified. Its representation is proved by
original instructions rather than an assumed C string or a synthetic default.

`tests/test_ot715_original_tag31.py` checks native linked traversal, original
open/getter/length, the actual copied wrapper and cached packing instructions,
unchanged NOR, every record component's mutation guard, and strict handling of
unrelated missing tags. These tests require external `OT715_FIRMWARE`; they skip
when it is absent. Fixtures load executable instructions from the external image.
