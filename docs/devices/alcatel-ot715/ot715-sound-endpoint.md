# Evidence for a bounded startup sound endpoint

The default OT-only `SoundEndpoint` consumes and synthesizes one exact
startup `.SEQ` resource. It authorizes one B7 response only after the existing
mailbox accepts all eight original data transfers and the native producer has
reached EOF. The original mailbox, IRQ, receive dispatch, sound state changes
and acknowledgement continue to execute. Since October 4, musical completion
waits for the decoded score duration and the shared mixer receives synthesized
PCM. This is **PROVISIONAL audio HLE**. The
[decoder, tuning and recording comparison](ot715-startup-audio.md) document its
current scope; the original instrument algorithm is not emulated.

## Data provenance and ending

The startup resource begins with `.SEQ` at physical `03AFB880` (raw file offset
`0FB880`). Its section header is at `03AFB898`. The original parser checks the
section type at `03C04114..03C0411C` and subtype at `03C04130..03C04138`, then
computes a length from three little-endian bytes in halfword units. For this
section that value is 54 halfwords. `03C0415C..03C04162` subtracts the eight-byte
section header, giving **100 data bytes**, at `03AFB8A0..03AFB903`.

The captured native staging buffer and circular buffer contain those exact
100 bytes. The staging length and consumed amount are both 100; native total
length `0307EBC8` and current offset `0307EBCC` are also 100. The resource's
last halfword is `01FE`.

Two original ARM behaviors establish more than a coincidental byte match:

* `03C03CB0` scans halfword boundaries. It skips an additional parameter word
  for commands whose low five bits are 2 or 17hex. Executing this scanner on the
  supplied resource finds `01FE` at word 49, the final word; an identical value
  in a skipped parameter word is not treated as a match.
* At end of a copied section, `03C03E40..03C03E56` tests remaining repetitions.
  When playback is to repeat and the format is `.SEQ`, `03C03E58..03C03E62`
  subtracts two bytes from the amount retained in the staging buffer before
  restarting. The final repetition retains those bytes.

Thus treating this resource's final halfword as a termination word is a
**STRONG INFERENCE**. The bounded PlayNote/instrument/volume/wait subset and
microsecond timebase now have independent native-packer and recording evidence.
Other DSP opcodes remain **UNKNOWN**. No general decoder should
complete arbitrary data merely because it contains `01FE`.

## Native packet framing and padding

For the observed stream kind `0309872B=0`, `03CD8F82..03CD8FA2` requires some
data and pads a final short amount to fourteen bytes using the reserved buffer
at `0309871D`. The captured padding buffer is zero. `03CD8B10..03CD8B3A` then
allocates the nine-halfword `093C` packet, consumes fourteen data bytes into
words1..7, and writes `0400` at word8. This framing has no independently
established end flag. The final word is part of the stream data.

Actual native publications now confirm all eight packets: seven consume 98
bytes; the eighth carries `01FE`, six zero halfwords of native padding,
and the usual `0400` word8. Their 112 data bytes exactly match the original 100
bytes plus twelve native padding bytes. Ring emptiness alone remains
insufficient evidence of completed sound.

## Request identity and the original B7 handler

The accepted `04F5` configuration contains the request identity in the high
byte of **word2**: `03CD8B5A..03CD8B64` loads byte `03098733`, shifts it by eight,
and combines it with the scalar's upper part before storing packet+4. The
current `04F5 1458 0000 00FF` therefore carries ID 0. Word3 bits12..13 come from
another field, `03098732`, and are not this ID.

The original receive handler `03CD8C28` requires an active stream state, stream
kind0, and incoming **halfword1 equal to the full request-ID byte**. At
`03CD8C48..03CD8C64` it queries action 6, schedules it if absent, and writes
state 8. A mismatch, inactive stream or different kind leaves those effects
untouched. A received halfword with extra high bits does not match its low byte.

The later original state 8 path sends event 1919 through
`03CDBA4C -> 170D6 -> 2FB88 -> 03C05B7E`, echoing the ID to the sound service.
Its handler compares that byte with `0307EBA7` before native cleanup. Therefore
an eventual endpoint must retain identity from the accepted configuration;
reading a mutable guest global when completing is not transaction identity.

## Implemented HLE scope

The helper requires the supported image and factory compatibility profile.
`start()` retains the ID only from the accepted original `04F5` batch.
`receive()` accumulates only ordered, completed `093C` transfers, with a 112-byte
ceiling and exact comparison against the externally loaded original resource.
At the final transfer it also verifies the producer's total/current offsets,
format and exhausted repetition count, inactive staging fill, both staging
descriptors, all original staged bytes, the active stream identity, and the
native ring's pointers, exhausted amount, 112-byte cursors and zero padding.
No endpoint method writes guest registers or RAM.

Only then does it return `02B7, retained-ID` to the mailbox and submit decoded
original notes to the host output. The mailbox finishes the transport normally,
retains that response until the 3.051888-second score ends, then delivers it
through the same native receive path. Native cleanup can subsequently change
the producer, ring and task state. A separate one-use authorization binds RX
reads and acknowledgement to the accepted terminal transaction without freezing
those mutable globals. Original parser, producer, resource, RX route/table,
ARM/Thumb call trampoline and B7 handler bytes remain validated through ack.
Unknown resources, reordered/extra data, different requests and replay trap.

A retained-guest diagnostic consumed all eight actual transfers, produced one
B7 and received one native acknowledgement. It progressed to tick 7818 and 454
context switches, next stopping at original stream-control packet `0225,0002`.
Protected NOR remained unchanged. Captures are outside Git under
`artifacts/devices/alcatel-ot715/ot715-baud-probe/sound-endpoint-continuation*`. This continuation
reloaded host models at a diagnosed boundary; it is **not fresh-reset proof**
of the complete endpoint or interactive UI.

## Isolated native validation

`tests/test_ot715_sound_completion.py` executes the external original B7 handler,
all fourteen native dispatch-table columns and `.SEQ` scanner. Two explicit
action registry/scheduler stand-ins supply
action 6 presence and record a scheduling request; all B7 loads, comparisons,
branches and the state 8 store are original instructions. These tests do not
claim an actual RTOS action ran, generate any mailbox reply, or change production
behavior themselves. They cover matched IDs, full-halfword mismatch,
inactive/different
stream contexts, existing/missing action 6, the real final word and parameter-word
exclusion.

The original staging routine and relocated ARM copy helper are also executed
with one and two repetitions: they produce 100 and 198 bytes respectively,
retaining the final word only on the last repetition. Those producer tests use
the native memory-source branch and no copy/read stand-in. Including them,
the native test file has 33 passing cases. `tests/test_ot715_sound_endpoint.py`
additionally covers exact accumulation, EOF/state rejection, image/code guards,
unchanged guest memory, retained identity, mutable cleanup and one-use ack.
Mailbox integration tests additionally execute original staging, refill and
packet production for all eight chunks, then verify the delayed response,
interrupt, receive reads, full/partial acknowledgement, replay rejection and
retained authorization through native cleanup. The combined three-file
selection passed **91 tests, no skips** (2026-09-24).
