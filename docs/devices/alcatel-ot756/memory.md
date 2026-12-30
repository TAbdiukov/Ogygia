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

The main-class name `b`, terminator and alignment consume four bytes at the
start of the 512 KiB launch buffer. The remaining **524,284-byte JVM arena**
contains both managed objects and the descending reservation area. Original
`0x02F24AB8` moves the managed boundary down in 2 KiB steps as that reservation
grows. Individual allocations can be smaller than 2 KiB. Thus **466,940 bytes
is an observed managed heap extent**. Available payload further excludes its
block headers and live contents.

At Q56026 the descending cursor is `0x031210FC`: 56,744 bytes lie above that
cursor, and 600 bytes remain between it and the managed boundary. Together
they account for the 57,344-byte reservation, including its granularity slack.
The native generic argument seed `0xFE00` (65,024 bytes) is overwritten by the
actual launch-configuration callback; it is not the active Java heap size.

## JBlend launch size and allocator limits

The **512 KiB JBlend application launch size** comes from the Thumb
instruction at guest address **`0x03B19578`**, raw firmware offset
**`0x00B19578`**. The application caller at `0x03B077E0` sets `r1 = 1`
and calls `0x03B19570`. Inside the mode-1 branch,
`lsls r4, r1, #19` computes `1 << 19 = 0x80000` bytes. Changing the shift
alone still yields a power of two. The other branch loads 50,000 bytes from a
separate literal.

All raw offsets are zero-based in the hash-identified 16 MiB image above.
These sites are in the upper ROM mapping, where guest address equals raw
offset plus `0x03000000`. The bytes are listed in file order.

| Role | Guest address | Raw offset | Original bytes | Meaning |
| --- | --- | --- | --- | --- |
| Mode-1 launch size | `0x03B19578` | `0x00B19578` | `CC 04` | Thumb halfword `0x04CC`, shift by 19 |
| Other-mode size literal | `0x03B19670` | `0x00B19670` | `50 C3 00 00` | `0xC350` bytes |
| Class 27 slot capacity | `0x03B83EFC` | `0x00B83EFC` | `00 00 08 00` | `0x80000` bytes, capacity table entry 27 |
| Class 27 slot count | `0x03B83F1B` | `0x00B83F1B` | `01` | One slot |
| Allocator maximum request | `0x03B83F20` | `0x00B83F20` | `00 00 08 00` | `0x80000` bytes, profile `+0x04` |
| Allocator pool extent | `0x03B83F34` | `0x00B83F34` | `84 CB 12 00` | `0x12CB84` bytes, profile `+0x18` |

In the application launch routine, an optional descriptor check requests the
50,000-byte mode-0 buffer at `0x03B0775A`. The call at `0x03B0777A` passes
it to parser `0x03B0102A`, and the call at `0x03B07780` releases it through
`0x03B19554`. The path to VM launch then requests the mode-1 buffer at
`0x03B077E4`.

