# Native handset identity

## Source and cause

The supported image's physical `*#06#` path obtains equipment identity from
the NOR identification/OTP command interface, not the SIM or ordinary writable
filesystem. The physical chip response is absent from the supplied array dump.
Its actual handset identity remains **UNKNOWN**.

Original ARM/Thumb instructions establish this path (**CONFIRMED**):

| Step | Original code / data |
| --- | --- |
| Recognize service code | `03D0BFA6` compares five bytes with `*#06#` at `03D52184` |
| Reply / identity request | Native reply82, then `03D13E58` / `03D0CE02` → `03D0C3BC` |
| Read equipment identity | `03D3D6A8` → `03CF3F20` → `03D4E568` / copied `0000800C` |
| Factory query boundary | Exercised query98 branch, modeled pair20:A0, halfwords `03A0010A..03A00118` |
| Copy / checksum | `03CF3F20` prefixes08 and copies eight bytes; `03D0C368` computes a decimal check digit from14 body digits |
| Packed conversion | `03D0E86A` → `03D0E704` reads low nibble first; `03D0C3BC` skips the type nibble and copies15 characters |
| Native UI | `03D79312..56` formats14 body characters, a hyphen and the check digit; native text copy constructs the IMEI view through context pointer `030989AC` |

The source is a new native query transaction on each getter, not its observed
startup cache at0300C140. The old compatibility query supplied ASCII
`OT715EMU00000001`. Its first byte,4F, begins with packed terminator F.
The original converter therefore returned zero without writing its output.
The caller does not test that result: it still copies14 old stack characters
plus its computed check digit.

The pair20:A0 selects the original branch exercised by the virtual board;
it is not a recovered physical chip identity. Other identification branches
and their physical OTP layouts have not been established for this dump.

For each displayed digit, ASCII positions0..13 originate from query nibbles1..14
in low-first order: the first digit is byte0's high nibble, the second byte1's
low nibble, and so on through byte7's low nibble. Position14 comes from the
original checksum routine. Nibble0 is type/oddness metadata and is discarded;
the original display inserts a hyphen before the check digit. SIM files never
supply any of these digits.

Fresh no-SIM and SIM-present captures reproduce the reported garbage. Repeating
the service code after C changes stale characters while factory source bytes
remain identical. Narrow observations identify request pointers in those stale
bytes: no-SIM requests use03012280 then030126F0; SIM requests use03011F2C then
030119A0. This is invalid compatibility data exposing native uninitialized
scratch, not evidence of a heap overlap, changed SIM identity or corrupt mapping.
The decompiler's small local-array declarations do not describe the complete
original stack frame; tests execute the binary.

A replay of the exact preceding board policy, restored from its recorded
native Home checkpoint, also enters Settings physically, returns with C and
requests the service code again. At guest tick10582, the source buffer at
030739B8 is still `08 4F 54 37 31 35 45 4D 55`. The converter returns0;
scratch at030739A8 is unchanged. The fourteen copied character bytes differ:

| Before-fix SIM scenario | Fourteen stale character bytes, hex |
| --- | --- |
| Fresh immediate request | `AE D0 03 D0 71 0D 03 2C 1F 01 03 00 00 00` |
| Repeated request | `AE D0 03 D0 71 0D 03 A0 19 01 03 00 00 00` |
| After native Settings and C | `AE D0 03 D0 71 0D 03 68 17 01 03 00 00 00` |

The original UI and LCD consume those same bytes, followed by check digit8.
The Settings replay uses exact prior identity/state modules and preserved
inputs; it is a restored before-fix diagnostic, not a final-source fresh-reset
measurement. The corrected scenarios below use uninterrupted fresh resets.

## Correction and lifecycle

Only the supported OT compatibility board's existing query table changes.
Its first eight bytes are now `9A 09 17 05 00 00 00 31`, a deliberately
synthetic equipment identity, `990715000000013`. This is not a recovered real
handset identifier or a registered assignment. The existing second eight bytes
remain opaque `00000001`; their physical meaning is unknown.

Original decoder `03C8D4DC` establishes low-three-bit type2, bit3 oddness and
15 decimal digits, hence header nibble A. Original `03D0C368` independently
computes check digit3. All native conversions, copies, service replies and
rendering still execute. No service-code hook supplies text or a success flag.
The original phone displays `99071500000001-3`, then its original version
footer `V    103 02`.

This virtual factory identity is immutable board data, independent of SIM,
UI activity and NOR deltas. Reset and a new process recreate the same query
response. Native NOR persistence is unchanged: no identifier is inserted into
array bytes or a made-up filesystem record. Other native identity-dependent
checks also consume these corrected bytes; their computations are not bypassed.
Query addresses, widths, command sequencing, unknown-read diagnostics and
strict-mode behavior retain their preceding guards.

