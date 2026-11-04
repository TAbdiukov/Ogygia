# Unlocked NVRAM evidence and virtual encoding

The ALNL1 unlocked image creates its own NVRAM files after consuming the
explicitly provided clear SECRO input. Its first observed protected file is
`Z:\NVRAM\NVD_DATA\ST33A000`, identified by the native descriptor as
**SIM-ME Lock**. This identifies a record; it does not establish SIM operation,
an unlocked handset UI, or a physical key transition.

The native software checksum and RC4 preparation below are **CONFIRMED** by
raw instructions and an external runtime capture. The enabled MT6223 Security
Engine transform remains **UNKNOWN**. The user-approved virtual NVRAM encoding
is **EMULATOR POLICY**, separate from that hardware algorithm and from the
[provided-clear SECRO policy](security-engine.md).

## Image and capture scope

This evidence concerns only the explicitly selected `alnl1-unlocked` package.
Its composed image SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The external `SECURE_RO` input is `0x808` bytes with SHA-256
`68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0`.
These identities do not establish plaintext for the locked image's different
ciphertext. The locked image remains capped at its native startup logo in
normal launches.

The external `approved-unlocked-alarm-fields` capture stops at the first
unimplemented NVRAM encryption output, `080D68D8`, after the earlier 514-word
SECRO provisioning operation. At this boundary the guest has prepared the
record, its checksum, native file path and encryption arguments. No NVRAM
encryption output had yet been supplied in that capture. Firmware, decompiler
reference, RAM captures, file contents and generated storage remain outside
the repository.

## Native record and file layout

The captured native descriptor is at RAM `00005734`:

| Descriptor offset | Interpretation supported by the capture | Value |
| --- | --- | --- |
| `00`, halfword | Record identifier | `00B5` |
| `02`, halfword | Payload length | `076A` / 1,898 bytes |
| `04`, word | Record count | `1` |
| `08`, word | Default-data pointer | `0001E644` |
| `0C`, word | Flags; the protected-file path uses bit `40` | `0000004C` |
| `14`, bytes | Native family text | `ST33` |
| `20`, word | Description pointer | `08232BBC`, text `SIM-ME Lock` |

The prepared file name is `ST33A000`; the writer's local path is UTF-16LE.
The payload at `0001DD64` is copied into the packed buffer at `0001D55C`.
The first `0x76A` bytes match exactly. Two checksum bytes follow, giving a
`0x76C`-byte SE operation with source equal to destination.

The generic native protected-record stride is:

```text
padding = (payload_length + 2) & 3
stride  = payload_length + 2 + padding
```

This is the formula in the native instructions, not an assumed conventional
alignment formula. The observed even payload length gives padding zero and a
word-aligned stride. Unsupported shapes must not be rounded silently.

## Checksum and native readback

Original reference routine `147014` corresponds to unlocked `081F6414`.
It initializes a two-byte checksum to zero and adds each payload byte into
one of two independent byte lanes:

```text
low  = sum(payload[0], payload[2], ...) modulo 256
high = sum(payload[1], payload[3], ...) modulo 256
stored checksum = low | (high << 8), little endian
```

There is no carry between the lanes. For the captured payload the lanes are
`E2` and `C9`, and the native suffix is `C9E2`. A normal 16-bit sum gives a
different result. The captured payload SHA-256 is
`0e79cfd6095a2c7bb441e82c739bb893ad7129928692b49401e0d7ec8abc9ca9`;
payload plus checksum is
`26c5d0dd11e897ca3e5ff3c1e10f1c95075e04cbbd19b48db2f451742e9734f5`.

Unlocked reader `081F5E5C` corresponds to reference C `1F5EC4`. Raw code
reads `stride * requested_record_count` bytes, performs its in-place mode14
decryption, then checks each record's suffix against the software checksum.
This is a native readback contract, not evidence that a completed readback or
reboot persistence had occurred at the captured boundary. The 16-bit checksum
is insufficient to identify arbitrary imported ciphertext as emulator-created.

## Software RC4 preparation and the SE seed

Original reference routine `1475A4`, relocated to unlocked `08147244`, parses
the four hexadecimal byte pairs in the supplied SECRO header text
`12abcdef`. Its swaps and 256-entry initialization implement RC4 key scheduling
for key bytes `12 AB CD EF`. The entire resulting permutation exactly matches
captured RAM `00062D08..00062E07`, with SHA-256
`7d0b22ed5da3fe149559e76fef702c55a3995557a8c0364447a1a3d37cc24a72`.
Its first little-endian word is the observed SE seed `BB13BE00`.
The earlier `BB12BE00` interpretation is disproved.

The captured default-data pointer `0001E644` equals SECRO destination
`0001E5A8 + 9C`. Its `0x76A` bytes exactly match the external SECRO slice
`[9C:806]`, SHA-256
`84509d6ad590d1f4593282e4c3785260ac1a21206caa11a99e80a281fc345cda`.
An independent standard RC4 stream calculation, starting with that scheduled
state and counters zero, transforms this slice into all 1,898 bytes of the
captured payload at `0001DD64` exactly. Thus the guest has a software RC4
preparation layer before the separate hardware SE request. “Plaintext” at the
SE boundary can already contain this application-level transformation.

Neither the key scheduling match nor the payload match establishes that the
hardware SE cipher is RC4. No RC4 implementation is substituted for the
enabled SE transform on that basis.

## Fingerprinted native call context

