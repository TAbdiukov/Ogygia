# Original audio-before-radio DSP startup

The default OT-715 path with no card now executes the original reset, startup
sequence and missing-SIM/SOS screen. The supported image is the external raw
6-MiB image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The firmware and captures remain outside version control.

## Cause and binary evidence

The previously reported packet at original Thumb/SVC header store `00006022`
is nine native halfwords, not an invalid sound request:

```text
013A 0437 0001 1CBA 0000 04F5 1458 0000 00FF
```

A writable fresh reset reproduces it at quantum 1623, board tick 7186. The
original sparse-window transmitter reads `013A` from `03097922`, four words
from `03093FA4`, and four from `030979EE`. Native command count `0307FC35=3`
requires strobe `0103`; the header's halfword count is 9.

With no card, the audio task wakes the DSP before the separate activation
task runs. Copied `CD42 -> 14122` performs the same real hardware wake as the
earlier thirteen-word [activation batch](ot715-dsp-activation.md), but the
native queue combines it with the startup stream. At this first publication,
`03093965`, `03093996`, and `03094F9E` are zero; factory-block completion and
offline sleep omissions are both zero. Native stream state `03098714=01 02`,
action6's three-frame deadline, original stream templates and parameters match
the existing startup request.

Raw `141E8..14200` reserves the wake template in descriptor zero of the
alternate queue `030981A4` when native queue selector `03093E00=0`.
The existing activation capture uses `0309813C` when that selector is1.
Both branches and their original literal pool remain guest instructions.

After sound wakes the DSP, delayed activation produces a second exact batch:

```text
0B37 F008 0000 0000 0000 0000 0000 0000 0000 0000 0000 0115
```

This is the eleven-word original invalid-factory-block/default output at
`03098808` plus the one-word template at `0309776E`. Wake is already complete,
so the original sender omits `013A`. Its twelve-word header is published with
strobe `0102`, for two commands. The existing factory checksum/default
producer and its unused one-use generation must still be observed.

## Clock ownership and compatibility policy

Raw `03CD8D10..18` selects client5 when native format byte `0309872B` is zero, otherwise
client4; `03CD8E72` applies the corresponding release. The original
`03CC199C/03CC193C` routines update the flags and reference count. At the first
no-SIM stream transfer, flags `03094FA4..5=01 00` and reference count
`0307EB6C=1`. After the exact delayed activation is authorized, they are
`01 01` and2. Audio release leaves `00 01` and1.

`dsp_boot_stream.py` binds those expectations to the two recognized startup
transactions and the reserved/completed activation suffix. It does not permit
arbitrary one/two-reference combinations based on a live flag alone.
The previously captured SIM startup retains its thirteen-word activation
followed by the eight-word stream request and its original clock expectations.

## Card presence does not determine native transaction order

The original no-card capture established one ordering, not a requirement that
the card must be absent. A later independent timer-domain investigation also
reached the identical audio-before-radio transaction with a card inserted.
The previous guard rejected this legitimate firmware request because it tested
the host profile/card booleans in addition to the native transaction state.
Those two host-presence predicates are removed. A local card backend remains
required; neither its inserted state nor its profile preference substitutes for
native DSP state.

The raw image supplies a second original producer: `CB14..CB2C` consumes the
queued client into `03093DA6`; `CB2E` loads literal `CDD4=03094F9A` and tests
whether the DSP is already awake. When clear, `CB36..CB3A` extracts the client's
low byte, `CB3C` calls the ARM interworking bridge `2F408`, and original
`03CC862C` classifies that client using DSP mode `03093996`. Result1 reaches
`CB44 → 14122`, with return address `CB49`. The classifier and caller contain
no SIM-presence test. In mode0 clients1/8 skip this wake; in mode2 its separate
client exclusions apply. This is **CONFIRMED original instruction behaviour**,
not a translation of the decompiled constant bodies.

Authorization additionally compares the live queue-consumer, literal, bridge
and classifier bytes against the external image. The native awake flag
`03094F9A=1`, written by `1420A`, is required alongside the existing zero
activation/mode flags for initial audio wake. The delayed factory suffix still
requires the completed one-use audio wake, original mode1, native clock owners,
unused native factory generation and exact sparse-window source words. The
packet, template, action, original-code, playback, acknowledgement, STOP and
RELEASE guards retain their previous meaning. No guest memory, branch,
completion flag, receive packet or DSP timing is changed by this correction.

Focused tests execute the original queue-consumer/classifier into `14122`
with either card state, observe its actual `CB49` return address and queue
consumption, and verify exempt-client/already-awake paths skip the wake.
Separate authorization tests cover both card states, changed producer and
classifier bytes, native flags/clock/source mismatches and one-use reservation.
Full fresh-reset timing and audio validation remain separate from these
isolated native-boundary tests.
With the external supported image, the focused wake selection passes **85
tests** (26.93 seconds, no skips). A separate guard/control/action7 STOP/RELEASE
selection passes **285 tests** (96.89 seconds, no skips). These are targeted
runs rather than an all-green full-suite claim or a physical-clock result.

