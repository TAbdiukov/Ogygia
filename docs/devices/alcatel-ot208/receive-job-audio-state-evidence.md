# Receive bookkeeping after the native audio callback

## Confirmed capture and unchanged input scope

The complete external checkpoint
`runs/cold-unlocked-bounded-gaps-20261103/vbi-output-to-audio-active-receive-checkpoint`
stops at the existing deferred receive read `0818365E`, logical request2216,
CPU185153931/device199468587. Its diagnostic SHA256 is
`8b41633690220a05ade94844f57e6a7c9307cd77de37b8940aa2530dd9d8fa98`.
Matching low RAM, SRAM, trace and actual bounded provider host state are present.
The host-state export SHA256 is
`76b07c41b56253b0da89531e2445ed5c91a39d45c93a0a208632e8dc103cdc9a`.

**CONFIRMED runtime:** the already approved job provider has published6633
words and awaits request2216. All2220 captured DSP commands remain pending.
The ordinary receive flag tuple is exactly current0/previous1002/period5000/
other256. Audio-manager words at `45BAC` are exactly
`(10,0,1,1,08184AF9,00020040)`: ordinary state10, producer1/consumer1 and the
consumed first callback/packet. Byte `45B78` is0; marker byte `BB4C0` is1.
The [AFE start](afe-pending-audio-start-evidence.md) and
[VBI notification](vbi-pending-audio-notification-evidence.md) remain pending.
None of these ordinary words establishes physical audio or DSP completion.

This refinement supplies no new test vector, result epoch, physical input or
notification. It allows the previously approved raw0/0/0 receive triplets only
within the same identified job and its existing logical5..2740 bound. Frames3
and key count0 do not establish Home or an interactive transition.

## Native flag writers and copy/reset order

**CONFIRMED raw:** the audio callback `08184AF8`, after its MCU notification,
ORs10 into ordinary `45BAC` at `08184B88..08184B90`. The queue dispatcher
increments its CPU consumer before invoking that callback. Thus state10 and
producer1/consumer1 record CPU queue work; they are not a DSP acknowledgement.

The copied native frame helper calls ARM thunk `40004A2C` at `40003250`.
The thunk targets Thumb `080D9651`, whose audio-manager tail at
`080D9784..080D9790` reads ordinary state `45BAC` and returns its retained
true flag when that state is nonzero. The copied caller at `40003254..40003262`
then ORs1000 into the current flags at `BB544`.

The separate copied reset helper performs current-to-previous copy at
`4000182A/4000182C`, then clears current at `4000183E`. These native operations
produce the observed current0/previous1002 combination. The extra1000 is MCU
audio-state bookkeeping, not ready/status data from the unimplemented engine.

The supplied original C `sub_27F89C`, lines600884–600911, corroborates the
conditional frame operations, OR1000 and marker update, but loses the assigned
return value before its `if(v0)`. Raw execution of `080D9784..080D978C` resolves
that decompiler omission. The C is not compiled or treated as executable truth.

The additional guarded copies are:

| Live SRAM | External image source | Size | Purpose |
| --- | --- | --- | --- |
| `40001820` | `0827DDB0` | `48` | Current/previous flag copy and reset |
| `40003200` | `0827F790` | `E4` | Frame, audio-state and marker producer |
| `40004A2C` | `08280FBC` | `0C` | ARM-to-Thumb audio-manager thunk |

Sizes are hexadecimal. The native audio-manager function and callback code
are independently compared against the external image.

## Omitted marker during the observed transition

The actual callback FIFO has producer2521/consumer2519. Its last consumed
entry is deferred callback `(08183655,3)`; its tail is immediate callback
`(08183581,6)` followed byNULL. The ordinary marker callback is absent.
This exact depth2 shape differs from the usual depth3 shape.

**CONFIRMED raw:** `4000321A..4000321E` tests `BB4C0` before optionally
enqueuing the marker. The same helper later writes1 to that byte if it is0 at
`400032B2..400032B8`. The previous accepted immediate request2215 established
the pending-audio context with marker byte0. Its later value1 is the native
postcondition and does not prove a marker had been queued earlier.

**STRONG INFERENCE from code and captured FIFO:** the observed audio transition
crossed the native conditional with the earlier zero marker byte, omitted that
callback, then restored the byte to1. This is restricted to its demonstrated
transition epoch. The actual TDMA epoch advances from frame1245/validation1246/
request-withdrawal555 to frame1246/validation1247/request-withdrawal556. The
marker owner has555 consumed inputs and retains a further unconsumed request;
this provider creates or consumes none of them.

## Guarded refinement

The provider retains strict intrinsic behavior for this additional context.
Optional constructor callbacks `afe_start_snapshot` and
`vbi_notification_snapshot` must be supplied as a pair. An existing owner can
attach them once through `configure_audio_active_provenance(...)`; this changes
no admission counter, queue, digest, timing or previous word history.

The additional case requires the exact flag tuple0/1002/5000/256, the exact
consumed first audio packet/state10 and marker-byte1, unchanged copied/native
producers, and both real output owners still pending. Their exact AFE
request/read/reassert and VBI0838 request records must match. An absent callback,
completed request, altered packet, other flag pair or arbitrary bitmask remains
diagnostic. In particular current2/previous1002 has not been admitted.

The first audio-state10 callback must be the next deferred result after its
accepted pending-audio immediate slot2, at the exact next frame/validation/
actual-request epoch. Its omitted-marker FIFO is allowed only in that epoch.
The subsequent immediate callbacks may share the same omission; a marker cannot
appear or disappear between words or completed triplets within that epoch.
Later marker-bearing depth3 contexts keep the original fresh-marker threshold.
The old consumed count555 cannot authorize arbitrary future frames.

All existing job identity, actual MCU request history, gain/channel source,
saved deferred pair, native queue/filter prefix, bounded callback FIFO,
access width/order/PC, timing pulse, marker and logical serial guards remain.
The accepted AFE/VBI requests and every DSP command stay pending. No physical
samples, audio engine execution, DSP/MMIO results, success, IRQ or acknowledgement
is supplied, and playback control `5800041C` remains outside this refinement.

## Validation

The46 new checks cover paired/default/one-time callback configuration, exact
pending predecessor records, packet/state/marker/code provenance, unsupported
flag pairs, transition epoch and FIFO shape, marker omission lifetime, and
unchanged admission history on rejected requests. Synthetic later marker-bearing
cases exercise predicates only and are not labelled visited runtime evidence.

Two external regressions restore the actual2216 RAM, registers and bounded host
state, without substituting guest state. They execute respectively its three
deferred reads and the full twelve-read drain through immediate2217..2219 using
unchanged ROM and copied code. Native callbacks advance the result FIFO from
2215/2215 to2216/2215 or2219/2215 and update the corresponding filters. Audio
state, flag tuple, marker byte,2220 pending requests and pending AFE/VBI records
remain unchanged. Only the previously approved raw zero words are supplied.

The new suite plus prior job, empty-credit and pending-audio regressions passes
166 checks with zero skips in27.24 seconds, with every external capture and
gain-characterization artifact configured. External variables include
`OT208_UNLOCKED_FIRMWARE` and `OT208_RECEIVE_JOB_AUDIO_STATE_CHECKPOINT`;
missing optional evidence skips rather than passes. No desktop or cursor actions
are used.

Root's broader job/component/profile/Board union passes189 checks with zero
skips in35.26 seconds. After the final same-epoch marker tightening, the
affected46 component plus4 Machine checks separately pass50 with zero skips
in9.16 seconds. Compilation, whitespace and independent read-only review pass.
These are focused unions and a targeted rerun, not a full-repository regression.
