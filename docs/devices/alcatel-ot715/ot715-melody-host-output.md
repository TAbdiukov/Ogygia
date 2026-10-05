# OT-715 melody rendering and elapsed host output

This records host presentation separately from the original sound producer,
mailbox transactions and guest deadlines. The supported external image is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Original SEQ events and the [documented approximate instruments](ot715-ringtone-assets.md)
remain the sound source; no recording is substituted.

## Native elapsed route and host computation

Fresh reset, SIM present, normal realtime board policy and physical contacts
reached Home → My setup → Sounds → Latinos → Zouk → C. Native initialization
queued `1922`, returned success and consumed `1916`/selector6. Both original
file/parser/stream calls returned zero. Latinos transported966 bytes in69 DATA
frames; Zouk transported2002 bytes in143 more frames. Two native cancellations
then completed STOP, RELEASE and cleanup, returning the endpoint to idle.

The old Python renderer blocked the emulator thread at transport EOF. Guest
ticks stayed fixed during this host computation, but the next elapsed sample
included its wall time in board debt. Optional generic segmented oscillator
arithmetic now accelerates the same existing voices. Missing DLL exports retain
the Python fallback. Segments contain at most2048 samples and reset their
oscillator origin from absolute time. This does not change a CPU clock, device
deadline, native event, instrument choice or the established short startup
renderer.

Two independently fresh, instrumented elapsed trials used the same16000-phase
dwell per selection. They are single measurements, not repeated quiet benchmarks.

| Measurement, host seconds | Python arithmetic | Native arithmetic |
| --- | ---: | ---: |
| Latinos synthesis | 1.338 | 0.029 |
| Latinos synthesis plus host submission/capture | 1.622 | 0.313 |
| Zouk synthesis | 6.175 | 0.239 |
| Zouk synthesis plus host submission/capture | 6.768 | 0.900 |
| Entire boot/menu/preview/C route | 57.602 | 52.982 |
| Visible Home | 20.620 | 21.822 |

The three captured clips are byte-identical after host gain:67294 startup,
392740 Latinos and646299 Zouk frames at22050 Hz. Their concatenated PCM SHA256 is
`7bdb33cb8db1adff3a222b41d0ca229bcc26077212f866b30480254d90b2ccdc`.
Both routes preserve the original cancellation lifecycle and report no audio
output errors. The observed route got shorter in this pair, but the different
Home timing, elapsed scheduling and concurrent host load prohibit a stable
whole-phone speedup percentage or a startup-speed claim. Instructions committed
were not metered; these work rates do not establish MHz.

Private evidence is beneath
`artifacts/devices/alcatel-ot715/ringtone-preview-20261006/`:
`final-elapsed-preview-long` and `native-additive-elapsed-preview` contain
source hashes, helper hashes, settings, guest phases, wall/process times and
renderer/submission/STOP observations. Loaded modules were preloaded before
measurement. Neither process observed source drift while executing. The native
helper SHA256 was
`d754e15c815103655d2238f9c4b83b405be7c6768f785db2a6e0ea834c396c59`.
Concurrent IAL integration changed source between the two processes; these
requests and captured clips are SEQ. Captures and external inputs stay ignored.

## Natural completion versus host playback

A separate fresh Circus trial used actual SDL/WASAPI playback. Its original
descriptor requested two repetitions:1414 transported bytes,101 DATA frames,
402387 PCM frames and18.248844 seconds of host audio. Native B7/ACK followed
the unchanged31632-phase deadline, then STOP/RELEASE/cleanup returned idle;
there was no native cancellation. Physical C was pressed after that sequence.

With the old immediate host stop, submission-to-native-STOP lasted only13.298
wall seconds. The correct guest interval was18.249 seconds, while board debt
fell from30572 to22670 phases. Catching up guest time therefore cut roughly4.951
seconds of already queued PCM. This is a host presentation mismatch, not evidence
that the score, native deadline or physical ARM frequency is wrong.

Removing the extra sound probes, boot measurement, PNG captures and checkpoint
serialization did not eliminate the mismatch: the minimal control still reached
native STOP after15.256 host seconds. It retained only Home/key-consumption and
committed-release observers to validate physical contacts. It is not literally
an observer-free interactive benchmark. This control already loaded the host
drain change and therefore must not be described as another audible truncation.

The host presentation correction distinguishes matched natural completion from
cancellation. Natural completion drains queued PCM; explicit cancellation,
replacement and emulator close retain ownership of stopping that channel.
Guest IRQs, B7 eligibility, ACK, STOP/RELEASE and cleanup do not wait for SDL.
Host handles are not saved as guest hardware state. This policy addresses output
lifetime; it does not recover the unknown original DSP instrument algorithms or
solve general elapsed-debt/host-throughput limitations.

The original WASAPI evidence is `native-additive-live-circus`; the reduced
control is `native-additive-live-circus-control`. The control loaded the first
drain implementation, with later source edits to melody/tone files recorded
explicitly. It is not a final-source validation claim.

## Frozen-source native completion and C

