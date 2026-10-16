# OT-756 serial transmit-completion evidence

This endpoint concerns the supported external 16 MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
It models a bounded transmit FIFO and discard-only completion tokens. Physical
protocol, attached peer, electrical timing and actual received bytes remain
**UNKNOWN**. The register pattern alone does not establish SPI or a slave reply.
`ot756.serial_fifo.SerialFIFO` owns policy `ot756-tx-only-token-fifo-v1`.

## Virtual revision selection

**CONFIRMED — BINARY:** halfword reads of `0x0600403C` at original
Thumb sites `0x03B4A7B2` and `0x03B46868` compare whole values rather than
independent input bits. The former recognizes `0x1043` or `0x20C3` and selects
native serial packet `DE 15`; other values select `DE 0F`. The latter selects
a separate timing-window path for `0x1043`. A chip/board revision identifier is
**STRONG INFERENCE**; physical register identity and factory value are **UNKNOWN**.

The profile selects `virtual_revision_id=0x20C3` by default as **virtual policy**,
with `0x1043` as another explicit candidate and `null` for a strict stop.
Both recognized candidates and a generic zero were tested in counterfactual
original-reset runs. All reached the same later halfword configuration read
at `0x06000004`, PC `0x03B38C30`, after six completed virtual transmissions.
Only the expected `DE 15`/`DE 0F` packet differed. No second identity consumer
was reached in those probes; they establish neither a factory ID nor a boot pass.
Ignored manifests are under `artifacts/devices/alcatel-ot756/hardware-identity-probes/`.

## Original instructions and ownership

**CONFIRMED — BINARY:** raw `0xFD596C` is copied by native scatterload to
Thumb entry `0x16410`. Its arguments are channel `r0`, byte-buffer `r1` and
byte-count `r2`. It selects descriptor `0x03168314 + 16*(channel-1)` for
channels 1 and 2, manages its original stack transaction and calls the installed
pin-selection callbacks. The observed channel-1 descriptor contains odd callback
pointers `0x03BBA965` and `0x03BBA983`, with control value `1`.
The native routine continues to own admission, queuing, polling and its byte
count/status return; the host does not call a replacement transmit function.

| Register | Confirmed original access | Interpretation and limit |
| --- | --- | --- |
| `0x06009800` | Halfword writes: zero before draining/filling, descriptor control before waiting, `0x0200` at cleanup | Control sequencing is **CONFIRMED — BINARY**. General mode/command meanings remain **UNKNOWN**. |
| `0x06009804` | Halfword reads; low three bits are compared with the number just queued | Receive occupancy is **STRONG INFERENCE — BINARY**. Bit 15 prevents more TX writes; bit 11 breaks the wait. Their full/abort meanings are **TENTATIVE** physical interpretations. |
| `0x06009808` | `STRH` using an immediately preceding buffer `LDRB` | TX data is a byte carried in a halfword transaction, **CONFIRMED — BINARY**. Wider payloads are unproved. |
| `0x06009814` | Byte read at copied PC `0x16486`, followed immediately by a status read overwriting its result | Old receive content is discarded at this exact site, **CONFIRMED — BINARY**; it is not published as a response. |

The initial zero-control loop drains old receive entries until low-three-bit
occupancy is zero. It then fills TX until no bytes remain or status bit 15 is
set, writes the descriptor control and waits for receive occupancy to equal
the queued count. Native timeout and abort handling remain instructions.

The C search anchor `sub_307E74F2` describes a related loop but is not the raw
source or copied execution address above. Its navigation label does not justify
a global address translation. The executable widths and discard operation come
from the supplied binary, including the byte read lost by that C representation.

## Bounded configuration preceding the FIFO

**CONFIRMED — BINARY / NATIVE_RUN UNDER MEMORY HLE:** the preceding platform
path reaches clock-request stores at `0x03BB904A` and `0x03BB9066`, using
halfwords at `0x06000010` and `0x06000014`. Original wrappers set/clear the
same bit in their RAM shadow. The board records requested bits as **virtual
policy**; this establishes neither an oscillator frequency nor completion.