The SE entry is `080D685C`; its general ABI is documented in the
[read-only native-call evidence](security-engine.md#read-only-native-call-evidence).
The mode14 wrapper pushes `18` bytes. If `S` is SP at the SE entry, the
enclosing NVRAM frame base is `F = S + 18`, and `[S + 14]` identifies the
native caller: `081F6229` for create, `081F6387` for update, or `081F5FBF`
for read. All numbers in these frame offsets are hexadecimal.

Writer `081F60D0` pushes/subtracts `A0` bytes in total. Relative to its
post-prologue frame base `F`:

| Offset | Native field |
| --- | --- |
| `24` | Local UTF-16LE pathname, bounded to 32 code units |
| `6C`, `74` | Create buffer pointer and packed stride |
| `7C`, `80` | Saved source payload pointer and eight-character basename pointer |
| `84`, `88` | Saved record count/index and payload length |
| `9C` | Outer caller return address |
| `A0`, `A4` | Protected-file flag and create/update selector |

The first capture has source `1DD64`, packed buffer `1D55C`, count `1`,
payload length `76A`, protected-file flag `40`, create selector `1`, and outer
return `081489CF`. Its frame base is `40005A84`; its SE-entry SP is `40005A6C`.

Reader `081F5E5C` pushes/subtracts `50` bytes. Its corresponding fields are:

| Offset from reader frame base | Native field |
| --- | --- |
| `10`, `24` | Padding and packed stride |
| `1C` | Actual file-read byte count |
| `2C`, `30` | Saved UTF-16LE path pointer and first-record index |
| `34`, `38` | Saved record count and payload length |
| `4C` | Outer caller return address |
| `50`, `54`, `58` | Caller output pointer, output mode, protected-file flag |

These function byte spans were independently hashed against the external ROM:

| Native span | Length | SHA-256 |
| --- | --- | --- |
| `080D6900`, mode wrapper | `24` | `07eab78db750f99a1e44e35f752f76cc2c5d36684025da2f28eec67469df9194` |
| `081F60D0`, writer | `32A` | `1dc60fdc8bf43f72dd6f2a75efdb384ec0d8d25d5f3bf4adfd25a52a4f27b077` |
| `081F5E5C`, reader | `25E` | `7a346d13c2fcbac7c89ca478329b02b5ea552a45540bd920e7da7ea610178d14` |
| `081F6414`, checksum | `2E` | `d850108b420d448fb02a423345333c7a49cb092fadf3a03705d925d1f69106b8` |

The [native-context observer](../../../src/ot208/nvram_context.py) validates
code fingerprints, caller frames, the pathname, in-place ordinary RAM, source
digest and the seed pointer obtained through native object pointer `6704`.
It reads memory only; it does not perform copies, file I/O or cipher outputs.

## Approved virtual storage boundary

The [global HLE access policy](hle-access.md) supersedes historical restrictions
to the observed SE/outer return sites above. All callers can use the implemented
service with valid arguments and owned data. The adapter decodes read/write
from direction and create/update from the writer selector at `F+A4`; it no
longer infers permission or action from a saved return address. Code fingerprints
and the record/frame checks still validate the native ABI and data.

The explicit unlocked UI-first policy can encode newly created records using
an emulator-owned, public, reversible format. This is a compatibility format
for the virtual handset, with no claim of cryptographic security or physical
MT6223 compatibility. The firmware continues to perform its own stores,
checksum checks, filesystem calls and initialization decisions.

The explicit settings are `mode=ui-first`, `variant=alnl1-unlocked`,
`ram_size=0xa000`, `secro_policy=provided-clear` and `nvram_policy=virtual`.
The [virtual codec](../../../src/ot208/nvram_codec.py) XORs each little-endian
word with four bytes derived from SHA-256 over a public versioned domain,
the little-endian seed and the word index. This formula defines the virtual
format; it is not inferred as the hardware transform.

Initial ownership is admitted only by a completed native create/encrypt
operation. Verified updates may add new encoded versions for a path already
created in the runtime. Decryption preflights each complete encoded record
against a registry entry for that path and seed; unknown imported ciphertext
remains diagnostic. Enrollment does not follow a successful-looking checksum
alone, and a partially completed operation creates no trusted provenance.
The registry is currently in memory with `persistent=false`; process-restart
or imported-storage decoding is not established. Strict mode, the locked image
and unrelated SE operations retain their separate boundaries.

The `0x76C` operation has 475 output words. Raw SE-wrapper code then performs
two zero writes to BSRC without output reads. Those are trailer state changes,
not two extra record words or padding bytes. Their completion belongs in the
virtual operation's provenance guard.

## Validation and limits

The record identity, raw field offsets, code fingerprints, checksum and
RC4-derived state/payload hashes above were independently checked against the
external ROM and pre-encryption RAM capture. The reference C supports the
analysis but is not compiled or executed. Runtime behavior and raw instructions
take precedence over its inferred types and aliases.

The subsequent external `virtual-unlocked-nvram-first` run completes two native
create/encrypt operations, for `ST33A000` and `ST33B000`. Each consumes 475
ordered input/output pairs and the two source-only trailer writes. The registry
contains two path-specific entries and reports two completed encryptions, zero
completed decryptions, and no pending operation. It then stops on the next
unsupported halfword UART power command, zero at `80000314`, PC `081AC6F8`.
The encoded block SHA-256 for each path is
`0c6a5e9905b63c43dd278e8d8d1d8150be27254dfaa999348e8433174727eac2`.

That run establishes completed virtual encoding through the native transport.
It does not establish completed native file readback, a GUI transition, SIM
behavior, imported-storage compatibility or durable persistence.
