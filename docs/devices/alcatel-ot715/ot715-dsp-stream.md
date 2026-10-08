# OT-715 first stream-control DSP transfer

The exact-image OT-715 startup adapter accepts one observed, original eight-halfword
batch. The initial capture followed activation and paired uninitialized-template
omissions; current native RF calibration has a separately guarded populated
start route in the [virtual RF policy](ot715-virtual-radio-profile.md):

```text
0437 0001 1CBA 0000  04F5 1458 0000 00FF
```

It completes transport after two deterministic device ticks and retains these
words as opaque peripheral state. It generates no receive packet, DSP memory
write, audio samples, radio event, or application result. This is **PROVISIONAL
offline peripheral policy**, not a recovered DSP implementation. The host does
not change guest registers, RAM, queue entries, action timers, or instruction
bytes to complete it. LG W5200 and strict OT-715 remain outside this path.

## Original producer evidence

All instruction and literal claims below were checked against raw image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Physical addresses use raw offset `PC - 0x03A00000`; copied low code uses
`0x00507188 + PC`. The C representation supplies semantic clues only.

**CONFIRMED:** state-one code at `0x03CD8CD8` calls `0x03CDB10C` from
`0x03CD8D0C` with zero. The veneer enters `0x14298`, which stores that halfword
at `0x03093FAA` and calls the original queue appender `0x1421A`. The template
initializer at `0x14706..0x14718` supplies header `0437`, count `1`, and address
`1CBA` using original literals. Its four words reside at `0x03093FA4..0x03093FAA`.
The format resembles the previously observed `0437` memory-write command;
the physical purpose of address `1CBA` is **UNKNOWN**, and it is not exposed as
a general host-side DSP write operation.

**CONFIRMED:** `0x03CD8D36` calls `0x03CD8B3E`. That function marks native work
dirty, requests a four-word template at index `0x15E` through
`0x03CDB0CC -> 0x131BC`, and fills its payload. The template base literal is
`0x03097732`, so the packet occupies `0x030979EE..0x030979F4`.
Initializer `0x146E2 -> 0x142EA` creates the original `04F5` header.
Payload comes from scalar `0x0309872C=0x1458` and bytes
`0x03098730..0x03098733 = FF FF 00 00`. The original shifts, masks, and flag
branches produce `1458 0000 00FF`. These are valid scalar reads; neither packet
depends on the null resource pointers covered by the preceding omission.

The original sender publishes both queue entries as one eight-word transfer.
Its header store is at `0x6022`; the subsequent native strobe is `0x0102`,
reflecting two commands rather than eight halfwords. The sources were captured
from the original sparse-window stores, rather than inferred from adjacent RAM.

## Native continuation and unresolved receive behavior

**CONFIRMED:** after producing the second packet, `0x03CD8D3A` records its flag.
The existing action-six path calls `0x03CD8530`, records action `6` and a
deadline three native frames ahead, and schedules it through the original
`0x03CDB0DC` call. At the observed publication, frame counter `0x03093E50` was
`0x3A7`, action deadline `0x03093DAC` was `0x3AA`, and state `0x03098715` was `2`.
This timer already existed before the host accepted the transfer.

The native receive table has opcode `B5 -> 0x03CD8BA2` and
`B7 -> 0x03CD8C28` in all fourteen state columns. `B7` checks a request byte,
ensures action six, and selects state eight. `B5` changes states three/six and
cancels or schedules actions six/seven based on its second halfword. These
handlers prove asynchronous responses matter later; there is no claim that
the real DSP never replies. No immediate synchronous reply is required to
continue the currently observed state-two action path.

The later completion chain `0x03CDBA4C -> 0x170D6 -> 0x2FB88 -> 0x03C05B7E`
sends event `0x1919` to the sound service, so this adapter is named
`BOOT_STREAM_BATCH`. Full DSP-side semantics and the meaning of its parameters
remain unresolved. No network success or no-service response is invented.

## Upstream sound-stream evidence

**CONFIRMED:** `0x03C041A8` calls header parser `0x03C03F70`, then
`0x03C03EC6`. The parser compares four bytes against the original signature
table at `0x03C4664B`: `.IAL`, `.SEQ`, `.VOX`. The captured format byte
`0x0307EBE1=1` selects `.SEQ`. The parsed scalar at `0x0307EBD0=0x1458`
matches `0x0309872C` and the `04F5` payload; its physical units remain unknown.

For this format, `0x03C03F0A -> 0x03CD8938 -> 0x03CD8EEC` allocates and
clears a sixteen-byte stream control. Its captured address `0x0300A994` is
therefore a persistent control object, not an RTOS message. Its `+0x0C` field
points to a twelve-byte circular-buffer descriptor created by `0x03CD8258`,
with a separately allocated 504-byte data area. The capture has descriptor
`0x0300A9A8`, capacity `0x01F8`, amount zero, and data pointer `0x030134D0`.

The original refill chain `0x03C05B50 -> 0x03C056A0 -> 0x03CD8956` moves
bytes from two 1024-byte sound staging buffers into this same circular buffer.
These upstream producers independently support the sound-stream interpretation;
frame-based scheduling alone does not establish a modem operation. They do not
establish the full DSP protocol or authorize a fabricated playback completion.