Pin callbacks read halfword `0x06002024`, initialized by original reset to
`0x8A6A`, and select bounded pin-configuration writes from its fields. The
observed low field selects `0x060080AC`, written with `3` and `0x8003` by
the two callbacks. Readback is limited to initialized configuration and original
supported consumer contexts. It supplies stored configuration, not ready bits
or evidence for an unrestricted readable aperture.

## Virtual FIFO policy and unavailable receive service

The modeled capacity of **seven bytes** and delay of **one virtual raw board
tick** are explicit **virtual policy**, not recovered factory capacity or timing.
Positive device-time advancement after CPU return starts a new epoch and
completes a due transfer; status polling does not advance it. Accepted TX bytes
belong to a bounded pending transfer. Completion publishes only a
matching number of discardable receive tokens so the original transmit routine
can observe completion and drain them. No token represents a decoded reply or
an invented peripheral packet.

Only the observed channel-1 descriptor is supported. Access guards require
Thumb SVC, the exact image, requested clock bit 4, original access sites and
the complete copied routine/pool `[0x16410,0x16524)`, backed by raw
`[0xFD596C,0xFD5A80)`. The descriptor's callbacks, control `1`, flags `7`,
active stack/global owner and ordinary-RAM source extents must match. Each TX
write must match the native source byte and advanced source pointer.

Control `0x0200`, accepted only at original initialization/cleanup sites, cancels
pending work and clears TX/RX ownership into initialized idle state. Control
zero at `0x16480` begins queuing while retaining old tokens for native draining;
control one at `0x164B4` starts a nonempty owned transfer without immediate
completion. The modeled status reports RX count and TX-full bit; other bits
are virtual zero. No abort/IRQ cause is invented.

RX reads are admitted only at the original copied discard site. An empty
discard returns a virtual zero; native code immediately overwrites it.
Ordinary receive paths at `0x03B75548` and `0x03B755CC` instead copy received
bytes into RAM. Those payload-producing paths remain unsupported and must stop;
the discard policy cannot authorize them. Unknown widths, controls, contexts
and protocol services remain diagnostic.

Pending TX, remaining ticks, owner, queues, control phase, clocks and bounded
history belong to OT-756 state. Their shape, bounds and ownership relations are
validated before restoration; loading does not complete a pending transfer or
invent a response. Ordinary reset creates fresh FIFO state; the original
`0x0200` command also cancels unfinished transfers. This endpoint establishes
no receive IRQ, audio, modem, SIM, AT or radio service.

The original-reset investigation under the
[memory-import HLE policy](rom-library.md) first stopped at the exact byte drain
`0x16486`, then at cleanup ownership after that drain was modeled. The scratch
`hle-fifo-probe/probe.json` was reused during those experiments and is not an
immutable record of the first stop. The named `hle-fifo-resume/` and
`hle-fifo-cleanup-resume/` run folders retain their individual manifests. Controlled endpoint checks,
later native continuation and their remaining stops are recorded in
[status](status.md); neither a FIFO fixture nor this probe passes Home or
scheduler acceptance.

## Stored clock and PWM configuration

Original Thumb read/modify/write sequences use halfword `0x06000004` at
`0x03B38C30`/`0x03B2BD0E`, with writes at `0x03B38C44`/`0x03B2BD16`.
`0x06000000` is write-only at `0x03B38C4C`/`0x03B38C5C`. These are
**CONFIRMED — BINARY** access forms. Initial preserved clock fields are zero
as **virtual policy**, with bounded storage readback; no oscillator/PLL-ready
state, frequency or physical reset value is inferred.

The four halfwords `0x06008800/04/08/0C` are owned by
`ot756.pwm.PwmConfig`, policy `ot756-stored-pwm-config-virtual-reset-v1`.
Original code updates duty/period fields while retaining other register bits.
Those preserved fields start at virtual zero. Accesses require the supported
image, complete original routine/literal identity, Thumb SVC and requested
clock bit 6. No waveform, visible brightness or physical frequency is modeled.

In the original powered-startup run `hle-pwm-resume/`, native resource values
lead to stored channel-2 duty `0x03FF` and period `0x332B` (11 reads, three
writes). This is **CONFIRMED — NATIVE_RUN under memory HLE and virtual board
policies**. It stops next at unmodeled `0x0600D800`, before LCD output or Home.
Binary/resource details remain in ignored `hle-investigation/pwm-evidence.json`.