The packet order, source words, queue behavior and native clock updates are
**CONFIRMED** for this image. Naming the second clock owner as radio is a
**STRONG INFERENCE** from its activation producer. DSP transport completion is
still **PROVISIONAL HLE**: each batch retains the existing two-device-tick
delay and produces no invented receive packet or ready interrupt.

## Factory activation can precede the next audio action

An inserted-card elapsed-mode fresh reset with the independent timer0 domain
reproduced another legitimate ordering. The ignored capture is
`artifacts/devices/alcatel-ot715/started-row-generation-diagnostic-20261005/write/`.
Before any keys, the twelve-word factory suffix reached original header store
`6022` at board tick4440 (2.561538 guest seconds, 5.005 host seconds). The exact
audio wake had completed once and the startup endpoint was started with
request0, but stream CONTROL/data completion counts were still zero. Native
flags were `93996=1`, `94F9A=1`, `94F9E=0`, clock owners `94FA4..5=01 01`
and reference count2. The sole rejected predicate was `03098714=01 02`;
the previous suffix guard required `01 03`.

The binary establishes both states: `03CD8D22..28` writes state2 while
preparing startup, and a later action6 dispatcher invocation executes
`03CD8D60..66`, writing state3 before queuing CONTROL. The radio factory
producer does not require that later audio invocation to have run. The native
action record can already be reused for radio action1, so its current contents
cannot serve as a requirement that audio action6 is still queued.

The suffix guard retains its existing state3 ordering and additionally accepts
state2 only before any CONTROL/data reservation, consumption or completion,
with an empty startup endpoint and the exact original startup parameters and
source templates. It compares the original boot producer/dispatcher bytes and
the later six-byte state3 transition against the external image. Completed
wake history, request identity, native mode/awake flags, clock owners, unused
factory generation, exact sparse-window source words and one-use activation
authorization remain required. It neither schedules action6 nor writes state3,
and does not change mailbox delay, IRQs, STOP/RELEASE, score speed or DSP replies.

Focused tests execute both original state-store intervals and verify that
authorization itself leaves CPU/RAM unchanged, then retain the reserved
transfer while native state progresses. Negative cases cover contradictory
CONTROL/data history, other stream states, parameters, templates and changed
original transition/producer bytes. These are bounded native-boundary tests;
fresh-reset runtime validation is recorded separately.

Only after the exact nine-word transfer completes does the sound endpoint
receive its unchanged eight-word startup suffix. Original `.SEQ` bytes still
arrive through eight native `093C` data frames. Synthesis, playback duration,
`B7` receive dispatch, acknowledgement, STOP, RELEASE and signed cleanup reuse
the existing [sound endpoint](ot715-sound-endpoint.md). No reference WAV,
guest RAM, scheduler result or application state is substituted.

## Runtime validation and limits

Ignored evidence lives under
`artifacts/devices/alcatel-ot715/no-sim-dsp-20261004/`:

- `writable-fresh`: original reset reproduces the reported nine-word blocker.
- `wake-start-supported`: original reset exposes the later twelve-word suffix.
- `radio-suffix-supported`: original reset reaches the missing-SIM screen;
  eight data frames, rendered audio, native `B7` acknowledgement, STOP,
  RELEASE and cleanup each complete once. Protected NOR remains byte-identical.
- `no-sim-key-acceptance`: another fresh original reset plus physical OK and
  C/Back press/release. OK is translated logical18 to UI13 by the original UI
  task. Both generated key tones complete start/control/data/acknowledgement/
  STOP/RELEASE/cleanup; the endpoint returns to idle with two completions.
  PNG, JSON and complete save-state captures are separated per step.

In the last run, terminal startup data arms a5290-board-tick playback
deadline at7834; completion occurs at13124 and native acknowledgement at13129.
The captured host audio is synthesized from the original score. The supplied
recording is not used as an emulator asset. These trace times are evidence of
this run, not a whole-phone speed benchmark.

The original display says the SIM is absent/unreadable and remains on that
screen after OK/Back, as decided by firmware. This proves no-SIM startup and
native key consumption, not unrestricted menus, calls, radio registration or
arbitrary DSP command support. Future unrecognized batches continue to trap.

`test_ot715_dsp_audio_wake.py` tests exact counts/strobes, delayed no-RX
completion, every transmitted source, malformed/stale paths, one-use
authorization, original wake-queue stores and the clock transition. Its
isolated guard fixtures initialize captured state and copy original code
from an external image; they are explicitly separate from the fresh-reset
runtime evidence above.

Early `initial-*`, `persisted-*` and `exception-*` probe captures used
read-only guest NOR. Native flash writes correctly failed and the resulting
filesystem task returned into a firmware sentinel. Those captures do not
describe the writable default no-SIM boot and motivated no CPU/RTOS workaround.