`0x03B19570` allocates through `0x03B17672` or reuses the buffer cached
at `0x033C0F78` (base) and `0x033C0F7C` (size). The original launch job
carries both fields to `0x02F2F514`. The configuration callback at
`0x02F2F0B4` supplies the aligned size and base from offsets `+0x14` and
`+0x18`. The launch request, allocator maximum and class 27 capacity all
agree at `0x80000`. Both Actraiser checkpoints, Q56026 and Q57549, show that
full launch buffer at `0x030AEEA4` and the aligned `0x7FFFC`-byte JVM arena
at `0x030AEEA8`. At both checkpoints the VM's upper reservation accounts for
the 56 KiB difference between the aligned arena and the managed heap.
See the [native launch and out-of-memory trace](jar-transfer-evidence.md#native-title-and-level-loading-limit).

### What a larger arena requires

Isolated TI925T executions on 2026-11-20 used the external firmware bytes,
the original upper-ROM and scatter-copy layout, and controlled arguments and
stack. The selector ran to its allocation call at `0x03B1959C`. The original
pool initializer ran at `0x03B7CFE8`. Class-selection probes entered the copied
allocator at `0x1B4E8` and stopped before it took the lock at `0x1B504`.
Candidate bytes were applied only to the fixture's ROM mapping.

| Fixture | Native result |
| --- | --- |
| Original bytes | Mode 1 requests `0x80000` and selects class 27. A direct request for `0x80001` returns `0x10001061` before class lookup. Mode 0 requests `0xC350`. |
| Shift only, from 19 to 20 (`0C 05`) | The selector requests `0x100000`. The allocator's check at `0x1B4EC–0x1B4F4` returns `0x10001061` and leaves the output pointer zero. |
| Shift and maximum request raised | The class lookup still selects the original `0x80000`-byte slot. The requested size exceeds the slot's payload. |
| Shift and slot capacity raised | Pool initialization returns `0x10003C00` because the larger slot exceeds the original extent. |
| Shift, maximum request, capacity and extent raised | The isolated initializer accepts extent `0x1ACB84` and places the new sentinel at `0x031AEEA4`. The lookup selects the 1 MiB slot. |

The current pool ends at `0x0312EEA8`, where a separate allocator places its
first header. In an isolated TI925T run of the unmodified firmware routine
`0x03B5E828`, the code published that address at `0x03169E64` and initialized
the header with three words, `0`, `0x19000`, and `0`. The middle word comes
from `0x03B83F38`. In a second fixture, increasing the class 27 capacity and
pool extent by four bytes moved the sentinel from `0x0312EEA4` to `0x0312EEA8`.
The adjacent allocator's initializer then overwrote the sentinel. The 1 MiB
fixture's proposed payload `[0x030AEEA4,0x031AEEA4)` also covers the native task
`0x1007` stack `[0x0314BC28,0x0314C268)`.
[Native task stack evidence](aux-serial-config.md)

### Optional larger Java heap

**Emulation → Hacks → Larger Java heap** gives JBlend a **4 MiB launch
buffer** (`0x400000` bytes), up from the stock 512 KiB. It starts unchecked.
The phone window applies changes live until the first JBlend launch in that
boot. Later changes reboot the phone. You can also set it in the Dashboard
launch settings. The command-line flags are `--large-java-heap` and
`--no-large-java-heap`. The profile field is `large_java_heap`.

| Boundary | Address |
| --- | --- |
| Native transformed-code RAM page mapping ends | `0x03400000` |
| Virtual JBlend launch buffer | `[0x03400000,0x03800000)` |
| Original upper NOR mapping starts | `0x03800000` |

The read/write arena fills the entire page-aligned gap between those mappings.
This is additional virtual RAM in the emulator. The stock pool and its adjacent
allocator keep their original addresses and capacities.

The emulator supplies the base and capacity at the original mode-1 allocation
call at `0x03B1959C` from the application-launch caller `0x03B077E4`. The firmware
returns the cached pair and passes it to JBlend through the original launch job
and configuration callback. The release boundary at `0x03B1955E` lets the
original wrapper clear the cached pair. The 50,000-byte descriptor allocation
still follows the native path. Memory imports can copy data within the
active arena after checking the full extent. JBlend continues to manage object
allocation, garbage collection and upper reservations.

The emulator records first use when execution enters the original launch
call at `0x03B077E4`. Closing the application releases the native buffer.
The first-use record stays set until reboot. Save states record heap use and
the setting, and include the arena bytes when enabled. Load with the matching
setting. Older saves without first-use records require a reboot for changes.

With the original Actraiser catalogue selection, a Select contact at Q38573
led to the virtual allocation at Q38614. The original configuration callback
ran at Q38660. At Q39025 the native cache held `0x03400000` and `0x400000`,
and the VM arena's upper bound was `0x03800000`. A matching save state restored
those values. At Q39526 the published Java frames included Actraiser's
`b.startApp` and `c` reading resources through `DataInputStream`.

Two independent controlled calls from the live Q40026 checkpoint entered the
original VM allocation bridge at `0x03B190B6`. Both the 32,640-byte request from
the stock failure and a 1 MiB request returned `0x03401EE0` at `0x03B190BE`.
Both extents fit in the enlarged arena. Controlled runs of the launch and free
wrappers also verified the stock size, descriptor path, release and the
boundary against upper NOR. The VM still determines usable bytes from its
alignment and reservations. Full level loading with the option enabled
remains unverified.

## Free space at the Actraiser failure

The 466,940-byte managed heap describes the entire region. On the title screen
before **New Game** (Q53348), it already held **313,736 bytes of allocated
payload**. The same span also held 5,272 bytes of block headers and 147,932
bytes of free payload. By Q57549, allocated payload had grown by **142,280
bytes**. The level-loading trace captures native image-loader calls for tiles
and sprites during this interval. The heap walk measures allocation status and
size. Individual object ownership and reachability remain unverified.
[Native level-loading trace](jar-transfer-evidence.md#native-title-and-level-loading-limit)

At the immediate post-allocation-failure checkpoint **Q57549**, all 1,432
managed blocks walk to the exact heap end and all 25 free blocks match the
acyclic native free chain.

| Measurement | Exact bytes (hex) |
| --- | ---: |
| Managed region, including block headers | 466,940 (`0x71FFC`) |
| Four-byte headers for 1,432 blocks | 5,728 (`0x1660`) |
| Total block payload | 461,212 (`0x7099C`) |
| Payload in 1,407 allocated blocks | 456,016 (`0x6F550`) |
| Free payload across 25 blocks | 5,196 (`0x144C`) |
| Largest free payload block | 1,972 (`0x7B4`) |
| Failed image-allocation request | 32,640 (`0x7F80`) |

These are snapshot values. The capture is the next ordinary boundary after
the native allocator returned zero, and intervening cleanup may have freed
memory. The JAR's 2,819-byte PNG decodes to a 320×48 image that needs 30,720
RGB565 bytes plus a 1,920-byte packed transparency mask in one contiguous
allocation. Earlier allocations already occupied about 445.33 KiB of payload.
Even a single block containing all 5,196 free payload bytes at that checkpoint
would have been too small for the 32,640-byte request. This establishes managed
heap exhaustion in the recorded run. The cause of failures in other titles
remains unverified.
The original `OutOfMemoryError`, source identity, checkpoint hashes and
read-only audits are recorded in the
[native JBlend evidence](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit).

The read-only occupancy check walked the RAM in both archives, verified their
memory blob hashes and matched every free block to the native free chain.
The Q53348 archive in the ignored evidence is
`cold-native-new-game-002/00-source-native-lcd.ppst`, SHA-256
`c8317f1831df5e60543194df06136e62353d5e42ad06ac0456db3391c2242a21`.

The far-right JBlend **Memory** page reports filesystem usage and file counts.
Its displayed 235 KiB free is storage, distinct from the 5,196 free heap bytes
above. The inspected settings expose no runtime heap-size control; see the
[executed native Memory/About check](jar-transfer-evidence.md#native-far-right-memory-page).
