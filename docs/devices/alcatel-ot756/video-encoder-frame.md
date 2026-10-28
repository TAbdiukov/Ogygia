# Native Video first encoded frame

The original Video encoder wrapper produces a bounded, structurally complete
H.263 intra picture from the virtual camera's black YUV420 input. Its nominal
DC-only reconstruction is uniform near-black, with Y=1 and Cb=Cr=128. This is
one saved-route native encoder result, not general codec or playback acceptance.
The [Video reference](video-camera.md) separately describes the accepted
positive-duration retained recording and its discard/exit/reopen route;
permanent container-file saving remains outside that scope.

## Native source and completion

The healthy `video-native-011-20261029` continuation enters original `03B320F6`
in task `20FC`, SP `00033EA4`, at Q46378/T578408. Its actual caller return has
R0=1, the same task/SP and PC `03B32948` at Q46782/T580024. The healthy returned
archive SHA-256 is
`955493dae9d97f9962ee7693a212c4d2e7cf669a27c1e20fbe83402039996e03`.

A separate audit reads only that ZIP's RAM blobs and the retained native report.
It creates no emulator or live NOR handle and executes no guest instruction.
The encoder's R2/R3 arguments match the saved input/output globals:

| Evidence | Saved value |
| --- | --- |
| Input, `03160A58` | `03201024`, 18,432 bytes |
| Input planes | 12,288 Y=0 bytes; 3,072 Cb=128; 3,072 Cr=128 |
| Destination, `03160A60` | `0318B028` |
| Length, `03160A70` | 325 bytes |
| Original caller's length cell | `00033EB0` also contains 325 |
| Output SHA-256 | `4aa0cdb246e3ca0e59fcf4606c0ee5f1c9572989a3844e0df7d53e346230da4a` |

The independent ZIP read matches the owner's previously extracted 325 bytes
exactly. Its historical `.m4v` filename is retained as evidence; the filename
does not establish MPEG-4 coding.

## Bounded bitstream proof

The parser accepts only baseline 128×96 uniform DC-only intra pictures. It
rejects other formats/options, nonzero coded AC patterns, nonuniform blocks,
illegal DC codes, truncation and unknown trailing data. Input is bounded to
40,960 bytes; this result uses exactly 325.

Observed header fields are PSC=`0x20` over 22 bits, temporal reference=0,
source format=`001`, intra coding, PQUANT=10 and all optional feature flags=0.
All 48 macroblocks contain MCBPC=`1`, CBPY=`0011` and six DC bytes
`01 01 01 01 FF FF`. Parsing consumes 2,594 bits, followed by six zero padding
bits; there are no AC coefficients or unexplained payload bytes.

These interpretations use the baseline clauses and tables in
[ITU-T H.263 (02/98)](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-H.263-199802-S%21%21PDF-E&lang=e&type=items):
5.1 for the picture header, Table 7 for intra MCBPC, Table 13 for CBPY and
Table 15 for INTRADC. The DC codes reconstruct transform coefficients 8 for
luma and 1024 for chroma. The constant inverse transform therefore gives
nominal Y=1, Cb=Cr=128 throughout. This distinguishes the exact black input
from the native encoder's quantized near-black output.

The bounded parser and analytical reconstruction pass the complete retained
frame. Five negative probes reject changed start-code, MCBPC, CBPY and padding
bits, plus a truncated payload. This checker is not a general H.263 decoder.
The recorded audit did not use ffprobe, ffmpeg or a Python codec package and
claims no playback verification.

## Frame index and native timing

The saved native frame-index table at `03189028` contains one row:
encoded offset0, length325 and timestamp delta0. Engine `03160B78+72`
(`03160BC0`) is the sum of frame timestamp deltas; it is not the encoded byte
length. Its zero value therefore does not contradict the completed 325-byte
frame. Both healthy011 and the healthy013 physical-Stop archive retain that
same row and frame count1.

Original Thumb instructions distinguish these fields. `03B3297E` stores the
encoded length at row+4. `03B32986` subtracts the previous timestamp from the
current timestamp, `03B32988` stores the delta at row+8, and `03B32990` adds it
to engine+72. For the first frame, `03B32914` sets the previous timestamp to
the current timestamp before calling the encoder, so its delta is zero by
construction. The later native increment at `03B329B4` updates frame count.

The timestamp comes from the original native counter: `03B2C188` calls
`03B5E620`, `03B2C192` saves a per-buffer sample, and `03B2CEAC` returns that
sample with the frame buffer. `03B34ABE` adjusts it using the native baseline
at `03160CA0`. This path supplies no evidence that the wire event's extra word
should contain a timestamp. The accepted longer retained recording has
[separate native lifecycle evidence](video-camera-evidence.md#positive-duration-recording-and-retained-review014017); permanent saving remains unverified.

## Retained evidence

These paths identify ignored local evidence under
`artifacts/devices/alcatel-ot756/camera-draft-20261026/`. They are not distributed
repository inputs or prerequisites for ordinary operation.

| Relative path | Content / identity |
| --- | --- |
| `video-native-011-20261029/report.json` | Native entry/return report |
| `video-native-011-20261029/01-original-native-video-encoder-returned.ppst` | Healthy encoder-returned archive; SHA-256 recorded above |
| `video-native-011-20261029/original-first-video-frame-audit.json` | Original extraction audit |
| `video-encoder-frame-audit-038/report.json` | Independent bounded parser; SHA-256 `233986b511a513e411335541b51fdf940cc9d84f790515b35901a345e747f5d0` |
| `audit_video_h263_dc_038.py` | Independent audit script |
| `video-frame-timing-audit-039/report.json` | Original-binary and frame-index audit; SHA-256 `1aee95dc576dc820603bb23cf22886e40a179fc3e9504430830840ec97e41d9f` |

Firmware, archives, encoded bytes and analytical reconstruction remain outside
commits. The source archive was unchanged by the audit.
