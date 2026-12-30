# OT-756 Openwave stock heap and upload capacity

The 308,970-byte U4 attachment failed during native multipart staging. The
browser had already loaded the complete file and needed a separate contiguous
309,052-byte heap block to serialize it. The largest free block was 193,260
bytes. Even an otherwise empty stock heap could hold at most **291,792
attachment bytes** with this two-buffer serializer and the same 67-byte
multipart envelope. The largest file that actually works from the U4 slot 3
seed remains unmeasured. [U4 run results](speed-ledger.md#u4-slot-3-native-runs)

## What failed

The native path allocates the file buffer through `0x00015402 → 0x03EEA2B0`.
The multipart builder requests a resize at `0x03F3C4EE` before copying the
file at `0x03F3C54A` and releasing it at `0x03F3C55A`. Both allocations are
live while the copy takes place. [Native form and transport analysis](openwave-file-input.md#transport-headers-and-attachable-set)

The stock capture stopped at `0x03ECBF2C` with a null allocator result, a
309,037-byte request, and return addresses `0x03EEA2CF` and `0x03F3C4F3`.
The resize target's one-byte payload was at `0x03331C70`, in a 16-byte block
starting at `0x03331C64`. The next block began at `0x03331C74` and held the
308,970-byte source at `0x03331C80`. Its bytes matched the supplied JAR.
In the stopped layout the live source prevents extending the target through
its following blocks. The resize code tries in-place growth before falling
back to the allocator at `0x03ECB8D8`. The saved state captures the failure
after that fallback, so it does not establish the earlier free-list order.

The main region reserves `0x7800` bytes for handles. Each region ends with
a four-byte marker. The rest is available for blocks, including headers.
The table counts linked free blocks at the two saved boundaries.

| Region | Block space | Prepared F2 free blocks, total, largest | Failed resize free blocks, total, largest |
| --- | ---: | --- | --- |
| Main | 583,676 B | 103 / 427,788 B / 398,116 B | 6 / 186,780 B / 86,424 B |
| Auxiliary | 262,140 B | 1 / 262,140 B / 262,140 B | 11 / 195,428 B / 193,260 B |

At the stop the summed free space was 382,208 bytes. The allocator needs
one block in one region. Its largest free block was 115,792 bytes short
of the required span. The receiver saw no POST. With the opt-in 1 MiB
virtual region, the successful staged capture holds the exact 309,037-byte
body at `0x0400000C`, immediately after the allocator header. The original
browser then sent it and displayed the receiver reply.
[Loopback delivery evidence](bearer-adapter-results.md#u4-installed-jar-delivery)

## What the sizes establish

For these requests a payload of `n` bytes needs a block of
`B(n) = (n + 15) & ~3`, which adds a 12-byte header and rounds up to four
bytes. The U4 source and the multipart body needed `B(308970) = 308984`
and `B(309037) = 309052`. Neither fits in the auxiliary region. Together
they need 618,036 bytes in the main region, 34,360 bytes beyond its total
block space even before counting other live allocations. A different heap
layout alone cannot make this exact pair fit.

For attachment size `F` near the upper bound, both live blocks are still
too large for the auxiliary region. With the U4 envelope held at 67 bytes,
they must satisfy `B(F) + B(F + 67) <= 583676`. At `F = 291792`, the sum
is exactly 583,676 bytes. At `F = 291793`, it is 583,680 bytes. The bound
assumes an otherwise empty main region and ignores temporary allocations,
including any old block left live by a moving resize. It guarantees no
successful size. A different serializer or multipart envelope has its own
calculation.

The largest block in the stopped layout could hold at most 193,248 bytes of
requested payload after its 12-byte header. That is a snapshot measurement
with the large source already allocated. Changing the file size can change
where the source is placed and what remains free for serialization. The
allocator can also require room for a free-block header when it splits a
block. A largest-block reading alone does not predict a passing attachment
size.

The separate WSP limit was 309,248 bytes. With the observed 95-byte WSP
prefix and 67-byte multipart envelope, it would allow up to 309,086 bytes
on paper. The stock failure came before that transport check. A prior U3
run without the virtual arena delivered a 108,981-byte factory JAR from a
different prepared state. It establishes one stock success, independent of
the U4 slot 3 layout. [Native U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery)

## Evidence and remaining measurement

The offline audit read the saved `memory/03000000.bin` through the archive
manifest, checked its digest, then walked the free list rooted at
`0x03398638`. Each block's alignment, extent and backlinks were checked.
The successful staged capture also supplied `memory/04000000.bin` for the
virtual placement check. The original instructions were checked in the
supported external firmware with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The archive paths below are relative to `out/u4/`.

| Run and archive | SHA-256 |
| --- | --- |
| `20261230-114442-700428/boundaries/prepare/guest.ppst` | `b1b13d37822b712f653deb6de00d62875aede6b73e45f66d2f3b68e752197549` |
| `20261230-114442-700428/full/segments/0001/end.ppst` | `3c67c0f2a6017909576fa3e4ecb4410be6d0cd50dc46f9995db365e8aa9db558` |
| `20261230-175757-397558/full/segments/0001/staged.ppst` | `1bcc4796288ad2486746c62cc8b0811c70d934a64f608ed313917288c4ae531c` |

The stock capacity objective stays open for a controlled size sweep from
matching prepared guest and receiver states. Hold the form, filename,
media type, and WSP peer fixed, and vary the size of valid local test
archives. For each attempt record file-load and resize results, file and
entity block placement, staged and received SHA-256 values, and native
reply paint. Repeat near the observed transition because allocator placement
can change with size. Report the largest confirmed upload and nearby observed
failures for that setup, with separate staging and delivery outcomes.

This review checked the existing archives, original instructions, and bound
arithmetic without advancing the guest. All 49 host campaign checks passed.
