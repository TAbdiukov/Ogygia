# Security Engine boundary and optional compatibility experiment

Strict mode executes native seed/source writes and stops on the first enabled
cipher output read. The hardware algorithm is UNKNOWN. Original firmware
instructions, control/seed and the encrypted payload remain unchanged.
Normal bootstrap requires feature bit15 at `8000F018`; its explicit default
is now8000. Clearing it skips an early check but later hits an original assertion.

The observed register transport matches the
[manufacturer datasheet, section3.17](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=165).
The documented disabled bit allows passthrough; native mode14 does not set it.
Enabled output is never replaced by zero, identity or a guessed XOR/LFSR.

## Normal bootstrap operation still missing verified output

| Field | Native value |
| --- | --- |
| Control / mode | C02 / 2 |
| Seed | DBF74290 |
| Source | 082825B0 (file offset2825B0) |
| Length | 374 bytes (221 output words) |
| Ciphertext SHA-256 | `54db9102311c90ae4112be7d12f92b02d48a0a03fe74630dd5823981713cc80a` |

The plaintext describes MD5/SHA1 validation of original flash and SECRO
ciphertext. No authentic clear copy was found among the supplied original or
related images. Recomputing digests into invented metadata would not establish
its relationship to this ciphertext, so no such output is synthesized.

Further work is recorded in the [bounded research log](security-research.md).
An original-chip response trace/decrypted output for this operation and the
subsequent mode14 operation, or an established cipher plus required chip
parameters, would resolve this normal secure-boot boundary.

## Later mode14 operation and historical compatibility experiment

- Control word `0C0E@801700C0`, seed `FEDCBA98@801700C8`.
- Input words at `801700C4`, decrypted output words at `801700D0`.
- Actual source `083FA000`, length808 (514 words).
- Ciphertext SHA-256:
  `14b22401e41e030cd8522270dd5c2342afdbd052fe209158d56dbaa851b2449c`.
- Native destination is RAM `1E5A8`; only the guest's own stores fill it.
- `082825B0` instead identifies protected metadata. The initial source-pointer
  interpretation was disproved by the actual stack and subsequent load.

## Optional external replay

An explicit `ui-first` profile can supply a hash-guarded external reference
output for this one ordered operation. This is **EMULATOR POLICY**, not a cipher
implementation or a claim that the reference is authentic plaintext.
It does **not** resolve normal secure boot: this experiment explicitly clears
the feature bit and that configuration is now disproved as a normal boot policy.

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --set mode=ui-first --set feature_flags=0 --set security_replay=C:\reference\replay-manifest.json --output C:\captures\ot208-experiment
```

The JSON manifest must contain exactly these fields, with integer numeric values:

```json
{
  "firmware_sha256": "899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0",
  "source_offset": 4169728,
  "source_sha256": "14b22401e41e030cd8522270dd5c2342afdbd052fe209158d56dbaa851b2449c",
  "length": 2056,
  "seed": 4275878552,
  "mode": 14,
  "operation": "decrypt",
  "output_path": "external-output.bin",
  "output_sha256": "68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0"
}
```

The output path resolves relative to the manifest. Firmware, output, manifest
and runtime captures remain external; no reference bytes are bundled. The
model verifies complete firmware/source/output hashes, length, mode, seed,
every source word in order, and exactly one paired output read. Other operations
still trap. Strict mode rejects replay configuration. Trace and diagnostics
identify the policy and expose counts/hashes, not payload contents.

## Evidence and limits of the tested reference

The tested external `SECURE_RO` reference is2056bytes, SHA-256
`68d4728015be70a0c9266cf45a8c3f48edab0210778ee570c3d74b78171340b0`,
from the user's separate unlocked OT208 package. Its main ROM has related
version/OEM metadata but substantial code differences. Some resource blocks
match; this establishes related provenance, **not** original plaintext identity.
No independent matching original digest was found.

The configured `8000F018` flag0 follows a native path that skips authentication;
successful native parsing therefore cannot authenticate the replayed data.
Later original routine `080D3948` requires that flag and asserts when clear.
No observed eFuse activation or clock transition supports changing the flag by
PC or elapsed time. The earlier apparent unmapped pointer was assertion-dump
fallout, not evidence of additional RAM.
The controlled run accepted514 verified input/output pairs, then continued to
the next unsupported register. No function result, task/global table or return
address was patched. Compatibility of this external provisioning input is the
only conclusion; general decryption, device UID reconstruction and original
security contents remain UNKNOWN.
With the normal feature bit set, this mode14-only manifest correctly rejects
the earlier mode2 operation. It is a transport compatibility fixture, not a
workaround for the missing original security outputs.

Unit tests use independent synthetic data. Optional real replay tests require
both `OT208_FIRMWARE` and `OT208_SE_REPLAY`; unset inputs skip, not pass.