## Authorization and validation

The guard requires the exact original producer, template, sender, clock, action
code and literals; exact eight observed sources and values; Thumb/SVC header
publication at `0x6022`; one completed activation; and one completed pair of
offline sleep omissions. It also verifies the cached clock table, client-six
and client-eight holds, shared class-one reference count `2`, original state
and scalar inputs, and scheduled action-six deadline. Only the first matching
post-activation batch is authorized.

Authorization is consumed at staging and retained throughout the device delay.
Native code may then reuse queue/source memory, change states, or release
clock holds. Those mutable fields are not frozen. Original code remains
checked during delayed completion, and restoring old mutable data cannot replay
the consumed authorization. Individual `0437`/`04F5` commands and neighboring
payloads remain unsupported.

External-image tests execute the original template initializer interval and
both original packet producers, checking queue entries and exact bytes. Guard
tests cover unchanged guest state, every observed source, altered code/literals,
native context, missing prerequisites, delayed authorization, and replay
rejection. With the external image supplied, the combined guard selection
passed 192 cases and exposed an uninitialized empty-queue test fixture in the
new native-producer test. That fixture was corrected, and the affected test
then passed: all 193 selected cases are verified across these runs, with no
skips. Pure transport tests are maintained alongside the mailbox model; these
isolated tests are not full boot claims.

The retained-guest diagnostic continuation published this packet at tick `7480`
and completed it at `7482`. Original display work then produced a recognizable
Alcatel phone/startup image with `www.alcatel.com`; execution next stopped at
tick `7512` on original packet `0225 0003`. This run resumed at a diagnosed
boundary after changing host-side HLE state, so it is **diagnostic evidence,
not a fresh-reset proof or a completed interactive boot**. Captures are kept
outside Git under `artifacts/devices/alcatel-ot715/ot715-offline-sleep-probe/`.

## First `0225` stream-control continuation

The next exact packet is `STREAM_CONTROL = (0x0225, 0x0003)`, from original
halfword sources `0x0309797E` and `0x03097980`. Its physical meaning remains
**UNKNOWN**; the adapter gives it a neutral control name. Two-tick silent
transport is **PROVISIONAL**, with no `B5`/`B7` receive packet, playback result,
or guest buffer modification.

**CONFIRMED:** initializer `0x1466A..0x14672` calls `0x142EA` with opcode
`0x25`, length `2`, and template index `0x126`, creating header `0x0225`.
Native state-two action code at `0x03CD8D60` enters state three, sets
`0x03098738=1`, and calls `0x03CD89BC`. This producer marks native work dirty,
queues the two-word template through `0x03CDB0CC -> 0x131BC`, then combines
`0x03098738` with bit one when `0x0309872B != 1`. The observed byte is zero,
so the original `STRH` at `0x03CD89E0` writes `3`.

The same native continuation queries action seven and schedules it through
`0x03CD855C` when absent. Its deadline uses the byte table at `0x03CDD80C`,
indexed by `0x03093E49`, plus the original frame counter with wrap at
`0x297000`. At publication, state was three, action six was inactive, action
seven was pending, index was `3`, frame was `0x3AB`, and deadline was `0x3AF`.
Action seven therefore already existed before transport acceptance. Its
native stream refill and later receive handling continue independently.

Authorization requires the exact original initializer, producer, caller,
sender, action code and literals; Thumb/SVC publication at `0x6022`; both
observed source addresses and values; one completed `BOOT_STREAM_BATCH`;
the original state, clock holds, and table-derived action-seven deadline.
It is consumed once at staging. The reserved transfer survives native changes
to the template, action, or state during its delay, while original code remains
checked. A repeated transfer or neighboring control value remains unsupported.
The native strobe is `0x0101`, reflecting one command containing two halfwords.

The retained-guest diagnostic run published this packet at tick `7512` and
completed it at `7514`. Execution continued to tick `7536`, where it stopped
on a separate byte read of `0x0600A818` at PC `0x7700`. The original LCD had
already rendered the recognizable Alcatel startup image. This continuation
does not establish a fresh-reset boot or interactive menus.

External-image tests execute the original initializer and `0x03CD89BC`
producer, checking the exact packet, dirty flag, native queue descriptor,
command count and word count. Additional tests cover changed sources, code,
state, deadlines, clock holds, prerequisites, retained authorization and replay
rejection. The new control and shared guard selection passed **162 tests with
no skips** before the live continuation.

Afterward, the combined stream, control, activation, mailbox, guard, sleep,
reservation, activation-clock, audio-setup, factory-block and selector selection
passed **436 tests in 177.01 seconds, with no skips**, using the external image.
The run log is retained outside Git at
`artifacts/shared/ot715-dsp-checkpoint-tests.log`.

## Native selector-zero stream data

The next observed boundary was tick `7552`, PC `0x6022`, with nine original
halfwords from `0x03097982..0x03097992`:

```text
093C 003B 1003 9204 7402 05F7 0316 7402 0400
```

