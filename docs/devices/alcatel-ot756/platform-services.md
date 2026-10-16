# Bounded platform initialization and virtual startup sample

This endpoint is specific to the external 16 MiB supported image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Hardware roles, physical reset values and timing remain **UNKNOWN**.
`ot756.platform_services` owns both contracts; neither enables host audio,
SIM, AT or radio features.

## E2 initialization and discarded status

**CONFIRMED — BINARY:** original Thumb `0x03BBA032` performs 18 ordered
halfword zero stores: `0x0600E298`, `0x0600E29C`, then sixteen addresses
`0x0600E258+4*n`, `n in [0,16)`. The last loop address is `0x0600E294`.
It reads halfword `0x0600E210` at `0x03BBA050` and returns. Its native caller
`0x03B376A0` overwrites the returned register before any conditional use.

`E2Initialization` records only those exact native zero stores, beginning with
empty configuration. Policy `ot756-e2-init-only-discard-no-event-v1` supplies
virtual zero only for the final locally discarded read. It does not create
readback for the stored addresses, a ready bit, an interrupt or an acknowledgement.
No physical E210 read-to-clear behavior is established. The later IRQ-handler
read at `0x03B37692` and all other E2 accesses remain strict.

Guards require the hash-checked original image, complete leaf/caller/literal
identity, Thumb SVC, halfword width, native source registers, the exact ordered
write index and a bounded `0x10`-byte frame. Its saved platform return is
`[SP+0x0C]=0x03B48DA5`, and the leaf LR is `0x03B376A9`. The firmware itself
clears its RAM arrays, masks source 11, installs pointer `0x03B3768D` at
`0x0003C334` and unmasks source 11. These software instructions are preserved;
source-11 cause/ACK behavior is unimplemented.

## Command 80 and sample are explicit virtual success choices

**CONFIRMED — BINARY:** original `0x03B46824` writes halfword command `0x80`
to `0x06000800`, then polls halfword `0x06000804` bit zero indefinitely. It has
no local timeout or unavailable/error continuation. Its two free-counter delays
remain native instructions. The preceding delay is a leaf, so command/poll LR
is `0x03B4682D`. This is distinct from the existing cold-shutdown command
`0x10`/busy-bit-one/command-one sequence.

The same caller invokes `0x03B72358` with its own stack output. The sample
routine writes halfword one to `0x06006048`, polls halfword `0x06006028` bit 15,
then writes zero to `0x06006048`. It retains that ready word in r1 and natively
stores output byte zero `(word>>12)&7` and halfword two `word&0xFFF`; byte one
is untouched. Its native gate spans the wait. There is no timeout/error path.
The outer caller repeats for types zero and seven; types one through six allow
it to continue. These are software acceptance predicates, not recovered readings.

`StartupSample`, policy `ot756-initial-command80-delayed-type1-payload0-v1`,
implements the authorized **virtual policy** of two causal completions. Command
80 creates pending work; a later positive board-time advance makes only bit zero
available at its exact status site. A subsequent native sample request starts
separate pending work. After another advance the endpoint latches `0x9000`:
ready bit 15, type one and payload zero. Each event's one-raw-tick delay is
virtual, with no claimed physical frequency. Polling does not advance time.
The sample stays coherent until the original clear command, which requires an
observed ready word and the identical retained native r1. No IRQ is invented.

The default profile field `virtual_startup_sample=true` selects this
investigation policy. Setting it to `false` in the OT-756 profile stops
diagnostically before command-80 progress. Zero/unavailable status would leave
an unbounded native wait; it is not an alternative successful initialization.
The endpoint never writes the firmware output, global flags, return registers,
PC or a readiness mask in RAM. The original firmware decodes the virtual input,
owns its stores and returns normally.

## Scope, ownership and lifecycle

Let S be `0x03B46824`'s SP after its `0x10`-byte PUSH. The complete live command
and platform frame is `[S,S+0x60)`, with `[S+0x0C]=0x03B48DAD`. S must equal
the retired E2 initializer SP; its obsolete contents are not revalidated after
reuse. Native E2 handler installation/unmask and original initialization command
`0x14` must precede admission. A separate active cold-power transaction prevents
admission; command-80 ownership also prevents overlapping power commands.

The nested sample SP is `T=S-0x10`, its output is S, its return is
`[T+0x0C]=0x03B46845`, and its complete frame is `[T,T+0x70)`. Sample MMIO
requires the captured native gate depth, original source registers and complete
routine/literal identity. Other `0x03B72358` callers consume payloads and remain
unsupported, as does the nearby type-only alternative. No general sample or
ADC service is implied by this initial caller.

