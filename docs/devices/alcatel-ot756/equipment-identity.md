# Virtual equipment identity

Ordinary OT-756 launches now supply packed identity bytes
`9A 09 57 06 00 00 00 71` to the existing eight-byte NOR-property input.
The deliberately synthetic identifier is `990756000000017`. It is neither
recovered factory data nor a registered equipment assignment. No real handset
identifier, SIM identity, firmware bytes or NOR delta is changed.

## Cause and original representation

The preceding default, `09 00 17 08 10 13 1B 0F`, was arbitrary virtual data.
The original identity getter treats it as packed digits, low nibble first.
Nibble `B` becomes `#`; nibble `F` terminates conversion early. Its caller still
copies fifteen character positions. The native consumer therefore reproduces
non-decimal output, independently of the SIM. This resembles the
[OT-715 identity issue](../alcatel-ot715/ot715-imei.md), but the following
OT-756 instructions and tests establish this correction independently.

| Original OT-756 code | Consumed behavior |
| --- | --- |
| `03D060C4` → `03D36A32` → `03D47E18` | Read the configured eight bytes through `03B4D664`; native wrapper prefixes length eight and copies the bytes |
| `03D06070` | Calculate the check digit from fourteen packed body digits |
| `03CE8D42` → `03CE8BDA` | Convert low nibble first, including special nibbles and the `F` terminator |
| Getter tail at `03D060F2` | Discard the first converted metadata character, replace the final character with the calculated check digit, and copy exactly fifteen characters with a leading length byte |

The corrected input starts with metadata nibble `A`, followed by the fourteen
body digits and a check digit. The original getter computes final digit `7`
itself: changing the supplied final nibble to zero still produces the same
fifteen characters. No formatter, service-code response or displayed text is
substituted by the host. The general NOR-property endpoint still accepts an
explicit eight-byte input and retains all its image, extent and transaction
guards. Other identity-dependent security or cryptographic behavior remains
unverified; no AT command or handset-screen acceptance is inferred from these
getter fragments.

## Launch and saved state

The new runtime-profile SHA-256 is
`9b266d6bbf2b24ac005a639b7525b888a2d060183888d57cd97de5d8532988d1`.
The diagnostic constructor still leaves this optional input disabled. Explicit
JSON/profile bytes and old save-state profiles remain exact. Loading an old
checkpoint does not replace its configured bytes or cached RAM, and its normal
Reset action retains that loaded profile. No state migration silently changes
identity.

To use the corrected default while retaining committed phone storage, close
the old session and start a new one without loading its checkpoint or supplying
the old complete profile. Select the existing NOR delta separately:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --nvram C:\phone-state\ot756.nv --output artifacts/devices/alcatel-ot756/identity-current
```

Use your existing NOR path and omit `--sim` when appropriate. Keep the output
directory separate from that file. Do not request `--fresh-nvram` to retain its
committed settings. An explicitly supplied profile may instead select
`"virtual_nor_property": "9a09570600000071"`. This is a reproduction procedure,
not a newly measured complete reset-to-Home or visible `*#06#` result.

## Focused validation

The checks use a detached `0ebd2d1` checkout with only the identity/default test
changes and matching native libraries, plus the validated external OT-756
image. The original complete getter runs with declared stack/output inputs;
these are controlled fragments, not fabricated boot or UI arrival.

`focused-125-imei-20261026` records **83 passed, 1 failed**, no errors/skips.
The failure compared opaque Unicorn context objects by identity in a new
archive assertion. Replacing that comparison with full exported CPU/CP15 state
preserves its assertions; the affected-case `focused-125-r2-imei-20261026`
passes **1**, no failures/errors/skips. All **84 distinct selected cases** now
have passing outcomes. Source/test/library pins remain unchanged during each
run. The original failed report is retained.

Coverage includes the prior non-decimal output, exact `0F` plus fifteen ASCII
digits, native check digit, bounds/callee registers, different old scratch
bytes, repeated requests, save/load replacement and explicit old profile
preservation, plus runtime-profile and retained NOR input/state checks.
Separate missing-file and wrong-model firmware inputs each produce the expected
setup error; they are not native passes or skips. Full regression is deferred.

Ignored reports, logs and JUnit files are under `artifacts/shared/ot756-port/`.
The 125 report SHA-256 is
`bbf84994ee33575e6d2413ff7401fad3806e25ecf1b14a706d8f9cffa9366da4`;
125-r2 is `93b231ef7d83ccd1fbb309d3531f330ffc6c687eaaabbb68b1afb19868091bf8`.
