# OT-756 native memory sizes

These sizes are established for the supported external firmware, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
They describe native software allocations. Total physical handset RAM and an
aggregate size for every native heap/pool remain **UNKNOWN**.

KiB means 1,024 bytes. Runtime address intervals below exclude their end.
The native pool contains the launch buffer. Within the initial JVM arena,
the managed heap and upper reservation are disjoint parts whose sizes sum
to the arena size; adding every table row would count memory repeatedly.

## Buffer, pool and heap sizes

| Allocation or region | Exact bytes (hex) | KiB | Runtime interval |
| --- | ---: | ---: | --- |
| Native fixed-class allocator pool, including metadata | 1,231,748 (`0x12CB84`) | ≈1,202.879 | `[0x03002324,0x0312EEA8)` |
| JBlend application launch buffer, allocated from that pool | 524,288 (`0x80000`) | 512 | `[0x030AEEA4,0x0312EEA4)` |
| Initial JVM arena/pool after launch-name alignment | 524,284 (`0x7FFFC`) | ≈511.996 | `[0x030AEEA8,0x0312EEA4)` |
| Managed object heap at Q56026 and Q57549 | 466,940 (`0x71FFC`) | ≈455.996 | `[0x030AEEA8,0x03120EA4)` |
| Upper reservation within the JVM arena at those checkpoints | 57,344 (`0xE000`) | 56 | `[0x03120EA4,0x0312EEA4)` |

The native allocator profile at `0x03B83F1C` defines 28 size classes, using
capacities at `0x03B83E90` and slot counts at `0x03B83F00`. Its pool extent
includes 560 bytes of class descriptors, four-byte slot headers and the final
four-byte sentinel. Its 1,049 slots have an aggregate payload capacity of
1,226,988 bytes; their 4,196 header bytes plus descriptors and sentinel account
for the remaining 4,760 bytes. The 512 KiB Java launch buffer is the single slot in
zero-based class 27: descriptor `0x03002540`, slot header `0x030AEEA0`, payload
`0x030AEEA4`, and sentinel at `0x0312EEA4`. The pool's total extent therefore
does not mean that every byte is available as one allocation. See the
[native allocator geometry and ownership evidence](rom-library.md#native-allocator-ownership-for-table-copy-exceptions).

For the recorded application-launch mode, original `0x03B077E0` passes mode 1
to `0x03B19570`; the original shift at `0x03B19578` selects 524,288 bytes.
The main-class name `b`, terminator and alignment consume four bytes at the
start. The remaining **524,284-byte JVM arena** contains both managed objects
and the descending reservation area. Original `0x02F24AB8` moves the managed
boundary down in 2 KiB steps as that reservation grows; individual allocations
need not be 2 KiB. Thus **466,940 bytes is an observed managed heap extent**.
Available payload further excludes its block headers and live contents.

At Q56026 the descending cursor is `0x031210FC`: 56,744 bytes lie above that
cursor, and 600 bytes remain between it and the managed boundary. Together
they account for the 57,344-byte reservation, including its granularity slack.
The native generic argument seed `0xFE00` (65,024 bytes) is overwritten by the
actual launch-configuration callback; it is not the active Java heap size.

## Free space at the Actraiser failure

At the immediate post-allocation-failure checkpoint **Q57549**, all 1,432
managed blocks walk to the exact heap end and all 25 free blocks match the
acyclic native free chain. Sizes are:

| Measurement | Exact bytes (hex) |
| --- | ---: |
| Managed region, including block headers | 466,940 (`0x71FFC`) |
| Four-byte headers for 1,432 blocks | 5,728 (`0x1660`) |
| Total block payload | 461,212 (`0x7099C`) |
| Free payload across 25 blocks | 5,196 (`0x144C`) |
| Largest free payload block | 1,972 (`0x7B4`) |
| Failed image-allocation request | 32,640 (`0x7F80`) |

These are snapshot values. The capture is the next ordinary boundary after
the native allocator returned zero; intervening cleanup may have freed memory.
The valid 320×48 image requires 30,720 RGB565 bytes plus a 1,920-byte packed
transparency mask. The resulting original `OutOfMemoryError`, source identity,
checkpoint hashes and read-only audits are recorded in the
[native JBlend evidence](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit).

The far-right JBlend **Memory** page reports filesystem usage and file counts.
Its displayed 235 KiB free is storage, distinct from the 5,196 free heap bytes
above. The inspected settings expose no runtime heap-size control; see the
[executed native Memory/About check](jar-transfer-evidence.md#native-far-right-memory-page).
