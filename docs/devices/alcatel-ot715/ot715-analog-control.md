# OT-715 state-one analog control resources

`ot715.analog_control` bounds two additional fields of the default OT-only
factory-data compatibility profile. `--no-factory-resource-fallback` disables
this profile. Original resource getters, byte loads, packet construction,
serial transactions and request scheduling remain native ARM/Thumb execution.
The supplied firmware file is unchanged.

## Evidence and provisional values

The authoritative compiled tag-11 metadata is at physical `0x03F0BFE8`
(raw file offset `0x50BFE8`). Field `0x1159` occupies offsets 400..404;
`0x114E` occupies 352..353. Their original lengths remain four and one bytes.
No authentic factory values were recovered from the supplied image.

| Field | Compatibility value | Native meaning established |
|---|---|---|
| `1159` | Four zero bytes | One byte per battery type; clears a two-bit board-control field while retaining the cached lower six bits |
| `114E` | One zero byte | Period magnitude; zero selects the native no-submit path |

Both values are **PROVISIONAL** policy. In particular, clearing the first
field does not establish that physical charging is disabled. Its electrical
meaning is **UNKNOWN**. No calibration-valid flag or error state is repaired.

Original initializer `0x03C084DA` calls `0x03C083C8(1)`. This writes selector 1
to `0x0307FF9D`; `0x03C083FA..83FE` obtains `1159`, and `0x03C08404` reads a
byte indexed by the battery type at `0x0307FFA4`. Its direct callee
`0x03C1B4BC` preserves `cached_byte & 0x3F`, ORs the selected byte into it,
and sends the original two-byte packet at `0x0307DFA3`. The command is `CE`.
The corresponding native read helper masks the `EE` reply with `C0`, supporting
the two-bit field interpretation. These accesses and bit operations are
**CONFIRMED**; the decompiler incorrectly replaces retained low bits with
constant `3F` and folds the runtime type index to 126.

At the observed startup call, the command cache was `CE A0`; the new zero byte
therefore produces `CE 20` through the original serial writer. Cached bit `10`
is clear. The guard rejects contexts where that ADC-start bit is set, instead
of accidentally starting another conversion through a preserved low bit.

The same function selects `1156`, `1157`, and `1158` for states 2, 3, and 4.
Those fields remain unsupported. The default switch arm also covers invalid
selectors, so `1159` is guarded to the established state 1, rather than letting
all default-arm values use the profile.

## Native period behavior

Next, `0x03C08366(1)` cancels/resets the existing request through original
`0x03C095CE`, obtains `114E` at `0x03C08396`, and reads its byte at
`0x03C0839A`. It stores the zero-extended magnitude in the existing descriptor
at `0x0307FF4C`, reached through `[0x0307FF20 + 8]`. The firmware itself sets
unit byte 5 and periodic flag 1 at descriptor offsets 6 and 7.

At startup, analog-state byte `0x0307FF9B` remains 9, so `0x03C08416` skips
submission. Independently, original `0x03C095A0` returns zero at
`0x03C095B0..95B2` when a nonnull descriptor contains magnitude zero, before
the request dispatcher or timer allocator. This is the established no-periodic-
request boundary. The host does not return success or skip guest instructions.

A positive interval would use original `0x03C38E44` and copied low converter
`0xB44C` (raw offset `0x5125D4`). Unit selector 5 multiplies the magnitude by
7680 and rejects values above 2581; all byte values fit. Physical time units
remain unproven. The compatibility profile supplies no positive period.
Companion periods `114D`, `114F`, and `1150` also remain unsupported.

## Guard boundaries

Every owned getter validates both immutable field payloads, the complete
original tag-11 metadata, and the original consumer/helper instructions and
literal pools. Further checks enforce:

- The owned `1159` pointer, native selector 1 and battery index 0..3 matching
  the live type byte before the indexed load.
- The original load-to-control-call stack, Thumb return address and zero
  argument, with command `CE` and the ADC-start bit clear.
- The owned `114E` pointer and native descriptor consumer, followed by the
  actual zero/unit-5/flag-1 stores to the known descriptor.
- A previously completed native period initializer and unchanged zero
  descriptor before later submission. The no-submit branch is observed.

Unknown fields, altered code/data/pointers and unestablished contexts trap.
Counters appear under `factory_resources.analog_control` in snapshots.
The helper installs only observation/guard hooks; it does not write CPU
registers, request descriptors, board packets or calibration state.

## Validation

`tests/test_ot715_analog_control.py` executes the external original getters,
indexed control load, packet builder, descriptor initializer and no-submit
branch. It tests all four battery rows, preservation of different cached low
bits, strict unsupported fields and rejected pointer/type/state/cache/code/
metadata changes. Active timer dispatch/allocation is forbidden in the zero
period fixture. These isolated ABI cases supply explicit RAM state and the
existing resource-mutex test stand-ins; they do not claim RTOS boot.

A historical invalid-header real-reset case used the original RTOS and serial writer through
the stable return checkpoint `0x03C0841E`. It observes the completed `CE 20`
transaction, no new ADC conversion, native period initialization and unchanged
analog state 9, calibration-valid byte zero and invalid calibration marker
`FFFF`. It compares NOR contents immediately before and after this operation;
earlier native filesystem formatting is permitted. The external firmware
hash is checked unchanged. No graphical or interactive milestone is inferred
from this analog initialization.

These state9/validity0 observations predate the2026-10-07
[coherent virtual factory tail](ot715-factory-resources.md); they do not describe
the current calibrated profile. The operation still leaves analog state and
validity decisions to the original code.

With `OT715_FIRMWARE` set, the historical dedicated suite passed **39 tests**, including
the real-reset case. All dedicated cases require the external firmware and
skip when it is absent. The existing analog flag/request suites also passed
**43 tests** after the new resource integration.