After native decode, halfword `0x06000814` is read at `0x03B46852` and written
at `0x03B4685E` with bits zero and two cleared. Initial preserved configuration
zero is explicit virtual policy. Readback is only this stored RMW field; it is
not command/status feedback. LR at these sites is `0x03B72387`, left by the
sample's final native gate-release BL. The original store retires ownership.

State identities include each component policy and the profile choice. State
captures exact initialization prefixes, pending kinds/epochs, observed-ready
flags, latched sample, native owner frames, original output bytes, gate depth,
configuration and bounded transition timestamps. Pending or ready sample state
requires its held gate. After clear, restoration permits the short native
byte-store/halfword-store interval and the subsequent gate release. It preserves
byte one and never completes decode in the host. Retired frames may be reused.
Reset reconstructs both components and cancels unfinished events. Foreign or
malformed states are rejected before live adoption.

Both components hash actual raw bytes and pin exact immutable image/backing
references. Their host caches are reconstructed after load. Adjacent addresses,
unknown widths, source instructions, modes, callers and commands remain diagnostic.
No OT-715 constants or reply packets authorize these contracts.

## Validation scope

The first central focused batch ran 624 cases: **623 passed, one failed,
zero skipped, 369.62 s**. All 72 checks in
`tests/test_ot756_platform_services.py` passed, including original E2 and
command/sample instructions, causal waits, native decode/stores/return, lifecycle,
strict profile and malformed-state checks. The sole batch failure was in the
separate EA serial controlled native fixture; it is not a full-pass result.
Source/test fingerprint
`e9cc448443ca7a4d96b8b29e6f65fe07b8a95e37f28f41bd4e1891fcaffdc4d9`
was unchanged before and after the process. The platform source/test hashes
remain frozen while the independent serial repair is validated.

The exact command and environment, all selected modules, file hashes and
XML/log hashes are recorded in
`artifacts/shared/ot756-port/startup-services-v4-focused-001.json`.
The batch selects the five serial modules, this platform module, affected
power/startup/board/signal/machine/state cases and small shared device-selection
checks; it is not a full repository suite. A later original-reset continuation
is separate evidence. No fixture result establishes native task dispatch, Home,
settings persistence or a complete port.

The platform fixture uses `controlled_library`: the host explicitly selects
remapped RAM and installs original scatter-source bytes without executing reset.
It supplies the bounded caller frame, prior initialization-command record and
manual original-function entry. The E2 initializer and command/sample routines
then execute their original instructions. This is synthetic backing/frame setup
for an instruction fixture; it has no reset-to-LCD prefix and is distinct from
the serial fixtures that use such a prefix. Only a separate original-reset run
can establish that the real bootstrap reaches and completes these endpoints.

The serial repair leaves all platform/board/profile/state source and this test
module byte-for-byte unchanged; its final executable/test fingerprint is
`8bf6648b56a0fc82b81869e685fbd65137d25027ca271e46a65f559c6ea4f483`.
Original-reset runs 009/010 stop earlier at a new queued serial query. These
endpoints therefore remain **NOT_RUN** in the natural reset route; their
controlled instruction-fixture passes do not change that result.

## Original-reset continuation014

**CONFIRMED — NATIVE RUN WITH HLE:** the unchanged
`d5537495ec9445aacf0503ca8f1ee93924b0b431f96d5481859d3e0bc688f753`
tree now naturally completes these endpoints. Three separate E2 observations
record entry, discarded-read return and native initializer return. All18 zero
stores execute, the original source11 handler is installed/unmasked, and the
component retires with exactly one discarded read. No IRQ11 cause is supplied.

Eight command/sample observations separately record the original request,
positive-epoch completion, native clear, output stores, returns and final
configuration. The endpoint retires in `done` with one completion and no owner
or pending transaction. The original sample decodes explicit virtual type1 /
payload0 (`0x9000`), retains byte1 and returns at `0x03B48DAC`. This establishes
the natural reset route under the documented virtual input, not a recovered
physical sensor value or an audio/SIM service.

All observer guards pass, with no observer errors. The enclosing platform
routine has not returned: the run stops at later halfword write
`0x06004800=0x11`, `PC=0x03BB9174`, `LR=0x03B4D31D`, `SP=0x29D4`,
`CPSR=0x20000033`. Overall status remains FAIL/exit1. Native tasks, Home and
settings remain unproved. See [the full run context](native-contexts.md#original-reset-observation-014).
