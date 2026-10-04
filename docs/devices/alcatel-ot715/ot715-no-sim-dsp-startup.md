# Original no-SIM DSP startup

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

Raw `03CD8D18` selects client5 when native flag `03094FA5` is clear, otherwise
client4; `03CD8E72` applies the corresponding release. The original
`03CC199C/03CC193C` routines update the flags and reference count. At the first
no-SIM stream transfer, flags `03094FA4..5=01 00` and reference count
`0307EB6C=1`. After the exact delayed activation is authorized, they are
`01 01` and2. Audio release leaves `00 01` and1.

`dsp_boot_stream.py` binds those expectations to the two recognized startup
transactions and the reserved/completed activation suffix. It does not permit
arbitrary one/two-reference combinations based on a live flag alone. Existing
SIM startup retains its thirteen-word activation followed by the eight-word
stream request and its original clock expectations.

The packet order, source words, queue behavior and native clock updates are
**CONFIRMED** for this image. Naming the second clock owner as radio is a
**STRONG INFERENCE** from its activation producer. DSP transport completion is
still **PROVISIONAL HLE**: each batch retains the existing two-device-tick
delay and produces no invented receive packet or ready interrupt.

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
