# OT-208 locked and unlocked firmware boot comparison

Both firmware variants draw the native startup logo. The locked dump then
requires a hardware decryption result that the emulator cannot supply. The
unlocked ALNL1 package skips that first request through its own firmware logic
and supplies provisioning data for a later request. The unlocked compatibility
profile reaches native no-SIM Home. [Startup-frame evidence](first-frame.md)

## Locked image

In the original JRD23 SP1 V28 F1 dump, the `SECINFO` length word is `0x374`
(884 bytes), within the firmware's `0x1400` signature-size limit. The boot code
submits the encrypted flash verification block to the MT6223 Security Engine in
mode 2. The emulator reaches the first 32-bit read of the decrypted-data
register at `0x801700D0`, with guest PC `0x080D6A4C`, and stops diagnostically.
The hardware cipher and authentic decrypted block remain unknown. The normal
launcher stops at `0x081A3010`, immediately after the startup-logo transfer
completes. [Locked trace evidence](runtime-discoveries.md) · [Startup-frame stop](first-frame.md#reproduction)

## What changes with ALNL1

The ALNL1 ROM has `0x77777777` in the length word immediately preceding
`SECINFO`. That exceeds the same limit, so the native code continues without
issuing the mode‑2 request. The normal feature flag stays at `0x8000`.
The firmware still requests an enabled mode‑14 decrypt of its 2,056-byte
`SECURE_RO` section. A strict run stops at the first decrypted-data read,
at guest PC `0x080D68DC`. [ALNL1 native call-chain evidence](security-engine.md#unlocked-package-still-requests-mode14)

For the verified ALNL1 image and the matching native request, the unlocked
profile supplies the archive's `SECURE_RO` bytes as 514 output words. The
firmware's own instructions write those words into RAM. Subsequent native
NVRAM operations on records created during emulation use a separate virtual
encoding. Both behaviors are emulator compatibility policies. [Clear provisioning policy](unlocked-progress.md#approved-clear-provisioning-policy) · [Virtual runtime storage](unlocked-progress.md#approved-virtual-runtime-storage)

## Would supplying ALNL1 SECURE_RO help the locked image?

Those bytes relate to the later mode‑14 request, where the original dump
contains different ciphertext. The locked image first needs the authentic
output of its separate mode‑2 verification block.
A historical controlled replay supplied all 514 ALNL1 words to the original
firmware's mode‑14 operation after skipping the earlier check. The original
firmware later asserted because that experiment had cleared a required feature
flag. The replay showed that the firmware could consume the supplied words
under those conditions. Their identity as the original dump's decrypted
`SECURE_RO` remains unverified. [Historical replay evidence](security-engine.md#evidence-and-limits-of-the-tested-reference)

## Regression evidence

On 2026-12-04 at source revision `dbfb6b6`, both external firmware inputs were
configured for the OT-208 regression. The strict firmware checks reproduced
each image's own Security Engine stop. The locked headless launch reached
the native logo. The verified ALNL1 archive booted with the unlocked
compatibility profile to native no-SIM Home at `0x0801C642`. Across the OT-208
suite and relevant shared checks, 9,459 cases passed, 7,471 skipped, and zero
failed. Skips included scenarios that require external native checkpoints,
captures, save states or replay inputs. [Strict firmware regression](../../../tests/test_ot208_security_operation.py) · [No-SIM checkpoint evidence](no-sim-ready-checkpoint.md)
