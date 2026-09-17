# OT-715 stream-task startup resources

The default OT compatibility profile supplies a bounded, provisional startup
record for `130E`, `130F`, and `1310` through `1314`. The original task,
resource directory traversal, getters, cache stores, validation, handle close,
and event loop execute unchanged. Strict mode supplies none of these fields.
This enables task initialization; it does not implement the task's active
stream-processing feature or invent a processing result.

## Binary evidence

The supported firmware SHA-256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses below use the live `03C...` code mapping. The raw file offset is the
address minus `03A00000`; the C representation uses corresponding `032...`
addresses. Raw instructions, including access widths and branches, are the
authority. In particular, the C representation incorrectly folds several
cached field reads to zero and omits an important capacity check.

Real reset stopped at getter `03C215BC`, `R1=130E`, `LR=03C27831`, with callers
`03C27971` and `03C27A29`. Native task `03C27A1E` calls state initializer
`03C2790E(0)`, which calls `03C27810` after creating its communication objects.
The following reads and stores are **CONFIRMED**:

| ID | Width | Getter return | Cache | Meaning established from native code | Provisional policy |
|---|---|---|---|---|---|
| `130E` | u8 | `03C27831` | `0308515A` | Equality to 1 enables an additional buffer/stream path | 0, optional path disabled |
| `130F` | u8 | `03C2785F` | `0308515B` | Equality to 2 enables a second processing pass | 0, observed single-pass branch |
| `1310` | u16 | `03C27849` | `03085150` | Compared with an incoming u16 result; larger result selects error `20` in state 1 | Opaque zero storage; consumer blocked |
| `1311` | u16 | `03C27875` | `03085152` | Maximum number of twelve-byte records; native check requires at most 132 | 132, bounded capacity |
| `1312` | u16 | `03C2788B` | `03085154` | Copied into outgoing message `2A00` at offset `16` | Opaque zero storage; consumer blocked |
| `1313` | u16 | `03C278A1` | `03085156` | Copied into outgoing message `2A00` at offset `14` | Opaque zero storage; consumer blocked |
| `1314` | u16 | `03C278B7` | `03085158` | Copied into outgoing message `2A00` at offset `18` | Opaque zero storage; consumer blocked |

These are not recovered factory defaults. The physical meaning and units of
the four opaque parameters remain **UNKNOWN**. No claim is made that zero is a
normal enumerated value of `130F`; it takes the original branch that omits the
explicit second pass. The feature's product name is not established.

Native `03C09EB6` is a buffer allocator, not an ADC request. It allocates a
`20 + 4*count` descriptor and `count` buffers of `1 << exponent` bytes, then
stores the capacity mask. With `130E=1`, `03C277E6` requests an additional two
buffers with exponent 11. With zero it omits that allocation. Reset helper
`03C276BA` likewise skips the optional descriptor when the flag is zero.

At `03C278CA..278D6`, the firmware checks `1311 <= 84` hexadecimal and reports
`10005004` if it fails. Fixed buffers allocated by `03C2771C` include a `63E`
byte record buffer and a `112` byte parallel buffer. Native `03C0AC64` installs
the capacity. `03C0AC7E` checks the count before copying twelve bytes and a
parallel halfword for each accepted `93` record. Thus 132 records use
`4 + 132*12 = 1588` of 1598 bytes and `132*2 = 264` of 274 bytes respectively.
The next record takes the original `10005000` reporting path before writing.
This establishes the storage bound, not the quality of an active algorithm.

The initializer returns to the original receive loop at `03C27A4C`; it does
not send a display command as a host replacement. Later native producers
`03C27D18`, `03C27D98`, and `03C27E16` can form message `2A00` through
`03C2703C`/`03CD8190`. The current runtime resolves identifier `2000` through
`03CD8118` to the main GUI application's native mailbox. Unknown parameters
are blocked before these producers execute.

## Scope and guards

The existing `FactoryResourceFallback` owns this family; there is no new device
or general callback framework. The existing exact-image, erased-tail,
directory-link and original resource ABI guards still apply. Family guards
also validate live initializer/consumer instructions, relevant literal pools,
the owned tag-13 record, and the twelve-byte cache tuple.

Opaque getters accept only their four original initializer return addresses,
the `SP+4` output pointer and the handle stored at the current stack pointer.
Their length metadata remains accessible. The initializer is allowed to copy
the opaque halfwords into their known cache slots, but later processing stops
before the three message producers or the comparison at `03C28066`. These
are guards around known native consumers, not arbitrary successful returns.
Native flag exports at `03C2810A` and `03C28114` retain their own loads/stores
and require the unchanged cached policy.

Any future request to enable the optional stream, change the cache, or use the
unknown processing parameters needs additional evidence and tests. This
profile does not authorize an arbitrary caller to consume opaque values, nor
does it claim that the feature is operational. LG paths and generic ARM code
are unaffected.

## Validation

`tests/test_ot715_stream_resources.py` executes the original external firmware
initializer, all seven getters/cache stores and handle close, both flag
exports, the zero-flag reset branch with an intentionally invalid optional
pointer, and the original record accumulator through its 132-record bound.
Negative cases cover opaque getter callers/output pointers, known active
consumer boundaries, modified instructions/literals/record data and cache
changes. The isolated resource fixture supplies only RAM and the existing
test mutex stand-ins; the resource and stream instructions are original.
With `OT715_FIRMWARE` set to the external image, the 35 dedicated tests and
41 existing factory-resource tests passed together (76 passed). This focused
check does not substitute for the separate LG regression run.

A separate real-reset run completed this initializer once without hitting an
opaque consumer guard, then reached an unrelated DSP power command `0010` at
`03C0B27E`. That run reached tick 7512 and 145 native context installations.
It is evidence of startup progress, not a recognizable frame or working menu.
No stream code or input firmware bytes were patched.