Save-state configuration includes `packed-equipment-identity-v1` and query
bytes. Loading also validates restored query words and policy metadata.
Earlier ASCII-board archives are incompatible because their RAM already holds
invalid identity caches; changing only the reconstructed device would leave
those caches stale. NOR deltas are retained separately from archives. Native
game/language and copied existing-NOR checks establish only their exercised
paths; other identity-bound records and security functions remain unverified.

## Reproduce

With the supported external image, use a new output directory:

```powershell
.venv/Scripts/python.exe -X utf8 -O scripts/validate_ot715_imei.py C:/firmware/ot715.dat --output artifacts/devices/alcatel-ot715/imei-check
```

The tool uses original physical keys, observes original source/conversion/copy
instructions, records RAM pointers and raw bytes, and captures the actual LCD.
It compares repeated requests, Settings/C, SIM policies, save/load and separate
PC/time-zero processes loading only saved NOR deltas. These instrumented runs
are correctness checks, not startup-performance measurements.

## Native validation, 2026-10-06

Five isolated final workers execute16 original service-code requests. All
produce `990715000000013`; their actual LCD bytes match the original live GUI
surface after the native renderer returns. Captures were also reviewed visually.

| Controlled scenario | Original getter / displayed identity |
| --- | --- |
| Fresh reset, no SIM; immediately / repeat / save-load | Stable `990715000000013` / `99071500000001-3` |
| Fresh reset, SIM; immediately / repeat / Settings and C / save-load | Same |
| New process with the no-SIM worker's NOR deltas, PC/time0 | Same, including repeat and save-load |
| New process with the SIM worker's NOR deltas, PC/time0 | Same, including repeat and save-load |
| Copied existing user NOR, fresh SIM boot / repeat / save-load | Same; original input file unchanged |

Both cold readers reproduce the original writer's factory bytes and original
ASCII conversion. Their clock/footer pixels may differ legitimately; the IMEI
digits do not. Protected array/resource bytes and external inputs are unchanged.
The existing-NOR result covers this copied file and its exercised routes, not
every potential identity-dependent security record.

Separate focused runs pass12 query/restore-policy cases,24 native
getter/checksum/decoder cases,12 in-flight QUERY/archive cases and11 diagnostic
evidence checks, with no skips. Both backend choices execute the original code.
Windows Unicorn constructors emitted handled exception diagnostics during
the24-case run; it completed with exit0 and no failed tests.

The native milestone coordinator also passes fresh Killer Expo, the original
state0x40/initializer03EEC6D8 route and physical digit6/action15 at03EE519A,
controlled movement versus no input, and native English persistence. Language
is selected through physical Tools/Settings/Language keys; original writes
622B=01 and6205=04 finish through the delayed NOR lifecycle. Its separate
PC/time0 reader uses only saved deltas and obtains1/4 through original getters.

Debug and Release are rebuilt and installed through the normal merge workflow.
Their runtime self-tests and eight package checks pass: four OT SIM/no-SIM
startup runs, including copied existing NOR, and four LG display/key/audio/AT
checks. OT startup PCM remains67,294 frames with SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`;
its original stop/release/cleanup sequence is unchanged.

The complete final-source suite runs separately: **5,658 passed, 27 skipped,
3 failed**, in 2,639.56 seconds. Source, tests and native DLL remain unchanged
throughout. The skips comprise 23 unavailable optional native-export checks
and four host symlink-capability checks; they are not passes. Composer,
Converter and Names exit when their validators exhaust their existing
75-second host-wall budgets during parallel validation/build work.
An unchanged sequential rerun then passes Converter and Names, but Composer
again reaches that limit, after its first native playback/cleanup. These
results are retained separately; there is no all-green full-suite claim.
LG and generic production source are unchanged.

One separate Composer diagnostic with `--seconds 150` also expires, in
151.20 seconds. It reaches original idle only at 128.52 seconds, executes six
of twelve steps, and completes/frees its automatic preview. It does not reach
the second audition and cannot establish a complete route or a test pass.
It overlaps the large installed-file audit and is not a quiet performance
measurement. The preceding 75-second rerun ends with the native notification
depth at1 and FIQ disabled, so its callback guard refuses admission; whether
this is transient host-throughput pressure or a longer native wait remains
unresolved. The test and device guards have not been loosened. The remaining
action is a separate LG callback-admission/host-throughput investigation with
controlled load, rather than attributing this to the OT identity correction.
The unchanged failing command is:

```powershell
.venv/Scripts/python.exe -X utf8 -m pytest -p no:faulthandler tests/test_composer_firmware.py::test_original_composer_preview_stop_repeat_and_native_cleanup -q
```

Private evidence is separated under
`artifacts/devices/alcatel-ot715/imei-20261006/` and
`artifacts/shared/imei-20261006/`; captures, firmware and NOR are not committed.
