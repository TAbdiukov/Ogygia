# Security Engine research results

The MT6223 register transport is established by the original firmware and
native execution. The enabled transform, its internal parameters and authentic
outputs for the original mode-2 and mode-14 operations remain unknown.
[Boot boundary](security-engine.md)

## Evidence classifications

**Confirmed:** the firmware uses the Security Engine control, source, seed and
encrypted/decrypted output registers. MediaTek documents the chip identity,
custom seed and internal reproducible noise as inputs. Both observed firmware
modes keep the engine enabled. [MT6223 datasheet, section 3.17](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=165)

## Supplied unlocked package

| External section | Original flash offset | Equal bytes | Main differences |
| --- | --- | --- | --- |
| `JUMP_TABLE` | `0x3F9000` | 2,070 / 2,072 | Two product-string bytes |
| `STUDYPARA_ROM` | `0x3F8000` | 3,411 / 3,436 | One product letter and twelve relocated pointer halfwords |

The sections establish related flash data. The original image has no matching
aligned 32-byte blocks for the supplied ALNL1 `SECURE_RO`. The original
mode-2 block is distinct from the ALNL1 flash-tool placeholders.
[Verified ALNL1 inputs](unlocked-variant.md#run-and-input-identity)

## Public code and document checks

The inspected legacy MediaTek flashing interfaces delegate the enabled
transform to hardware. The MT6225 target SST library at the pinned source
revision contains a return stub for `SST_Secure_Algo`. This is evidence about
that build. The published register interface and inspected code leave the
cipher formula unresolved. [Pinned SST source inventory](https://github.com/mtek-hack-hack/mtktest/tree/98370766a36fffb8b0dde1cc6dd144599ea184f6)

## Legacy download-agent follow-up

Static inspection of `MTK_AllInOne_DA_v5.1624.00.00` found an MT6223 record
whose SECRO receive path checks the transport checksum, encrypts in mode 14,
and writes to flash. The paired path decrypts in mode 14. Both run through a
hardware register wrapper. **Inference:** the clear SECRO file is host
provisioning input that the target encrypts before storage. The relationship
to the original dump's ciphertext remains unverified.
[Download-agent container](https://github.com/bkerler/mtkclient/blob/main/mtkclient/Loader/MTK_AllInOne_DA_iot.bin)

## Implementation consequence

Faithful original-image continuation requires authentic ordered hardware
responses or a verified transform with the appropriate chip parameters. The
emulator's ALNL1 provisioning behavior is bounded to the verified supplied
package and matching request. [Clear provisioning contract](unlocked-progress.md#approved-clear-provisioning-policy)
