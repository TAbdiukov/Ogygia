# Recorded VOX playback boundary

**Update, 7 October 2026:** this page preserves the earlier transport investigation.
Subsequent original PC Suite evidence established GSM-HR packing and an independent
decoder. Supported original Games/A3 streams now use guarded native playback;
see [codec proof](ot715-vox-codec.md) and [current playback](ot715-vox-playback.md).
The missing-proof statements below describe the evidence at this earlier boundary.

This bounded follow-up uses the supported KK188451 raw image (SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`).
It establishes additional original transport/control details, without adding a
decoder or changing the production sound policy.

## Original producer and consumer

The twelve catalogue assets contain `.VOX`, followed by aligned eighteen-byte
records: `0990`, fourteen opaque bytes, and `0200`/`4200` flags. The asset
inventory validates the exact boundaries; an incidental marker inside opaque
data is not a frame boundary.

**CONFIRMED from original instructions:**

- Format2 in `03C03F70` branches to `03C04180`. Native file metadata provides
  the remaining extent after the four-byte header. At `03C04194..03C041A2`,
  resource170C supplies one byte; bits4/5 become `0307EBA5`. The missing
  factory byte's electrical or codec meaning is not established.
- Metadata byte `03C465B2` is10. `03C03B74` selects base+1=11 for format1
  SEQ and base+2=12 for format2 VOX. VOX therefore cannot silently inherit the
  current mode11 calibration or its admitted caller/row guards.
- `03C03492` constructs logical request2A09. `03C034C0..03C034D0` puts1 at
  packet+16 only for format2; this establishes a different stream selection.
  The routine copies the retained `0307EBD0` word at packet+20. The VOX header
  parser does not supply a SEQ-like tick scalar, so that shared packet field
  cannot by itself establish a VOX playback rate.
- `03C03EC6 → 03CD8938 → 03CD8EEC` creates the native stream control and
  its504-byte ring. Original refill moves bytes into that ring; neither this
  allocation nor the two1024-byte staging buffers represents decoded PCM.
- In framed mode, `03CD8F32` separates a header's low byte command from its
  high byte halfword count. It recognizes90 and8F and checks availability
  against the encoded count. This is a framed transport parser, not a codec.
- `03CD8AB4..03CD8AEA` consumes a90 record into a native mailbox allocation
  and changes only the command's low byte to3C. It retains the high-byte count,
  opaque payload and trailing flags. This accounts for0990 becoming093C; it
  does not establish the meaning of those fourteen encoded bytes.

No ARM-side speech decoding, samples-per-record conversion or independently
identified PCM clock was found along this bounded producer/consumer route.
The every-twelfth-record4200 flag is a transport cadence, not independently
measured audio duration. Its presence does not justify a240ms timeout or an
eager completion response.

## Codec hypothesis and missing proof

[ETSI GSM06.20](https://www.etsi.org/deliver/etsi_i_ets/300900_300999/300969/02_60/ets_300969e02p.pdf)
specifies a112-bit speech frame representing20ms. The corresponding
[ETSI RTP packing](https://www.etsi.org/deliver/etsi_TS/101300_101399/101318/01.01.01_60/ts_101318v010101p.pdf)
uses fourteen octets and defines the parameter bit order. This makes GSM-HR a
falsifiable candidate. Matching fourteen-byte widths alone does not identify
OT-715's codec, endian/bit arrangement, decoder state, rate or DSP launch point.
The `.VOX` extension likewise does not establish Dialogic ADPCM or any other
unrelated format with the same extension.

The current evidence lacks the original DSP command3C decoder dispatch for
stream1, its parameter interpretation and PCM consumer, or an independent
paired source/VOX conversion that identifies those properties. Native mode12
calibration and the170C two-bit factory policy are additional unsolved hardware
boundaries. Approximate musical instruments do not justify fabricated speech
PCM, mode12 calibration, universal DSP replies or a borrowed SEQ deadline.

The next discriminating evidence is either the original DSP decode/rate path,
an original Alcatel media converter producing VOX from a known input, or a
known-input handset recording with its encoded file and measured playback.
A codec trial should compare decoded content and time with such independent
evidence before promotion; intelligible-looking output from one guessed bit
packing is insufficient. Once established, a VOX endpoint must preserve its
own native buffering, acknowledgements, completion, cancellation and restored
in-flight state. No production decoder was added by this follow-up.
