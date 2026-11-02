# Native audio-off control clear

This is a prepared, intrinsically disabled passive guard for the external ALNL1
unlocked image, SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
It supplies no playback status, audio samples, interrupt or engine completion.
At initial preparation on 2026-11-03, the live firmware had not reached this
read: the separate WT stop-service inputs were still disabled and unapproved.
The user subsequently approved that finite policy. Its live native callback
reached the preceding839 output, exposing the fixture error corrected below.
Constructed tests retain that label; the added native-tail test uses the
complete actual839 capture without inventing a DSP result.

## Evidence and uncertainty

**CONFIRMED from the supplied unlocked binary:** callback `080D97F4` clears
the ordinary AM state bit `0010`. Its tail reads one halfword at `5800037E`
at `080D9856`, shifts R1 right two bits then left two bits, and stores the
result to the same halfword at `080D985C`. Only bits 1:0 are established by
this operation; the upper 14 bits are copied without being interpreted.
The original reference C's `sub_D977C`, lines 236155–236177, corroborates
the same masked clear. The C is evidence and is not compiled or executed.

**STRONG INFERENCE from matching family source:** `l1audio_def.h`'s MT6223
macro chain maps `DP_AUDIO_CTRL2` to DPRAM2 word `01BF`, CPU `5800037E`.
Its `DP_AAC_CTRL_ASP=0001` and `DP_PCM_R_DIS=0002` match the two bits that
family `am.c:3019–3040`, `AM_DSP_AudioPlaybackOff`, clears. These names do
not establish reset values, a DSP producer or physical playback state.
The primary SoC reference does not provide this firmware-defined word's data.
Its physical initial value remains **UNKNOWN**.

The callback's immediately preceding `081844F4` helper writes ordinary byte
`45B77=1` and returns. It does not stop or read AFE operation control.
The callback also emits a native VBI `0839` request on its state-zero branch;
this opaque owner does not implement that separate output or its response.

## Corrected countdown hypothesis

**CONFIRMED runtime:** after all seven approved WT inputs, the live callback
stops before native839 at `080D9844`, CPU195359594. The complete capture is
`runs/cold-unlocked-wt-stop-observer-20261103/approved-wt-stop-to-native-vbi839-checkpoint`,
diagnostic SHA-256
`2dc41364816eb66f9422923692fe9980796157da31cc0a8cea38979f36689286`.
Its AM words at `45BAC` are `(0,0,2,2)`: state zero, countdown zero and queue
producer/consumer2/2. The earlier constructed `(0,1,2,2)` fixture was wrong.

**DISPROVED:** `080D9048` sets the AM countdown at `45BB0` to1. Raw literal
`080D9050` is `00045B74`; the helper's byte store at `080D904C` writes
`45B78=1`, outside the AM structure. Original C `sub_D9078`, lines235718–235725,
corroborates `loc_45B78=1`. The callback leaves the actual countdown zero.
The guard now requires exactly that zero and the actual `45B78=1` flag, plus
`45B77=1` after the later helper. It pins the original helper/literal and
rejects the old countdown1 or a missing flag. No flag's physical meaning or
audio engine result is inferred.

## Register and flag disposal

The callback's `080D985E` POP returns through the real AM dispatcher to
`080D977E`, which branches unconditionally to `080D9784`. There:

- `080D9784` replaces R1 with the known ordinary AM-state halfword.
- `080D9786` replaces R0 with known R5 and replaces arithmetic flags.
- `080D9788` compares the ordinary state, replacing all condition flags before
  the first conditional branch at `080D978A`.

An unknown source could affect R1 and the shift instructions' flags before
those clobbers. The guard therefore retains exclusive instruction observation
through `080D978A`; the callback return alone is insufficient proof.
No ordinary memory store, conditional branch, device access or function call
can consume the opaque temporary during this guarded interval.

## Passive contract

`OpaqueDSPAudioOffControl` requires the exact image and live code, copied AM
frame and thunk, native SRAM caller chain, AM state/countdown zero, the first
audio-off queue entry consumed at producer/consumer `2/2`, and both native
flag bytes.
It admits one exact H16 read and one same-word H16 store. Both Board validation
and global guest-write observation must confirm the store before execution
continues. Changed instructions, writes, registers, flags, return frames or
queue state remain diagnostic.

Zero is an opaque representative for this nonessential computation. The
authoritative `KnownMCUSherif.record_audio_ctrl2_clear` records representative
`0000` with known mask `0003` and unknown mask `FFFC`. The word is excluded
from the fully known map and its hash. A later generic read still traps; this
operation never establishes a fully known zero word. Repeated initial clears
and direct generic stores at the same unknown-word RMW site also trap. A
separate actual full MCU overwrite can establish a full word normally.

Pinned raw windows (SHA-256):

| Window | Digest |
| --- | --- |
| `080D97F4+84` | `ad16cb30454cc74edc98f7cb2a4f5363e86d2617c8b8ec9549090edef23305e9` |
| `080D9650+148` | `5fe3efc18986402f886d9d9a009a144580a414402594a1d978d9e915eeac124f` |
| `081844F4+0C` | `06efd82b93ebda7a1e957b262d1750bbafd32ea23d6d420463619ec8d9c2fa84` |
| `080D9048+0C` | `a3abbb777bd0237099ad0481826592354a717bc36a69ed1543f0a927af1f4389` |
| `0827F790+E4` copied to `40003200` | `a9399a766005a31275064fc37bc4e6d825349abf9c993c6ee65d0fa3c399778c` |
| `08280FBC+0C` copied to `40004A2C` | `58b25d0a638cd6ebc4698cc2822e6b7ad61080e55d7d48fdb82680b11580618f` |

## Validation scope

The corrected focused component suite passes 59 cases, with zero skips, using the
external unlocked image. It covers default-off behavior, caller/queue/code
guards, both observer orders, partial-word storage, generic-read rejection and
unexpected writes or register/flag escapes. Native tests execute the unchanged
RMW, POP and actual dispatcher clobbers from explicitly constructed entry
metadata. Exhaustively executing all 65,536 possible source halfwords produces
only the same-word `source & FFFC` store and converges to identical registers
and flags at `080D978A`; ordinary RAM and SRAM remain unchanged.

The added actual-capture native-tail test starts at the pending839 store and
records that exact MCU output without returning a value or interrupt. It
executes the following original flag helper, RMW, POP and caller clobbers on
the captured registers, RAM, SRAM and authoritative SHERIF map/masks. Its sole
ordinary-memory change is the native `45B77=1` byte; the AM countdown stays0.
The fully known SHERIF map remains unchanged and generic37E reads still trap.
This isolated output recorder is explicitly not full timed Machine cleanup.

The corrected component and Board/native lifecycle union passes65 checks
without skips in16.75 seconds, including the actual native tail. The original
pre-correction SHERIF/OR3/OR1/clear union passed252 cases; that result describes
its earlier constructed context and does not validate the disproved countdown.

These checks establish a bounded nonessential echo, not a live WT stop result,
complete audio shutdown, a physical sound implementation or key acceptance.
