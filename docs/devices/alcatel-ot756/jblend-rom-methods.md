# OT-756 JBlend ROM method lookup

The archived GSM Alcatel note gives a usable way to locate JBlend methods in
the supported OT-756 image. All five target addresses it lists for
`java.lang.System` match this image. The method records identify both native
Thumb entry points and JBlend bytecode bodies. The requested archive URL
currently resolves to the 9 November 2007 capture. [Archived GSM Alcatel note](https://web.archive.org/web/20071022040821/http://www.gsmalcatel.narod.ru/Java_interpretter.html)

The evidence below is pinned to the external 16 MiB image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
For lower-bank offsets below `0x800000`, add `0x02800000` to get the guest
address. The `System` records and targets shown below are in that bank.
The original `Flash2.bin` dump's full identity and other firmware revisions remain
unverified. [OT-756 memory map](status-history.md#firmware-reset-and-memory)

## Inspect a method by name

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
python scripts/inspect_ot756_jblend.py $env:OT756_FIRMWARE java.lang.String indexOf
python scripts/inspect_ot756_jblend.py $env:OT756_FIRMWARE java/lang/Object '<init>'
```

Use a dot- or slash-separated binary class name and the exact method name.
Each declared overload in the preloaded class gets a row with its JVM
descriptor, guest address and implementation kind. Native Thumb rows show
the aligned entry address and the original tagged pointer. JBlend bytecode
retains its exact guest address, including an odd address for some bodies
copied to RAM. Abstract rows have no implementation address. Use the
declaring class for an inherited method. Classes loaded later from MIDlet
JARs are outside this lookup. Missing matches and unsupported images
produce a diagnostic and exit status 1.

The script reads the firmware directly. The original loader's third copy
descriptor, built at `0x03B12D78`, backs guest RAM
`[0x0329BC18,0x032A2EF4)` with raw `[0xFF0040,0xFF731C)`. Those initial
bytes include the intern and class table pointers at `0x0329C0E4` and
`0x032A27AC`. The script follows those tables to resolve class names and
method keys. It expands compact signatures using the argument count, type
codes, array dimensions and class keys used by the original descriptor
routine at `0x02F24EF8`. [Native copy descriptor evidence](reset-evidence.md#additional-native-low-code-copy-observed-in-later-continuation)

## List bytecode bodies

The [JBlend bytecode inventory](jblend-bytecodes.tsv) is the output of
`--list-bytecodes` from the pinned firmware above. It lists 3,099 preloaded
methods across 372 classes, with a combined reported body length of 134,725
bytes. Each row gives the class, method, JVM descriptor, guest address and
byte length. The 3,096 lower-NOR bodies use the lower-bank address
translation above. The three bodies copied into RAM are listed at their
guest execution addresses.

| Class and method | JVM descriptor | Guest address | Bytes |
| --- | --- | --- | ---: |
| `java/lang/Object.<init>` | `()V` | `0x0329C0E8` | 1 |
| `java/lang/Object.toString` | `()Ljava/lang/String;` | `0x0329C0E9` | 35 |
| `java/lang/String.valueOf` | `(Ljava/lang/Object;)Ljava/lang/String;` | `0x0329C10C` | 12 |

```powershell
python scripts/inspect_ot756_jblend.py $env:OT756_FIRMWARE --list-bytecodes
python scripts/inspect_ot756_jblend.py $env:OT756_FIRMWARE --list-bytecodes java.lang.System
python scripts/inspect_ot756_jblend.py $env:OT756_FIRMWARE --list-bytecodes java.lang.System getProperty --show-bytes
```

Add `--show-bytes` for the original body in hex, including any operands.
The class and method filters accept the same names as a named lookup.
A filter with zero matches exits with status 1.

## Interned names

The firmware stores `java/lang` and `System` in separate interned entries.
Their nodes are at `0x02F4B608` and `0x02F5B95C`, with keys `0x01F3` and
`0x0D99`. Each node starts eight bytes before its string bytes. The key
starts six bytes after the node address. These fields are little-endian.

| Node offset | Field |
| --- | --- |
| `+0x00` | `u32` pointer to the next node in the same bucket, or zero |
| `+0x04` | `u16` byte length |
| `+0x06` | `u16` intern key |
| `+0x08` | String or signature bytes, read using the stored length |

The original interning routine at `0x02F28F5C` starts with zero and folds
each signed byte into the accumulator as `h = 37*h + byte`. Its table has
256 buckets, so for ASCII names the bucket is `h & 0xFF`. The first key in
a bucket is `0x100 + bucket`. On insertion into a nonempty bucket the
routine adds `0x100` to the current head's key and prepends the node. For
example, the ROM node for `currentTimeMillis` has key `0x09E4` and links to
`_setNextLayoutIndex` with key `0x08E4` in the same bucket. The low byte
alone gives a bucket, so use the full stored key when resolving a method.
The original key lookup at `0x02F24F8C` follows the bucket links and compares
the full 16-bit key.

## Class method records

In the captured VM state, `java/lang/System` is the descriptor at
`0x0329CBC4`. Its package and simple-name pointers are at `+0x08` and
`+0x0C`. Its method table pointer at `+0x24` leads to `0x02F94334` (raw
offset `0x794334`). The little-endian count there is 10. The first record
follows the four-byte count, and the records have a `0x20`-byte stride.

| Record offset | Field |
| --- | --- |
| `+0x00` | `u16` name key |
| `+0x02` | `u16` signature key |
| `+0x04` | `u32` implementation pointer |
| `+0x10` | `u16` bytecode length in the bytecode records shown here |
| `+0x14` | Flags, including native bit `0x0100` |
| `+0x18` | `u32` owning class descriptor pointer |

The two bytes between the name key and the pointer identify the signature.
Use the owning class and signature to disambiguate shared names and
overloads. A raw search for the name key can also find the interned name
itself and unrelated byte sequences. Start from the class's counted method
table when its descriptor is available.

| Method | Name key | Signature key | Record file offset | Stored target | Implementation |
| --- | --- | --- | --- | --- | --- | --- |
| `<init>` | `0x013E` | `0x0156` | `0x794338` | `0x02F68F78` | Bytecode |
| `getOutput` | `0x090D` | `0x08A7` | `0x794358` | `0x02F68F7C` | Bytecode |
| `currentTimeMillis` | `0x09E4` | `0x024A` | `0x794378` | `0x02F126C1` | Thumb |
| `arraycopy` | `0x0BE2` | `0x0E32` | `0x794398` | `0x02F1257D` | Thumb |
| `identityHashCode` | `0x0BC1` | `0x05B0` | `0x7943B8` | `0x02F12755` | Thumb |
| `getProperty` | `0x0BC9` | `0x03BD` | `0x7943D8` | `0x02F68F94` | Bytecode |
| `getProperty0` | `0x063D` | `0x03BD` | `0x7943F8` | `0x02F126E1` | Thumb |

The remaining records are `exit`, `gc` and `<clinit>`. The archive's `input`
is `<init>` at key `0x013E`. The literal `input` hashes to bucket `0x1C`.
The ROM spells the other two names `identityHashCode` and `getProperty0`.

The archive's `0x79437C` is the file offset of the `currentTimeMillis`
pointer field. Its `E4 09` name-key bytes are at `0x794378`. For a native
Thumb target, clear bit 0 to get the instruction address. For example,
`0x02F126C1` enters at `0x02F126C0`. The 36-byte `getProperty` body has the
native bit clear. Its instruction at bytecode offset `+0x20` references
constant-pool slot `0x11`, which points to the `getProperty0` method record
at `0x02F943F8`.

## Verification scope

The class descriptor and intern-bucket heads came from the saved native
Gulo's Tale run `native-gulos-initializer-resume-143/progress-0005.ppst`
(SHA-256 `bff6f0684c242905bcc72c861f7af4000debe8dba83c7bf1ee2253fda4709b92`).
The RAM blobs matched their manifest digests. With that RAM loaded in a
controlled headless emulator run, both original lookup routines resolved the
two class-name components and all ten method names to their original nodes.
The method records, targets and bytecode references were inspected in the
original ROM. These checks exercised name lookup. Method execution and
return values are outside their scope.
[Native VM frame evidence](games-evidence.md#native-vm-constructor-and-startapp-observations)

For the firmware-only inspector, a separate controlled headless run called
the original descriptor expander at `0x02F24EF8` with the initial tables from
the firmware. Its output matched the script for all 637 distinct signatures
referenced by the 4,278 preloaded method records.
