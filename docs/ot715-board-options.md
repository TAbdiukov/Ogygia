# OT-715 provisional output configuration flags

The factory-resource adapter, enabled by default for OT-715, supplies only `170D=0` and `170E=0` for
the original initializer at `03C027D6`. Both are provisional configuration
choices, not recovered board values. Their exact physical functions remain
unknown. They provide neither peripheral status nor a completion result.
`--no-factory-resource-fallback` selects strict mode without these synthetic values.

The supplied binary establishes the access widths and branches:

| Field | Original instructions | Effect of the supplied zero |
| --- | --- | --- |
| `170D` | `03C02838` loads literal `170D` from `03C02B4C`; `03C0283A` calls the native getter wrapper; `03C0283E` loads one byte | The native conditional reaches `03C02862` and writes halfword `3` to `06008034`. It skips the alternative `0600E808`/`0600E800` configuration branch. |
| `170E` | `03C0286C` loads the same literal and adds one; `03C02870` calls the native getter wrapper; `03C02874` loads one byte | The native conditional skips OR-ing `0100` into the halfword at `06000004`. Subsequent native stores still write `8003` to `060080AC`, `3` to `06008028`, and zero to RAM halfword `0307EB80`. |

The wrapper at `03C21880` uses the original tag17 handle stored at `03084656`.
The synthetic type-1000 record exposes exactly one byte for each supplied ID.
Other IDs remain unsupported. No instruction bytes, CPU result registers,
hardware read values or flash contents are changed by this data policy.

The adapter's existing exact-image and erased-tail guards apply. Each lookup
and length request for these fields additionally checks the live initializer,
its literal pool, the getter wrapper and its handle literal, and the entire
synthetic tag17 record. Mutation stops lookup before the supplied field is
returned. The initializer consumes each pointer immediately; no cached pointer
or indexed table is introduced by these two fields.

`tests/test_ot715_board_options.py` passed 13 tests with external
`OT715_FIRMWARE`. Tests execute original getter/length routines and two native
initializer slices. The first slice stops before the unrelated device-gating
call; the second reconstructs the known saved frame and runs through the
original return. Passive test memory records the expected stores; optional
register branches remain unmapped so an incorrect branch fails. These tests
do not claim to execute the complete initializer or model its peripherals.
They also cover changed code, literals, indices and payload, unsupported IDs,
and unchanged NOR. Without external firmware all 13 tests skip.
