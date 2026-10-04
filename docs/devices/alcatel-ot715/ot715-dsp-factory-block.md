# OT-715 missing factory block1401

The original startup path reaches missing resource `1401` after the native
sound setup. The preceding full-reset capture stopped at tick7427, after
409 context installations and 13 completed DSP transfers. Its getter PC is
`03C215BC`, LR is `03C3A609`, and the saved outer return is `00016D13`.
This identifies the packet builder below; the caller is not the generic
resource wrapper at `03C21880`.

The adapter supplies an **explicitly invalid** 64-byte virtual block:
63 zero bytes followed by `01`. Its purpose is to represent unavailable data
and exercise the firmware's existing checksum-failure branch. These are not
recovered calibration values. The block's physical meaning and real contents
remain **UNKNOWN**. The policy is **PROVISIONAL**.

All instruction findings below are **CONFIRMED** from the external raw image
with SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses are runtime addresses, including the original code copied to low
RAM. Low-code bytes are at file offset `00507188 + runtime address`; ordinary
flash addresses use file offset `address - 03A00000`.

## Original getter and byte layout

The direct call chain is:

```text
03CC0534 -> 03CDB5AC -> 00016D0C -> 0002F9B8 -> 03C3A524
```

`03CDB5AC` and `0002F9B8` are interworking trampolines with target literals
`00016D0D` and `03C3A525`. The low wrapper saves the outer Thumb return
`00016D13` while the builder runs.

Original initializer `03C3A5D4` opens tag14, stores its native handle as a
halfword at `03098830`, and sets the byte at `0309882E` to one. Helper
`03C3A5F0` requires that initialized state. Its `BL 03C215BC` at `03C3A604`
requests identifier1401 from literal `03C3A678`; the return LR is `03C3A609`.
It copies the returned pointer to the caller and stores byte `40` as its
length at `03C3A614..61C`: the block is exactly 64 bytes.

Helper `03C3A624` accepts logical indices below16 and repeats the same native
getter at `03C3A63E` (return LR `03C3A643`). `LDRB` at `03C3A64E` reads an
offset from original ROM table `03C4807C`; `03C3A650` adds that offset to the
block pointer. The sixteen offsets are:

```text
27, 40, 13, 4, 19, 8, 47, 34, 53, 26, 16, 37, 3, 51, 31, 44
```

The C representation incorrectly reduces important parts of these helpers
to zero/null results. It is useful for finding their callers, but the raw
instructions establish the getter, access widths and indices.

## Native checksum failure and packet construction

The builder at `03C3A524` obtains the block and calls checksum helper
`03C3A656`. Its `LDRB` at `03C3A660` and following `EORS` compute the XOR of
bytes0..62. It skips byte63. Helper `03C3A670` returns block+63, and `LDRB` at
`03C3A53E` reads the stored checksum. `CMP` at `03C3A540` selects a native
valid flag, stored at stack+0C by `03C3A54A`.

For the provisional block the computed value is zero and the stored value
is one. The native comparison therefore produces valid flag zero. No hook
changes that comparison, its result or the program counter.

The original loop still requests all sixteen indexed pointers, two per output
word. At `03C3A584..588` it initializes R1 and R2 to zero and tests the valid
flag. `BEQ 03C3A598` at `03C3A58A` skips the three decoded-data byte loads.
`STRH R0,[R1,#6]` at `03C3A5A6` consequently writes eight native zero words
to `0309880E..0309881D`.

For comparison, the checksum-valid path would form word i from:

```text
((block[indices[2*i]] ^ block[0]) << 8)
    | (block[0] ^ block[indices[2*i+1]])
```

That path is deliberately unsupported by this adapter. No valid calibration
is fabricated. The guard traps if any of its decoded-data loads executes
during an authorized invalid-block transaction.

The original header stores at `03C3A5B6`, `03C3A5BA` and `03C3A5BE` produce
the following eleven halfwords at `03098808`:

```text
0B37 F008 0000 0000 0000 0000 0000 0000 0000 0000 0000
```

The first high byte is the native length, eight words plus three header
words. `F008` is a confirmed packet field, but its physical interpretation is
unknown; this evidence does not establish it as a DSP address. At `03C3A5C0`
the builder returns the original buffer pointer. The adapter writes neither
the buffer nor a return value.

