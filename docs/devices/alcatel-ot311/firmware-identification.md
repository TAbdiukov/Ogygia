# OT-311 firmware identification

## Input inventory

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| Raw repair dump `311_v103_KJ155000_repair.bin` | 1,703,936 (`0x1A0000`) | `3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579` |
| Archive `ot311_v103_KJ155000_repair.7z` | 977,561 | `5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320` |

The archive contains exactly one member, `311_v103_KJ155000_repair.bin`, whose
bytes match the raw dump. Identity is independent of filename and extension.
The loader accepts either form.

Intake used an external placeholder C file so the scanner wrapper could hash
a labelled reference input. That placeholder is not firmware evidence. A later
IDA C listing of this same dump was supplied for inspection only and stays
outside the repository. Runtime identity remains the dump and archive hashes.

## Vector table

**CONFIRMED.** File offset 0 holds seven `LDR pc, [pc, #0x18]` opcodes and an
eighth `LDR pc, [pc, #-4]`. The following literals are:

| Vector | Target |
| --- | --- |
| Reset | `0x03C01198` |
| Undefined | `0x03C01138` |
| SWI | `0x03C01168` |
| Prefetch abort | `0x03C01174` |
| Data abort | `0x03C01140` |
| Reserved | `0x03C01184` |
| IRQ | `0x0000003C` |
| FIQ stub word | `0xE24EE004` (`SUB lr, lr, #4`) |

Those reset literals establish the `0x03C00000` code window. This layout is
not OT-715's vector table at file `+0x200000`.

## Identity strings

**CONFIRMED.** ASCII `KJ155000` at file `0x1FF0` and `0x2700`, `FJ16AM138` at
`0x2000`, and `RG1103` at `0x271E`. The image does not contain the strings
`OT-311`, `OT311` or `ALCATEL`.

## Image extent

**CONFIRMED.** Last non-`FF` byte is file offset `0x19A863`. Trailing `FF`
fills the rest of the `0x1A0000` dump. Mapping the dump at `0x03C00000` ends
at `0x03D9FFFF`. See [truncated image](truncated-image-evidence.md).