Two later fresh minimal-observer WASAPI runs use the production helper with
unchanged source hashes throughout execution. Both play the full Circus clip,
receive native B7/ACK and complete one STOP/RELEASE/cleanup, returning idle with
`cancelled=0`. The first deliberately keeps the phone running until SDL
`get_busy()` is false before physical C. The second requests C sooner after
guest cleanup. Concurrent tests/builds made their host execution slow: native
completion followed SDL submission by54.650 and30.184 wall seconds, respectively,
longer than the18.249-second clip. Therefore neither is proof of cancellation
while SDL is still playing. Their full-route142.908/125.976 seconds are not quiet
performance measurements.

Both do prove the original idle-C cancellation path. After the native sound
record becomes idle, the generic stream-stop constructor can be skipped.
The Sounds page still executes `03D5B4AE → 03DC8BEC` at original call-site
`03D5B4C2`, then its source/timer cancellation. The OT-local
`NativeSoundCancelObserver` checks the supported image/code, native UI task,
caller-owned stack/view, flags and matching admitted retained SEQ/IAL source.
It retires only the matching naturally finished host channel. Active audio
cancellation stays with the native device lifecycle. No guest register, memory,
return value, queue or timer changes.

The observer's retired counter remains0 throughout native completion and rises
to1 only after physical C. There is no second DSP STOP or artificial native
cancellation. This is recorded in `final-native-live-circus-drain` and
`final-native-live-circus-cancel`, including SDL play/finish/stop/busy telemetry
and the production DLL hash. These successful slow-host native runs must not be
relabelled as a still-playing drain/C control.

One final fresh minimal-observer WASAPI control ran after the main test suite
and its unchanged Composer rerun ended. The pre-run inventory found no Python
processes; other host activity was not exhaustively excluded. It used the same
production helper and had no source drift. Circus started SDL output at29.416
wall seconds/guest21290. Native natural completion reached host `finish` at
41.881 seconds/guest52962, only12.465 wall seconds into the18.249-second PCM
clip. SDL remained busy and the channel remained in `finishing`. Native
STOP/RELEASE/cleanup reached idle at41.912 seconds/guest53017, still with SDL
busy, ACK1 and `cancelled=0`. This directly verifies retaining active host
output after natural guest completion under elapsed catch-up.

That diagnostic then failed its `selected_ringtone` Sounds-list header predicate
(`Original Sounds list is not active`) before issuing physical C. It exited1;
there was no CPU/device trap. The archived evidence is
`final-native-live-circus-idle-cancel`. Therefore cancellation while SDL remains
busy was **not exercised**, although busy drain was observed. The earlier
successful native C trials and focused observer tests cover cancellation
ownership, but do not close this particular live overlap condition. No clocks,
guest state or deadlines were adjusted to manufacture it. There was no repeat
with that unchanged diagnostic predicate.

## Final physical C during busy drain

The raw firmware explains the diagnostic failure. Original `03DC1E16` sets
dispatch globals from `03098888+24*controller`: record+14 supplies header
`030989A8`, +C supplies context `030989AC`, and +8 supplies state `030989B0`.
The pending-event dispatcher `03DC2510..2524` changes that controller while
servicing unrelated views. Those globals are not a permanent current-user-page
pointer. Sampling them immediately after the cleanup IRQ can select controller0
instead of the Sounds page.

One authorized fresh harness-only retry used the original user view-stack top
(`030989E4`, depth `030989EE`) and its retained controller record. Before C it
required the native Sounds callback, selected catalogue entry, matching retained
descriptor/source and native cancellation flags. It did not weaken a production
guard or mutate guest state. If the actual user view had left Sounds, the harness
would have aborted before sending C. The captured original LCD frame and stack
`[1,2,4]` confirmed Sounds controller4, header030A8568, context0309E484,
selection24/Circus and source90A3A31A, while dispatch globals still selected
controller0/context0309DBB0.

This retry completed successfully in42.362 wall seconds with stable production
source hashes and the same production DLL. SDL began the18.248844-second Circus
clip at29.642 seconds/guest21210. Native natural completion marked it finished at
41.935 seconds/guest52866,12.293 wall seconds after submission; cleanup reached
idle at41.964 seconds/guest52913 while SDL remained busy. The actual physical C
contact began then, passed the original matrix admission and native UI release
path, and reached guarded call-site03D5B4C2 at42.069 seconds/guest52976,
task16E0, stack0307595C, view0309E484. That call changed SDL busy from true to
false and retired the matching finished host channel exactly once.

Native ACK1, STOP1, RELEASE1 and cleanup1 remained unchanged, with `cancelled=0`
and idle afterward; no second DSP STOP was invented. Host audio reported no
errors. The unchanged diagnostic policy still logged15 explicitly declined
unsupported requests:6 volume ramps,1 generated tone and8 key tones. Those are
original failure-path declines, not newly supported sound or guest traps.
The Circus PCM remains402387 frames with SHA256
`3bc7138e6aa428932a70e8f94d5b9e87bf9e5f1589d040f4ffc3c979255d3a12`.
Private evidence is `final-native-live-circus-idle-cancel-guard`, including the
retained-controller records, original LCD frame, physical contact, matching
observer event and SDL telemetry. The prior exit1 remains an explicitly failed
diagnostic. This single corrected-harness retry closes the live busy-drain/C
condition; there were no further trials.
