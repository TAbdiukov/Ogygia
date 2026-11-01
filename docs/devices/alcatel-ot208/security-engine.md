# Security Engine boundary and optional compatibility experiment

Strict mode executes native seed/source writes and stops on the first enabled
cipher output read. The hardware algorithm is UNKNOWN. Original firmware
instructions, control/seed and the encrypted payload remain unchanged.

The observed register transport matches the
[manufacturer datasheet, section3.17](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=165).
The documented disabled bit allows passthrough; native mode14 does not set it.
Enabled output is never replaced by zero, identity or a guessed XOR/LFSR.

## Exact native operation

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

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --set mode=ui-first --set security_replay=C:\reference\replay-manifest.json --output C:\captures\ot208-experiment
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
The controlled run accepted514 verified input/output pairs, then continued to
the next unsupported register. No function result, task/global table or return
address was patched. Compatibility of this external provisioning input is the
only conclusion; general decryption, device UID reconstruction and original
security contents remain UNKNOWN.

Unit tests use independent synthetic data. Optional real replay tests require
both `OT208_FIRMWARE` and `OT208_SE_REPLAY`; unset inputs skip, not pass.