Returning a null resource is not a supported absence policy at this caller:
the builder unconditionally invokes the checksum reader, and its immediate
queue consumer unconditionally reads the first halfword of the returned
packet. A typed invalid block lets the native failure handling execute while
preserving the missing-data distinction.

## Immediate activation continuation

`03CC0538 -> 03CDB5BC -> 000163C2` passes the builder's returned pointer to
the original command queue. At `000163CC` the queue reads the first halfword;
`000163D8` extracts its high-byte length. It increments the command count at
`0309813C`, adds the halfword count at `0309813D`, and records the pointer
and length in the descriptor selected by the producer index at `030981A0`.
Both literal loads at `000163C4` and `000163C6` resolve to `00016440`,
which contains `0309813C`; the neighboring literal at1643C is not used here.
This stores a pointer, not a copy of the packet payload. The routine returns
at `000163EA` without reading DSP RX, polling a reply or registering a
completion callback.

The immediate caller then changes native activation state and calls
`03CC0F1C` and `03CDB0DC`. Its call at `03CC056E` reaches `000132AE` through
`03CDB59C`. That helper calls `000131BC` with R0=1 and R1=`1E`.
Here `1E` is a template index, not a command opcode: template base `03097732`
plus twice that index selects `0309776E`. The preceding runtime RAM capture
contains halfword `0115` at this location, a one-halfword command. The helper
then calls `03CC199C(6)` through trampoline `0002F808`.

This establishes the direct queue/activation continuation only. It does not
prove that the broader activation sequence needs no later DSP RX, that
`0115` has a particular hardware effect, or that command0B37 can be completed
silently. The command can also be grouped with other activation commands by
the native transport. Acceptance, timing, batching and effects require their
own evidence and tests. This factory adapter adds **no 0B37 mailbox model**.
The subsequent exact native batch and its separate compatibility policy are
documented in [DSP activation](ot715-dsp-activation.md).

## Scope and guards

`DspFactoryBlockGuard` is installed only through the existing exact-image
OT-715 factory fallback. LG W5200 does not use this module, and strict OT
diagnostics install no synthetic factory data. The adapter checks:

- The 64-byte field extent, its exact invalid bytes, the complete synthetic
  tag14 record, and the original producer/helper code and ROM index table.
- Thumb/SVC execution, the native initialized flag and handle, getter output
  pointers, saved helper returns and outer return `00016D13`.
- One matching initial getter followed by the sixteen sequential native
  indexed getters, with the same producer stack.
- The exact checksum base, 63 sequential byte reads, stored-checksum pointer
  and original invalid result before any default word is stored.
- Eight original zero-word stores at the expected positions, all sixteen
  indexed-pointer calculations and the final exact 22-byte packet.

The native length API may report64 after the field, record and code checks;
access to the data requires the guarded producer path. Other callers and
unknown neighboring fields still trap. Accepted construction emits the `hle`
event `invalid_factory_block_default`; snapshots expose getter, checksum,
index, store and completion counts. Hook removal is idempotent.

## Validation and remaining limits

With the external firmware, `tests/test_ot715_dsp_factory_block.py` passes
**18 tests**. It executes the original tag14 initializer, resource ABI,
checksum, failure branch and packet producer. The shared isolated ABI fixture
retains only its documented resource-mutex stand-ins, since it has no running
RTOS; no checksum, sound result, packet producer or DSP result is replaced.

Tests require 17 native getters, 63 checksum-byte reads, one invalid result,
16 indexed pointers, eight default stores and the original packet/header.
They also reject wrong callers, altered data/metadata/code/indices, escaped
checksum pointers, invalid state and unknown field1402, and verify that the
resulting DSP packet is still rejected by the mailbox. The original firmware
image remains unchanged. Combined resource, sound and mailbox validation
passes **229 tests in 73.21 seconds**, with no skips.

The subsequent original-reset run (`ot715-factory-block-probe`) verifies the
same counts with the real RTOS and interrupts: 17 getters, 63 checksum reads,
one invalid checksum, 16 indexed pointers and eight original default stores.
At tick7427 the producer has completed once and returned normally. The next
boundary is activation clock client8 at `03C02482`, before the pending factory
packet reaches the DSP transport. Protected NOR remains unchanged. There are
still no GUI pixel writes or recognizable frame; this is progress through the
factory fallback, not a successful UI boot. Physical factory values, command0B37
effects and later activation/reply requirements remain unresolved.