**CONFIRMED:** for selector `0x0309872B=0`, `0x03CD89E4 -> 0x03CD8F32`
checks the stream ring before taking `0x03CD8B10`. The original producer asks
`0x131BC` for nine halfwords at template index `0x128`; `0x03CD8B2C` calls
`0x03CD835E` to copy and consume fourteen ring bytes into packet offset two.
It then writes literal header `0x093C` and trailer `0x0400`. An additional
original store of `0x0400` at offset `0x22` lies outside this eighteen-byte
transfer; the emulator does not transmit it. The trailer is not interpreted
as an end-of-stream or success indication.

The observed startup allocation is control object `0x0300A994`, whose `+0x0C`
field points to ring descriptor `0x0300A9A8`. That descriptor contains halfword
capacity, amount, read cursor and write cursor, followed by the data pointer
`0x030134D0`. Capacity is `0x01F8` (504 bytes). After the first packet's native
copy, amount was `0x56`, read cursor `0x0E`, and write cursor `0x64`.
Original `0x03CD82D2` subtracts fourteen from the amount and advances the read
cursor modulo capacity; `0x03CD830A` implements the corresponding bounded
copy, including a split at the buffer end.

For a nonempty tail shorter than fourteen bytes, original `0x03CD8F94` calls
`0x03CD837E` to append bytes from its native padding source. The captured
startup source is zero. This advances the ring's write cursor and amount
before the normal fourteen-byte consumption; no host padding or pointer
updates are needed. The original 100-byte `.SEQ` resource therefore produces
eight packets, with twelve native padding bytes in the last one. Its in-band
bytes remain opaque to the transport model.

The adapter accepts the proven current format rather than a list of literal
payloads: nine words, header `0x093C`, trailer `0x0400`, exact original source
addresses, selector zero and the original state-three/action-seven context.
The first read cursor is tied to this one startup stream's initial zero cursor.
Each new publication must advance it by exactly fourteen bytes; payload must
match those consumed ring bytes, including wrap. The original allocation,
capacity, pointer bounds, amount and read/write relationship are checked,
alongside the completed stream-control prerequisite, clock holds, code and
table-derived action deadline. Completed transport counts bind successive
authorizations so skipped or replayed consumption is rejected. A different
stream allocation or playback restart remains unsupported.

**STRONG INFERENCE:** the same unchanged selector-zero producer supports payloads
satisfying this contract; acceptance does not establish their DSP semantics.
The eight packets of the current startup stream have since been observed in
the diagnostic continuation described below. **PROVISIONAL:** transport alone
completes after two deterministic device ticks. It preserves the opaque packet
without parsing stream data, producing audio, changing guest RAM or cursors,
or inventing `B5`/`B7` responses. Mutable refill and action state may advance
after staging; the reserved packet and original code remain checked throughout
the delay.

Native-producer tests execute the complete original `0x03CD89E4` path on both
CPU-hook backends, using the external image's 100-byte resource, and verify all
eight packets, queue descriptors, counts, cursor advancement, the extra store
and short-tail padding. Independent unchanged-native helper tests cover a
linear copy, exact-end wrap, split wrap and insufficient amount. Guard tests
cover different consecutive payloads, allocation and ring corruption, skipped
or replayed consumption, altered sources/code/state, and authorization across
refill and delayed completion. Transport tests retain absent RX and verify
timing, prerequisites and rejected packet shapes.

The retained-guest live continuation observed **eight ordered data packets**
published between ticks `7552` and `7802`, each completed two ticks later.
Their 112 payload bytes exactly match the original 100-byte resource followed
by twelve native zero-padding bytes. At tick `8352` there had been no further
data publication: capacity remained 504, amount was zero, and both cursors were
112. The original state-three/action-seven loop continued waiting. This proves
native data production and transport across the complete captured stream; it
does not prove playback completion or authorize a fabricated receive response.
The diagnostic evidence is retained outside Git in
`artifacts/devices/alcatel-ot715/ot715-offline-sleep-probe/stream-eof-transactions.json`,
`stream-eof-context.json`, and the stream-data continuation snapshots. It is
not a fresh-reset validation.

The combined DSP stream/data/control, native-ring, activation, mailbox, guard,
sleep, reservation, activation-clock, audio-setup, factory-block and selector
selection passed **493 tests in 259.71 seconds, with no skips**, using the
external image. Log: `artifacts/devices/alcatel-ot715/ot715-stream-data-tests.log` (outside Git).

## Fresh-reset validation

A subsequent reset with both stream adapters (`ot715-stream-probe`) reaches
tick7536 and431 context switches, completes16 DSP transfers, and renders the
same recognizable Alcatel startup screen. Original graphics execute5700 GUI
stores and1900 LCD word writes covering all15,000 pixels. Packed LCD SHA256:
`d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558`.
Protected NOR is unchanged. This establishes the startup image from reset,
superseding the diagnostic-only limitation above; it does not establish an
interactive menu or audio playback. The process predates the A800 model and
stops at its first busy poll. Captures remain outside Git under
`artifacts/devices/alcatel-ot715/ot715-stream-probe/`.
