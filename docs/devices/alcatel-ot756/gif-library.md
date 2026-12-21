# GIF import service

The virtual GIF service replaces missing internal-ROM library operations.
Native file reads, heap allocation/free, image consumers, row conversion and
drawing continue as instructions. No firmware patch, ROM alias, resource dump
or replacement screen is installed. `rom_library_hle` controls this service
alongside the existing memory imports. Ordinary callers and opaque UserData
cookies are accepted; they do not need a task/caller catalog.

## Evidence and ABI

**CONFIRMED — binary and passive native capture089:** copied wrapper16714
calls11F50, then original bridge03C01664. Its ARM BX at03C01670 targets
unbacked0400193C. Arguments are UserData, original InputFunc03B756D9 and a
writable error word. The native callback consumes GifFileType+34. The caller
stores the returned pointer and reads its screen dimensions. The frame already
contains a valid GIF89a128×160 header; an empty callback buffer was not a
missing-image or invalid-input witness.

**STRONG INFERENCE — binary and library ABI comparison:** ten imports implement
GIF open/close, record type, image descriptor, extension/next, compressed
code/next, line decoding and map release. The other ten import meanings remain
UNKNOWN. The32-bit public descriptor matches the older giflib layout:
size3C, global map+10, image descriptor+18, local map+2C, UserData+34. A color
map has12 bytes of metadata followed by RGB triples. The explicit open error
pointer is a vendor ABI observation; stock4.1 and modern5 headers must not be
substituted wholesale. See the [GIF API](https://giflib.sourceforge.net/gif_lib.html)
and [historical header](https://sources.debian.org/src/giflib/4.1.6-11%2Bdeb8u1/lib/gif_lib.h/).

Address intervals are half-open; there is no container offset:

| Raw interval | Runtime interval/state | Backing, permission, lifetime |
| --- | --- | --- |
| `[C01584,C01714)` | `[03C01584,03C01714)`, Thumb/ARM veneers and literals | Original image RX, supported-image lifetime |
| `[FD14AC,FD14BC)` | `[11F50,11F60)`, Thumb/ARM copied open entry | Native copied RAM, verified bytes and remapped lifetime |
| `[FD5C70,FD5DB4)` | `[16714,16858)`, Thumb open wrapper | Native copied RAM, same original-reset lineage |
| `[B756D8,B75794)` | `[03B756D8,03B75794)`, Thumb InputFunc | Original image RX; callback-owned native stream |
| `[B7BA20,B7BA34)` | `[03B7BA20,03B7BA34)`, Thumb allocator wrapper | Original image RX; delegates native heap bookkeeping |
| `[B7B804,B7B8C6)` | `[03B7B804,03B7B8C6)`, Thumb free route | Original image RX; delegates native heap bookkeeping |
| None supplied | `0400193C` and related internal-ROM targets | UNKNOWN physical backing; no mapping installed |

## Virtual library policy

Policy `ot756-gif-native-stream-library-v1` intercepts the original ARM import
branch after its native literal load. Image identity, complete veneer/literal
bytes, execution state, target and mapped return are checked. Unknown operations
stop diagnostically. Calls with unsafe output extents/overlap, closed handles,
freed palettes, or concurrent native continuations reject.

Open calls native03B7BA21 with the actual pool handle and a stack output word.
Its returned A00-byte arena owns the public descriptor, bounded palette
suballocations, a subblock buffer and a256-byte read buffer. The native live
allocation tag3CBC, size, page/class, used-list backlinks and applicable trailer
are verified. Native InputFunc runs for each required byte prefix; the host
does not read a resource by ID or move a native file cursor. Native03B7B8B5
releases the arena at Close. Releasing a palette retires its bounded sublease;
the native wrapper clears its local-map pointer. UserData, native file handles,
outer image contexts, native row buffers and semaphores remain their native
owners' responsibility.

Callbacks return through the original Thumb veneer, with a typed active
continuation and matching stack/mode/callee-saved registers. They run through
the ordinary CPU loop with native IRQs and normal device epochs. There is no
recursive CPU run or restoration of a pre-callback whole CPU/time snapshot.
The library supplies its result and documented virtual preserved registers at
the final return. This is an HLE ABI policy, not recovered internal-ROM code.

**Confirmed in LOCAL_6.** After opening the ROM-control page's directory
image, the original open wrapper reached `0x03C01670` with Thumb return
`0x00016785` and SP `0x0315AC74`. The stock stack was word-aligned.
The former eight-byte check on incoming SP stopped the emulator. The
service now accepts word-aligned SP and rounds its own 16-byte continuation
frame down to an eight-byte boundary before calling the native allocator,
reader or free routine. It guards the borrowed stack range, preserves
its contents and restores the original SP. The host regression checks
both alignments and simulates allocator and reader returns without guest
execution. The subsequent ROM-control run opened the same directory GIF
and painted the Tips page without a GIF guard diagnostic.
[LOCAL_7 receipt and LCD results](openwave-file-access.md#foreground-local-link-results).

The format service supports global/local palettes, extension subblocks,
GIF LZW, dictionary growth/reset, interlaced row order and multiple image
records. It returns encoded-order palette indices; native instructions perform
RGB conversion, cropping, scaling and drawing. Input is bounded to1MiB and an
image to4M pixels. Invalid format, truncated input, invalid LZW and allocation
failure have explicit error paths; none becomes successful image output.

## Saved state and validation

The independent GIF policy participates in state compatibility. Current states
require the six-field component and its dedicated primitive data graph. Exact
older configurations retain their original identities, with the preceding
complete core appended (15 unavailable/4 available historical variants).
Older states must omit the component entirely and use its pristine constructor
default. Completed sessions validate native heap, descriptor, palette, stream
and decoded-index backing. Saving during an active native GIF continuation
currently rejects; progress capture skips that unsafe boundary. Active-call
save/load is not claimed as completed M8 support.

Pure format checks pass39 cases, including malformed/truncated data, dictionary
boundaries, interlace, palettes and multiple records. A separate host-only
review decodes the image's8083-byte GIF candidate identically to Pillow; that
comparison supplies no guest pixels. State041 passes24 checks, with original
changed-tree flags retained while the adapter and selected fixtures stay fixed.
State042 passes86 selected older compatibility checks with an unchanged tree;
the two state batches are110 distinct checks, not one110-case run. Bridge043
passes19 cases with no failures/errors/skips on unchanged executable/test
fingerprint `8fb6173386868518c620c690055f3a78f7cce9b12fd7afd57b65292898ee3512`.
It executes original InputFunc/import/copy, three returned-replacement archives,
row and metadata routes, malformed input cleanup, NULL/local-map release and
atomic guards. Its allocator/free guest stubs and lease metadata are explicitly
controlled fixtures; native090/091 separately exercise the real heap path.
These selections total168 distinct checks across separate39/24/86/19 runs.
Exact commands and reports remain under ignored `artifacts/shared/ot756-port/`
and `hle-investigation/gif-library-2026-10-21/`.043 report SHA-256 is
`1f9badf0ac5d90020fe54090f40d22173e747fded6437981ef6340adf17cf093`;
the state audit is `854ae339b6de58207a9124c10da46368d8784c2987a18ab8b351597991c97a24`.

**CONFIRMED — native saved continuation under virtual GIF policy:**090 normally
loads089p3 and executes53 library operations/11187 native callback bytes, ending
at62792Q/15987496 instruction entries/1369 IRQs. Its result is
BUDGET_EXHAUSTED2.091 normally loads090p5 and reaches243 cumulative operations/
24248 bytes, including160 GetLine calls and Close, with no remaining GIF
session at64792Q/17371111 entries/1431 IRQs. It also exhausts its budget2.
This proves the original consumers and callback/heap path progress under HLE,
not execution of absent ROM instructions or a completed boot.

The ordinary091p8 checkpoint has SHA-256
`7eaa1ac511e2e8e870c2d73aba7b282c64b48d2da79e639a465dad5aae7cf6b2`;
sidecar `82e2d7139c1d60b64830a66a84d9d35b31a4a85e754409ce07ad30202e5f8ba1`.
Native092 loads it, then stops at65216Q/17536016 entries/1444 IRQs when queued
generation39 and deadline396 become due together on frame1428/ticks2086912.
The current Source0 single-event admission rejects that collision before
selection (PC E2BE/LR1874D/SP36B20, Thumb SVC). It is a separate arbitration
boundary. The hardware LCD still contains only the original startup logo;
No-SIM/Home and SIM insertion remain unobserved.

To repeat this saved continuation, configure `OT756_FIRMWARE` and use the
reviewed ignored `run_external_link_notice_all.py` runner in the model's
`hle-investigation/external-port-available-2026-10-21` directory, with `resume`,
the091p8 archive/sidecar, a new model-owned output directory, `--max-quanta 5000
--progress-every 500 --lcd-capture`. Each run manifest retains the exact
arguments, profile, storage lineage, image and tree identities. The public
[startup command](README.md#run-and-configuration) remains a separate original
reset route; a resumed decoder run does not validate durable settings.
