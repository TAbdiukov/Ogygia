# First Wood request structure padding

On2026-11-04 the virtual-SIM continuation reached the first Wood request with
the earlier Star still pending. Its genuine pre-FIR archive is
`native-sim-first-wood-pre-fir-20261104-151500/pre-fir.ppst`, SHA256
`0eb4d946d3986d12206a12a2ba14003251f44f8ab1acb646e5e9e8be59adcb69`.
At080D97C4, CPU206898120/device335160052, the captured player is127D8,
the MED request is12820 and the ILM is28078. The first-stop history is intact.
There are139 card transactions, no native key callbacks and no new contact in
this continuation. This is not physical-key acceptance.

The packet retains these nine actual words:

```text
00240001 0000BD00 082929AC 00000084 00000011
00000000 00000000 0002FF02 FF2C0401
```

Relative to the earlier zero-padded cold request, bytes05/1D/23 contain
BD/FF/FF. These are alignment padding, not source, playback or length fields.
The old whole-word comparison incorrectly assigned zero meaning to them.

## Binary and supplied C

The exact unlocked image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Raw producer0810B7E0 allocates24h bytes atB7EE withR1=0. Its stores are:

| Field | Offset | Native store |
| --- | --- | --- |
| source | 04 | B7F4 STRB |
| melody | 08 | B7FA STR |
| format | 10 | B7FE STRB |
| length | 0C | B802 STR |
| playback style | 1C | B806 STRB |
| volume/output/blocking | 20/21/22 | B80E/B812/B81A STRB |
| identifier | 1E | B816 STRH |
| start/end offsets | 14/18 | B820/B824 STR |

Allocator veneer080015D8 targets copied4000106C, sourced at0827D5FC.
It zeroes the payload only when the savedR1 equals1. The actual producer's
R1=0 takes10A6's branch to10D2, which stores the length at+2 and refcount at+0.
It leaves padding untouched. Raw consumer081B671C loads the corresponding
declared fields with byte, halfword and word widths at6768–67B4, then reads
blocking+22 and source+4. It does not read padding as a parameter.

The supplied family `interface/media/med_struct.h`, lines987–1004, declares
`l4aud_audio_play_by_string_req_struct`; `adaptation/include/app_ltlcom.h`,
lines126–128, declares its U8 refcount/U16 message-length header.
`media/audio/src/aud_ilm.c`, `aud_send_play_string_req`, assigns the members
individually, and `media/audio/src/aud_audio.c` consumes those same members.
The supplied original C's `sub_10AE64` producer and `sub_1B725C` consumer
corroborate that flow; their addresses differ from the unlocked image.
Neither reference C nor firmware is embedded or compiled into the emulator.

These widths establish padding at01,05–07,11–13,1D and23. A read-only attempt
to observe the setter from the later CTIRQ1 archive saw no setter calls because
the packet already existed. It is negative provenance, not a claimed dynamic
producer receipt. Exact raw windows, hashes and disassembly are retained in
external `research/sim-wood-packet-abi-evidence-20261104.json`, SHA256
`663720f91fbb1f793be0d2e31d6e386e4700a6e88983968469db46d39e08ee03`.

## Receipt and lifetime

At the first actual FIR store, the existing descriptor now validates declared
fields and seals all36 bytes read from the real saved MED pointer. Padding is
never normalized, replaced or synthesized. Every byte remains covered by the
existing evidence digest. The v1 keys and tag are unchanged, so earlier
zero-padded receipts retain their exact shape and hash.

The FIR, MED configuration, operation echo, VBI output and first-tone owner
compare their live, still-owned packet against all36 sealed bytes. The original
fixed-allocation path retains its exact24-byte check. Later historical joins
continue to use the immutable descriptor; they do not reacquire ownership of
freed MED memory. This changes data interpretation, not HLE caller authority,
virtual-input budgets, hardware status or DSP execution.

The new suite passed43 leaf/ABI checks without skips, including every declared
byte's corruption, all nine padding lanes, types/bounds, digest changes and
legacy24 behavior. An installed native test executed FIR16 and the four MED
configuration accesses, preserved the exact packet and all prior input histories,
then saved/restored the complete graph:1 passed without skips. The existing
cold-request leaf suite passed27 checks without skips. Native operation/VBI
and subsequent pending-key progress remain unvisited in this capture. The
original fixed-allocation suites also passed65 FIR checks and275 MED/operation/
VBI/keytone checks without skips.

## Actual continuation frontier

The immutable cause-proof source plus only these six changed modules ran from
the genuine pre-FIR state without another contact. In
`native-sim-tone-padding-20261104-153000`, `fir16.ppst` is SHA256
`b2b71d7c661400dcfb18ef463b8a2f013813ebf81d2bf199fa34692144d73461`
at CPU206898214/device335160146, and `med4.ppst` is SHA256
`afb8a992bcb5fd653d5fb36ffaed9944cb86b38e3b9b37e7d223dd1986f2deee`
at CPU206898227/device335160159. Both are normal complete archives. The
descriptor retains BD/FF/FF, and the four MED accesses are900/100/100/900.

The next actual frontier is an unrelated fully-retired SIM interrupt proof at
40000F7E, CPU206899343/device335308231: its native TDMA timing metadata guard
rejects. That failure is preserved. Operation/VBI and the original first-tone
inputs are still unissued, native key callbacks remain0 and the frame count is51.
All source hashes match the run manifest. No visible SIM-present key result,
extra hardware input or physical audio result is claimed from this prefix.
