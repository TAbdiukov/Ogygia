# Explicit ALNL1 unlocked scatter variant

The user's separate `OT208_ALNL1_Unlocked` package can execute its own bootstrap
and render the original 128x128 ALCATEL startup logo. It is a **different image**
from the original encrypted 4 MiB input. The launcher distinguishes them by
their content hashes. The locked image retains its native-logo support limit.

## Run and input identity

The default profile for a verified ALNL1 input selects the approved clear SECRO
provisioning and virtual runtime NVRAM policies. Supply `--config` to choose
another profile. Pass the external folder, its `ROM` member, or the original
`.7z` to either launcher. This explicit variant command retains the strict
first-frame setup for bootstrap checks.

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --set variant=alnl1-unlocked --set ram_size=0xa000 --headless --stop-at first-frame --output C:\captures\ot208-alnl1-logo
```

The loader checks the size and SHA-256 of each section and the scatter file.
The original `.7z` is 2,044,838 bytes with SHA-256
`6ea75ffe3791f793e8bdb266511de2036b1972e92b1575cfec309d43f03b3d05`.
The archive hash is checked before decoding. Its six members are read into
memory, verified individually and mapped with their native MAUI structures.
An archive repacked with different container bytes must be supplied as its
verified extracted directory. [Archive reader](https://pypi.org/project/py7zr/1.1.4/)

**CONFIRMED** input identities and runtime mapping:

| File | Address | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| ROM | `08000000` | 2631720 | `bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9` |
| CUSTPACK_ROM | `08283800` | 916948 | `034ce5ac97cd213c9dd827bb8b8d8b77806c4148e91f98fbe6f02a8952a0ea5a` |
| STUDYPARA_ROM | `083F8000` | 3436 | `014a7b96b89e7277a0b93587f0b133ee0d4682dce7ebf33eae3d2ee2b7bfa22f` |
| JUMP_TABLE | `083F9000` | 2072 | `1560512143f0888b4bc41b1db34b83e0018fdaa26a56170e38ac15422319c0ed` |
| SECURE_RO | `083FA000` | 2056 | `68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0` |

`scat.sca` is19859bytes, SHA-256
`57891b90890309a5fc3abd86f7474f753215bf29fb7595aa5e8f1f0000505f47`.
Its declared SRAM extent is `40000000..4000A000`. Mapping addresses agree with
native pointers in the supplied sections and their placement in the related
original image. Section headers are mapped guest data, not transport prefixes.

**EMULATOR POLICY:** the host constructs a4MiB flash view from those sections;
unprovided bytes remain erased `FF`. This is not a claim that the absent user
storage originally contained `FF`. The resulting view has SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Per-file hashes, paths, extents and this policy appear in `variant_metadata`
inside every diagnostic snapshot.

## Native bootstrap and observers

**CONFIRMED:** reset still executes the low window and native remap copy, but
code relocation starts at file offset `1A4`. For example, boot BLX destinations
are now `08192A1C`, `081002B0` and `081927C0`. Keeping the original fixed-PC
assertion observer at `081D4108` falsely classifies ordinary unlocked code as an
assertion. The unlocked observer instead uses raw-confirmed `081D3EAC`.

Original instructions produce the following copies before PC `08001450`:

| Source | Destination | Size |
| --- | --- | --- |
| `082729BC` | `0000478C` | `9B7C` |
| `0827C590` | `40000000` | `5EC0` |
| `0826EBEC` | `00000140` | `AA4` |
| `0827C538` | `000E0000` | `58` |

Variant assertions verify these copies and the native zero fills; no host
scatterload, task table or framebuffer is preinstalled.

**CONFIRMED static/runtime correspondence:** native keymap pointer `42DD8`
becomes `0823C1E8`; its41bytes match the original keymap, including physical
power contact6. The interrupt-map source moves to file offset `22DA74`.
The UI-key callback instruction moves to `0801F1B6`; key/event globals
`712BE/712C0` and handler table `7132C` stay at their original RAM addresses.
The observer follows the native kind3/null-column fallback to column0 in both
variants. These facts do not by themselves accept delivery of a host key.

## Narrow additional configuration

**CONFIRMED:** native `080EBE88` loads mode1 halfword pair `(0011,076C)` from
`08230B94`, writes `076C@80000318`, then `0011@80000328`. Only the unlocked
profile accepts this new pair. These are clock/power configuration commands,
not a successful peripheral completion or a range-wide MMIO fallback.

Copied native `40003324` reads/modifies the seven halfword event-enable latches
`80200150/154/158/15C/160/164/168`. The unlocked model accepts only the observed
zero-clearing halfword stores and zero reset reads. Nonzero event enables trap
until event generation is established; these initialization accesses do not
invent TDMA events or timing completion.

## Recorded acceptance and first continuation blocker

The2026-11-01 controlled run used the original supplied sections, the selected
unlocked profile, held-power boot policy and SRAM size `A000`. It returned0 at
PC `081A2AD4`, immediately after the actual LCD transfer store at `081A2AD2`.
The firmware's buffer at `59CE0` contains32768RGB565bytes. Source/canvas SHA-256:

`00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885`.

The runner retained the128x128PNG/raw capture and metadata. No Security Engine
seed, source or output operation occurred before that stop. This establishes
this variant's authentic startup frame, **not** permanent avoidance of the
Security Engine or authenticity of its SECURE_RO relative to the encrypted
original image.

Continuing the first-frame checkpoint originally reached PC `0000222E`, a
halfword `AA` command at `083A0AAA`, and stopped at the native user-storage NOR command.
The low-PC block at `2200` exactly matches this variant's ROM offset `26F890`;
the store corresponds to source `0826F8BE`. This is a guest-copied flash helper,
not application code originally located at file offset `222E`. Erased absent
user storage is consistent with native initialization, but filesystem or
persistence acceptance is still open.

The explicit unlocked profile now permits the supported in-memory halfword
program protocol only at flash offsets `3A0000..3F8000`, bounded by the scatter
user-storage allocation and the supplied STUDYPARA section. The original profile
keeps identification-only NOR. The copied helper also reads retained word
`80010050` at PC `000003BA`; readback requires a prior native word write and
remap state3. No reset value, adjacent-register read or access-width fallback is
created. See [native NOR evidence](flash-evidence.md).

**Historical strict-profile checkpoint:** the integrated continuation performs801 native halfword
programs, then stops at `080D68DC` on the first enabled Security Engine mode14
output (`C0E`, seed `FEDCBA98`). Source writes1, output reads0; no cipher result
is supplied. Both this variant and the original image retain the same first
frame SHA above. The original still stops at its separate mode2 output at
`080D6A4C`. The external section files remain unchanged; storage updates exist
only in the emulator's independent volatile array.

The unlocked bytes skip the earlier mode2 metadata operation because SECINFO's
preceding size word is `77777777`, larger than the native `1400` limit. The
normal feature flag remains `8000`; no emulator-side flag transition is used.
The final SECRO reader still selects enabled mode14 for the supplied
`SECURE_RO` input hash listed above. Native calls
`081A9D68 -> 080D6944 -> 080D6924 -> 080D6900 -> 080D685C` derive source
`083FA000`, length `0x808`, destination `1E5A8` and seed `FEDCBA98`.
The cipher wrapper explicitly clears DIS bit0 before its control store; passing
an odd mode would not produce passthrough. **No legitimate clear-data reader
was observed in this native path.** See the complete
[Security Engine call-chain evidence](security-engine.md#unlocked-package-still-requests-mode14).
The package name therefore does not establish that its sections can reach Home
without hardware-supported SECRO processing. The active
[unlocked compatibility profile](unlocked-progress.md) explicitly supplies the
package's exact clear provisioning data and virtual encoding for native-created
runtime storage. Those policies pass this boundary without implementing the
hardware cipher; unknown/imported ciphertext remains diagnostic.

Regression coverage includes synthetic external-section assembly/hash/mapping
failures, explicit variant selection, exact-width configuration boundaries,
the native callback fallback and optional real-image bootstrap/frame tests.
Real variant checks use `OT208_UNLOCKED_FIRMWARE`; unset input skips rather than
passes. The original-image checks still use their separate `OT208_FIRMWARE`.
