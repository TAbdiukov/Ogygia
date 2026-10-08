# Native ringtone preview: evidence and implementation

**Update, 7 October 2026:** this page preserves the earlier SEQ/IAL preview trials.
Its VOX rejection tables and unresolved codec/rate statements describe that
recorded baseline. Subsequent [VOX playback](ot715-vox-playback.md) establishes
independent GSM-HR decoding and guarded original Games/A3 transport, EOF,
cancellation and save/load. Original DSP timbres and physical calibration remain
unresolved. Later [implicit melodic routing](ot715-melodic-reset-selection.md),
[ROM kit selection](ot715-rom-percussion-selection.md) and
[IAL harmonic-family evidence](ot715-ial-waveform.md) supersede the earlier
program-8 defaults and triangle waveform used in these recorded trials.

The later [preview-switch cancellation evidence](ot715-preview-switch-cancellation.md)
records a separate original file cancellation before DSP START. Its native
RELEASE must retain its pending-request ownership rather than borrow the already
completed startup lifecycle. It also covers cancellation after START but before
CONTROL, shared SEQ/VOX clock ownership and passing native cross-format controls.

The default Sounds menu was silent because diagnostic HLE declined every later
stream before native event `1905`. Disabling diagnostics exposed a second
boundary: the DSP adapter only admitted the first startup descriptor and rejected
later `04F5` setup packets. The original resources were readable; neither a
missing file-ready flag nor host mute explained these controlled trials.

The corrected OT-local endpoint accepts checked native SEQ streams and produces
polyphonic PCM. **Instrument timbres and playback launch are approximate**:
this does not execute recovered DSP firmware or establish original prebuffer,
underflow, restart or optical/audio electrical behavior. IAL now uses the
separate [original ARM tone-register path](ot715-ial-tone.md), with provisional
factory tuning/gain and an approximate waveform. VOX took the logged
native error path in these earlier trials. The three-second startup recording is not a
ringtone reference and is never used as a playback asset.

The later [native volume-refresh correction](ot715-sound-volume-update.md)
handles the proved190F/mode11 column7 caller and both maximum-column branches
separately from1918 key-tone cancellation. The copied-NOR elapsed reproduction
passes this trap but still queues previews without reaching their consumer;
its remaining silence is recorded separately from the working controlled routes.

The [guarded SEQ factory-option fallback](ot715-seq-factory-flags.md) also handles
Ding/Fanfar headers that request170C instead of carrying inline flags. Its zero
option nibble is provisional and limited to the original admitted SEQ caller;
the distinct VOX interpretation was outside that SEQ-only change and now has
its own [guarded continuation](ot715-vox-resources.md).

## Configuration and reproduction

Evidence uses external KK188451 SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
Initial SEQ evidence starts at revision `d1b52fe`; the IAL/host-output extension
starts at `031b791`. Reports retain hashes of all executing source modules and
both diagnostic scripts. Recorded trial settings: guarded factory HLE,
local SIM, Timer0 board clock, diagnostic sound on, deterministic board time,
1,000/6,000 work allowance, native polling cache on; no absolute CPU MHz claim.
The current default allowance is 500/3,000; see [ringtone pacing](ot715-ringtone-pacing.md).
Host output is mono signed16 little-endian at22050Hz, gain0.25, no host key clicks.
Headless captures do not independently prove a working physical speaker.

From fresh native Home: **OK → Down ×3 → OK → OK**, then move the selection.
This is My setup, then its first Sounds entry. Initial index25 is Escape;
Up selects Circus(index24), Down selects Latinos(index26), another Down Zouk(27).
Names below are catalogue labels, not a guarantee of localized spelling.
Opening Sounds alone did not preview during1,000 phases. Focus change arms a
native dwell timer; it is not immediate playback or an OK-confirmation action.

```powershell
.\.venv\Scripts\python.exe -X utf8 -O scripts/trace_ot715_ringtone_preview.py C:\firmware\ot715.dat --selection-steps 1,1 --dwell-phases 8000 --roundtrip-states --close-menu --output artifacts/devices/alcatel-ot715/my-preview
```

The tool requires a new output folder. `--checkpoint` plus `--checkpoint-stage
sounds` permits post-initialization iteration; `--selection-steps -1` selects
Circus, while0 continues an existing preview. These states do not establish
cold sound initialization. `--no-probes` is the passive-observer control;
`--no-poll-cache` and `--strict-sound` select separate diagnostic trials.
`--timing-mode realtime` selects the separate elapsed experiment. Later fresh
elapsed trials also observe the native initialization kick and streaming; the
prior sparse probe's absence is not a universal initialization failure.

## Native causal path

All addresses and event identifiers here are **hexadecimal**, except explicitly
decimal timer units/categories and list indices. Actual executed code is the
Hex-Rays label plus `00A00000`; copied low code is a separate alias.

1. Sounds action58 at `03D57ADE` calls `03DC28AE(4,36)`. Header at
   `u32(030989A8)` has callback+1C=`03D5B4C9`, selection u16+2C, count u16+36=46.
2. Native focus eventF018 reaches `03D5BC0E`, cancels old preview, refreshes
   `03D5B882`, checks getter6029=1 and calls `03DED410(1,11 decimal)`.
   Unit4 conversion is `delay*650//3+1`; this requests217 native timer units,
   approximately1,756 board phases, rather than a one-millisecond timer.
3. Timer packet6000 reaches `03DC3768`, category58/subtype11, then
   `03DC384A/03DC29C2`, event6B and `03D5BD2C`. `03DC8EA8`/`03DC8C8E`
   request type7/8, using the native context+8C source and+9C eligibility.
4. `03D1920A`, arbitration `03D1A55A/03D1A62E`, table dispatch `03C3A718`,
   descriptor builder `03D199DC`, API `03C0592E`, event1905 and consumer
   `03C041E6` execute. Descriptor+7=repeat count2, **not volume**.
5. Original file/parser `03C03F70` opens the encoded A3 handle and reads header,
   section and repeated payload. Latinos reads its478-byte section twice with
   native status0; SHA256 each is
   `a64d3dac4684b32efd4a3b383d4d5e6c437a30daad2981fb3cf0a60466d62b8c`.
   `0307EBBC=32` is a file offset in this source-kind1 path, not a RAM pointer.
6. Descriptor copy `03C04224/26` precedes the new read-only observer at
   `03C04228`. It binds that original descriptor before prefill changes counters.
   Producer `03C03CF4` removes the intermediate01FE between repeats. ARM driver
   action6 sends setup `(0437,1,1CBA,0,04F5,timebaseLow,tag/high,00FF)`;
   action7 sends0225 CONTROL and093C DATA through the original504-byte ring.
7. Every accepted14-byte DATA transfer matches both the consumed native ring
   and the exact ordered resource/repeat bytes. Exhausted producer/counters and
   native padding authorize terminal completion; unrelated packets remain strict.
   B7→`03CD8C28`→event1919→`03C04672` retains native ACK, STOP, RELEASE and cleanup.
   Focus/C cancellation uses the distinct original1918 and driver callback path.

**Initialization was reached:** file-ready `030803AC=1` at Home;
`03C25356→03C254EC→03C02D26/3E` queues1922 at slot0307EB9C at phase1220,
magnitude3/unit1. Handler `03C0531C/38` executes1256; callback `03C02E78`
publishes1916 at1266 and restores1005 with saved selector6. Startup consumer
executes2318; native Home is9568. The distinct startup callback03C2569C does
not replace this prerequisite. The earlier sparse trial only failed to observe
these operations, whereas this fresh trial positively observes them.

Entity resolution is `u8(0307EC1C)` → descriptor table030E2240 → descriptor+8
(control) → control+8 (component). Observed handle1 gives ROM03C45844,
RAM03007F30, then0300AD28. Cached byte0307EBA0 is not a pointer.

## Blockers and confidence

| Stage | Verified evidence / behavior at the recorded baseline | Confidence | Boundary |
| --- | --- | --- | --- |
| Request/dwell | Focus arms217-unit timer; expiry requests original selected source | CONFIRMED | Works in controlled deterministic route |
| Initialization | Kick,1922,selector callback1916 and1005 observed fresh | CONFIRMED | Observed in deterministic and later fresh elapsed routes; not the reproduced preview blocker |
| Default policy | Previously redirected later03C05934 to03C05952/status10003C00 | CONFIRMED | Fixed for admitted original SEQ and IAL requests |
| Preview volume | Native event190F(0,6,3) caches property; format1 ramp flag is0 | CONFIRMED | Exact caller allowed; other170F ramp contracts remain unknown |
| File data | Native opens/parser/read counts and original payload hashes agree | CONFIRMED | Works; A3 handles are not physical pointers |
| DSP setup | Later tag changes word6 high byte; startup-only guard rejected it | CONFIRMED | Separate guarded melody endpoint implemented |
| Cancel during DATA | Exact CD86AA callback can occur one tick before its owned DATA completes | CONFIRMED | Final guard retains that transfer; original STOP/RELEASE follows, rather than requiring an idle mailbox |
| Note timing | Opcode1B is relative note timebase and scales gates, not waits | STRONG INFERENCE | Corrected using primary MSEQ definition and raw gate/wait relationships |
| Instruments | Sequence selections present; eight tracks lack initial channel instruments | CONFIRMED data / APPROXIMATE output | Explicit decoder-only substitutes, never guest writes |
| Playback epoch | Existing adapter schedules duration after complete EOF transfer | PROVISIONAL HLE | Unverified launch/prebuffer/underflow; retained, not claimed hardware proof |
| IAL | Original ARM interpreter,1707 pitch consumption, mode25 gain and tone-register writes | CONFIRMED control / PROVISIONAL factory tuning and host waveform | Implemented separately; see [IAL evidence](ot715-ial-tone.md) |
| VOX |0990 +14 opaque bytes+0200,4200 every12th frame | CONFIRMED framing / UNKNOWN codec | No decoded PCM or native playback; fourteen bytes alone do not establish GSM-HR |

Preview volume getter60B4 supplies6. Its property does not require an invented
6-to-decibel conversion: original `03C04D42` stores6/3 and `03C03B74` consumes
primary+1=7 through the existing mode11 calibration.170F is only the actual
ramp delay. The SEQ branch03C040CA..DA caches170C's low nibble at0307EBA5;
03C05272..76 tests its bit3 to choose maximum-volume row column8 versus10 at
level7. The separate VOX branch03C04194..A2 caches170C bits4/5 as a two-bit
value, which cannot supply that bit3. Neither extraction identifies a VOX codec.

## Inventory and qualified sufficiency

A0 catalogue03B3DE50 links46 files through A3 bank03AFB644. Locations and lengths
below are original resource extents. The [asset evidence](ot715-ringtone-assets.md)
explains parsers, headers, channel state, IAL native export and instrument limits.
`scripts/inspect_ot715_ringtones.py` reproduces JSON with raw hashes, section
locations/lengths, opcodes, note timing, channel/program references and explicit
unknowns, without assuming that a filename is a playable asset.

| Catalogue name | ID | Physical address | Bytes | Decoded content / unresolved dependency |
| --- | --- | --- | ---: | --- |
| Chimeshigh.SEQ | A302 | 03AFB750 | 66 | 4 notes, 32 payload bytes; programs 0 |
| Chimeslow.SEQ | A303 | 03AFB792 | 66 | 4 notes, 32 payload bytes; programs 0 |
| Ding.SEQ | A304 | 03AFB7D4 | 48 | 1 notes, 14 payload bytes; programs unknown; missing initial channel state |
| Tada.SEQ | A305 | 03AFB804 | 58 | 3 notes, 24 payload bytes; programs unknown; missing initial channel state |
| Notify.SEQ | A306 | 03AFB83E | 66 | 4 notes, 32 payload bytes; programs 8 |
| Drum.SEQ | A307 | 03AFB880 | 134 | 16 notes, 100 payload bytes; programs 8 |
| Claps.SEQ | A308 | 03AFB906 | 48 | 1 notes, 14 payload bytes; programs unknown; missing initial channel state |
| Fanfar.SEQ | A309 | 03AFB936 | 80 | 6 notes, 46 payload bytes; programs 0 |
| Chordhigh.SEQ | A30A | 03AFB986 | 60 | 4 notes, 26 payload bytes; programs 0 |
| Chordlow.SEQ | A30B | 03AFB9C2 | 60 | 4 notes, 26 payload bytes; programs 0 |
| Rendez-vous.IAL | A30C | 03AFB9FE | 31 | 11 decoded events; original ARM tone path, approximate waveform |
| Gameover.SEQ | A30D | 03AFBA1D | 210 | 28 notes, 176 payload bytes; programs 80 |
| Suspens.IAL | A30E | 03AFBAEF | 24 | 9 decoded events; original ARM tone path, approximate waveform |
| Cucaracha.IAL | A30F | 03AFBB07 | 41 | 20 decoded events; original ARM tone path, approximate waveform |
| Danse.IAL | A310 | 03AFBB30 | 23 | 6 decoded events; original ARM tone path, approximate waveform |
| Bip bip.IAL | A311 | 03AFBB47 | 16 | 3 decoded events; original ARM tone path, approximate waveform |
| Ring.IAL | A312 | 03AFBB57 | 41 | 20 decoded events; original ARM tone path, approximate waveform |
| Ring2.IAL | A313 | 03AFBB80 | 27 | 8 decoded events; original ARM tone path, approximate waveform |
| Ring3.IAL | A314 | 03AFBB9B | 29 | 9 decoded events; original ARM tone path, approximate waveform |
| Alert.SEQ | A315 | 03AFBBB8 | 162 | 20 notes, 128 payload bytes; programs 80 |
| Film.IAL | A316 | 03AFBC5A | 171 | 100 decoded events; original ARM tone path, approximate waveform |
| Space.SEQ | A317 | 03AFBD05 | 344 | 50 notes, 310 payload bytes; programs 80 |
| Mozart.IAL | A318 | 03AFBE5D | 139 | 77 decoded events; original ARM tone path, approximate waveform |
| Vivaldi.SEQ | A319 | 03AFBEE8 | 330 | 48 notes, 296 payload bytes; programs 80 |
| Circus.SEQ | A31A | 03AFC032 | 742 | 139 notes, 708 payload bytes; programs 8 |
| Escape.SEQ | A31B | 03AFC318 | 710 | 141 notes, 676 payload bytes; programs 0,8 |
| Latinos.SEQ | A31C | 03AFC5DE | 512 | 89 notes, 478 payload bytes; programs unknown; missing initial channel state |
| Zouk.SEQ | A31D | 03AFC7DE | 1032 | 209 notes, 998 payload bytes; programs 8,32; missing initial channel state |
| Ragtime.SEQ | A31E | 03AFCBE6 | 492 | 92 notes, 458 payload bytes; programs 0 |
| Reggae.SEQ | A31F | 03AFCDD2 | 446 | 83 notes, 412 payload bytes; programs unknown; missing initial channel state |
| Hummel.SEQ | A320 | 03AFCF90 | 712 | 126 notes, 678 payload bytes; programs 0 |
| Schubert.SEQ | A321 | 03AFD258 | 640 | 122 notes, 606 payload bytes; programs 0 |
| Jazz.SEQ | A322 | 03AFD4D8 | 422 | 74 notes, 388 payload bytes; programs unknown; missing initial channel state |
| Bass.SEQ | A323 | 03AFD67E | 450 | 82 notes, 416 payload bytes; programs 0,56; missing initial channel state |
| Bird.VOX | A324 | 03AFD840 | 4000 | 222 framed blocks; codec/rate unresolved |
| Door bell.VOX | A325 | 03AFE7E0 | 2902 | 161 framed blocks; codec/rate unresolved |
| Cow.VOX | A326 | 03AFF336 | 1138 | 63 framed blocks; codec/rate unresolved |
| Cuckoo.VOX | A327 | 03AFF7A8 | 6808 | 378 framed blocks; codec/rate unresolved |
| Foghorn.VOX | A328 | 03B01240 | 3118 | 173 framed blocks; codec/rate unresolved |
| Froglaughter.VOX | A329 | 03B01E6E | 760 | 42 framed blocks; codec/rate unresolved |
| Monkey.VOX | A32A | 03B02166 | 4414 | 245 framed blocks; codec/rate unresolved |
| Police.VOX | A32B | 03B032A4 | 7474 | 415 framed blocks; codec/rate unresolved |
| Manga attack.VOX | A32C | 03B04FD6 | 3352 | 186 framed blocks; codec/rate unresolved |
| Whistle.VOX | A32D | 03B05CEE | 1156 | 64 framed blocks; codec/rate unresolved |
| Witch.VOX | A32E | 03B06172 | 5584 | 310 framed blocks; codec/rate unresolved |
| Yeah.VOX | A32F | 03B07742 | 1264 | 70 framed blocks; codec/rate unresolved |

SEQ event data is sufficient for bounded approximate polyphonic playback of all 24
stored tracks at the tested scalar/repeat policy. Sixteen establish all channel
state; eight require reported decoder-only initial program/volume assumptions.
The renderer implements the evidenced program identifiers0/8/32/56/80, but its
harmonic weights/envelopes are substitutes. No DSP ISA, original patch algorithms
or internal ROM has been recovered. IAL data is sufficient for native note/control playback through the separate
tone-register model; original analogue waveform and factory gain remain unestablished. VOX data
is present and framed, but neither codec nor frame rate is established. Therefore
the image is **not yet demonstrated sufficient for faithful playback of all 46**.

## Implementation and validation

`melody_resources.py` creates immutable, hash-guarded plans, including native
repeat handling and14-byte padding. `melody_stream.py` binds original descriptor,
publication sources, task/code/clocks/ring bounds and generation; it retains
transaction authorization across native scratch-RAM reuse. `melody_cleanup.py`
authorizes separate native1919-END and1918-cancellation queue copies. No generic
ARM, LG sound semantics, guest resources, branches or readiness flags change.

`approximate_synthesis.py` mixes independent note voices with original tuning
and RTB gate/delay decoding. Startup remains byte-identical. Shared HostAudio
adds a separate bounded60-second clip API; its existing5-second API is unchanged.
Each clip uses the existing gain/resampler/SDL mixer. Complete states retain
partial accepted bytes, rings, request generation, pending deadline and cleanup;
host handles/caches are rebuilt. Restoring a playing state renders its remaining
tail from original bytes and saved guest time, without reissuing START.

Private evidence root:
`artifacts/devices/alcatel-ot715/ringtone-preview-20261006/`.

- `default-focused`/`strict-latinos-files`: original policy decline versus native
  successful file reads followed by unsupported04F5 setup. No ringtone PCM.
- `final-observed` versus `control-no-probes`: identical final CPU/RAM/low-memory/
  device state for the earlier diagnostic route. Observers were read-only;
  this pairing predates functional admission and is not a final playback proof.
- `implemented-circus-3`: original Circus two-pass stream,101 DATA packets,
  1,414 bytes,402,387 PCM frames (18.248832s nominal score). Natural B7 ACK,
  STOP, RELEASE and cleanup complete; endpoint idle. Host82.888s includes
  instrumented guest dwell, not a quiet phone throughput measurement.
- `implemented-switch-final2`: Circus→Zouk cancels the first playing stream
  through original callback/1918 cleanup and begins the next. Streaming and
  pending-playback complete-state roundtrips retain guest/device identity.
- `final-fresh-playback`: uninterrupted reset→Home→Latinos→Zouk→physical C.
  212 DATA packets, two guarded playback schedules, two native cancellations,
  STOP/RELEASE/cleanup pairs and final idle state. Startup67,294 frames,
  Latinos392,740 frames, Zouk646,299 frames, at22050Hz; no output errors.
  Host100.433s covers boot, menus, two8,000-phase dwells and archive checks.
  These are complete decoded captures, not time-aligned recording streams;
  cancellation stops host playback but does not trim an already-written clip.
- Captured Latinos/Zouk peaks4489/6300, RMS804.77/836.14 and zero saturated
  samples at host gain0.25. This proves generated nonzero PCM and correct bounded
  signed mixing, not original ringtone timbre. The default-gain startup PCM segment
  remains SHA256 `6d0958d07c486775675001a8d13ce7e5da2bc3c5842451e70c5389714c1e2299`.

Focused components:121 planner/stream/sequence cases;136 asset/IAL/synthesis/
sequence cases;39 diagnostic-volume cases;10 passive-probe/capture cases;123
shared clip/audio/LG cases, all passing with required external inputs and zero
skips. These are separate runs, not a combined full-suite result. Final native,
repository and package outcomes are recorded below when performed.

## Host output and restored native continuation

`final-windows-mixer/report.json` independently submits original decoded Circus
through the real Windows WASAPI/pygame mixer: one active SDL channel, one played
clip, no host-output errors. This checks actual device routing rather than the
headless/dummy driver. Human listening or original Circus timbre was not verified.

`final-resume-streaming` starts a separate process with the partial Latinos
archive. It completes the remaining original ring transfers, renders392,740
frames, receives/acknowledges one B7 and performs native STOP/RELEASE/cleanup,
ending idle with no pending deadline or duplicate START. Host128.819s includes
45,000 deterministic guest phases under concurrent test load and is not a
performance estimate. Complete-state equality checks also cover pending playback;
`final-resume-playback` independently resumes a pending Latinos playback state
in a new process, completes the saved guest deadline and the native B7/STOP/
RELEASE/cleanup path, and ends idle. Host89.460s covers35,000 board phases.
Its already-open capture remains in the state-load folder reported by
`host_audio.wav_path`, rather than being mislabeled as the trial folder.
The component test additionally verifies nonzero elapsed-tail offset against
saved guest time without advancing any device clock.

## Remaining host synthesis latency

Before the optional native arithmetic helper, a separate rendering measurement found Circus repeat2 takes7.104 host seconds
(7.094 process CPU seconds), plus0.403s for the same-rate PCM sink; Schubert
repeat2 takes16.580 wall/16.453 CPU seconds plus0.814s in the sink. Rendering
ran synchronously at terminal DATA at that baseline, so long previews could pause the
host UI before playback. This is a host cost, not evidence for a physical DSP
clock or permission to accelerate guest timers. No whole-phone speed improvement
is claimed. An exact fractional-onset waveform-cache trial found278/278 unique
Circus and244/244 Schubert voices, so it did not justify that optimization.
The subsequent [host output investigation](ot715-melody-host-output.md) implements
a bounded native arithmetic helper and natural host-buffer draining, preserving
guest deadlines and the original STOP. It distinguishes pure rendering gains,
whole-route measurements and remaining elapsed-time clock divergence.

## Remaining discriminating experiments

The IAL investigation recovered the original tone-divider literal13,000,000,
prescalers and register writes; its native two-frame countdown and completion now
run unchanged. Physical1707 calibration, gain and waveform remain unknown; the
explicit compatibility values are documented separately, not claimed recovered.
For VOX, follow0990 DSP dispatch and4200 cadence to its decoder/rate selection;
a verified speech decoder or handset transaction establishes more than14-byte
framing alone. For launch, correlate B5 requests, accepted DATA and native action7
with a full handset capture, or decode the DSP handler; compare START/first DATA/
prebuffer possibilities without manufacturing readiness/completion events.
Fresh elapsed trials observed the original kick,1922 timer and distinct1916
callback, followed by native resource reads and DATA; the earlier sparse absence
does not establish a universal initialization failure. No prerequisite is forced.

## Final native phone regression

One uninterrupted `validate_ot715_milestones.py --case all --timeout900` run on
frozen production source passes with source, external firmware and configuration
unchanged. `native-milestones-final2/summary.json` records game122.372s,
persistence writer68.716s and cold reader62.272s. Killer Expo original initializer
03EEC6D8/state40, update/render, digit6→03EE519A/action15 and matched no-key
movement pass; mappings6/4/2/8/5 and disabled joystick fallback remain intact.
Native Language confirmation and C generate622B=01/6205=04 through delayed NOR.
The separate process starts atPC/time0 with only saved NOR deltas and renders
English via original getters/menu code. Protected checkpoints all remain
unchanged:19 game,37 writer,31 reader. This final2 run preceded the narrow in-flight DATA cancellation correction;
final-source regression is recorded separately.

## Final cancellation correction and affected checks

The additional native `final-cancel-streaming2` trial switches Circus→Zouk while
still transferring, then presses C. The second cancellation reaches03CD86AA at
phase19866 with exact original callback/task/stack/tag, while its own093C DATA
is due at19867. Requiring no in-flight transaction was an emulator restriction,
not a firmware prerequisite. The final allowance requires controlled phase,
retained undelivered nine-word093C/0400 packet, matching active mailbox ownership,
no staged request or unread RX, and the established pending transport deadline.
The observer records cancellation only; it does not complete, discard or replace
that DATA. The real mailbox completion and queued native STOP remain responsible
for progression. Wrong ownership, malformed packets, published RX and stale
deadlines remain guarded.

The final-source affected selection passes **339 tests, zero skips**,111.79s:
melody stream/planner/sequence, diagnostics/probes, synthesis/assets/IAL, shared
clip sink and OT code/display/key/UART state restoration. Separate pending-DATA
coverage passes 18 cases, including real mailbox advancement of original bytes
and16 rejected contexts.

`final-cancel-streaming3` verifies the correction in unmodified native control
flow: two cancellation callbacks, two STOP/RELEASE/cleanup pairs,122 accepted
DATA packets, final idle with no in-flight transaction, RX or playback deadline.
No PCM is scheduled before either cancelled stream reaches EOF. All protected
checkpoints remain unchanged. Original03CD86AA sets state8/cancel flag, then
03CD85AA schedules action7; it does not discard the already-active mailbox
DATA. Host27.454s is the instrumented correctness-trial duration.

## Broad suite scope

One complete repository run with both external firmware images passes **6,015
cases,27 skipped,zero failed** in1,813.06s (30m13s). Skips are17 unavailable
optional pending-group exports,6 unavailable optional sparse-code exports and4
Windows symlink-privilege cases. This run began **before the final pending-DATA
cancellation fix**, so it is not presented as a final-source full-suite pass.
Its source audit changes only melody_stream.py, its new guard tests and bundled
device metadata; shared PCM and LG/core sources remain unchanged. The final
339-case selection and fresh native/packaged checks cover the corrected route
separately. Logs/source snapshots are under `artifacts/shared/ringtone-final-tests-20261006*`.

## Final source and package verification

The final-source `native-milestones-final3/summary.json` passes the complete
fresh-reset master with source, firmware and configuration unchanged. Game,
native settings writer and separate cold reader take103.563s,56.000s and51.890s
respectively. The original Killer Expo controls, save/load, delayed NOR language
writes622B=01/6205=04 and cold-process English retrieval pass; all 19/37/31
protected checkpoints remain unchanged. These are instrumented correctness-run
durations, not boot-speed measurements.

Debug and Release were rebuilt from the final pending-DATA correction, installed
in their usual `dist/w5200emu-{debug,release}` folders and passed staged and
installed runtime self-tests. Four bounded fresh OT package smokes (SIM present
and absent in each build) reach the native reset/RTOS/task/timer/display
milestones and generate exactly67,294 startup PCM frames. Each startup WAV still
has SHA256 `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
with no host-audio errors. The12,000-phase budget is deliberately bounded and
does not independently prove reaching Home; the full fresh native trials do.
Results are in `artifacts/devices/alcatel-ot715/ringtone-final2-packages-20261006/validated-packages.json`.

Four final LG package smokes also pass: Debug/Release interactive input and
native AT. Interactive key callbacks and five original AT transactions complete;
each route generates5,496 original firmware PCM frames without audio errors.
Matched routes have identical Debug/Release framebuffer hashes. Results are in
`artifacts/shared/perf-native-final-validation.json` and the accompanying
`ringtone-lg-package-20261006.txt`. The executable hashes recorded in both device
reports agree. External firmware, private captures, NOR deltas and reference
audio are excluded from source commits and clean distributable packages.

## Native IAL and queued-output extension

The follow-up adds the original ARM IAL interpreter's tone-register output,
guarded missing factory1707 tuning and the observed mode25/volume7 gain path.
All ten IAL assets have native preview evidence; Rendez-vous and Suspens also
complete both original repetitions and an active-note state roundtrip. The
remaining eight have bounded playback and native cancellation evidence. See
[IAL trials and limitations](ot715-ial-tone.md). At this recorded baseline the
twelve VOX assets took their logged original error path, and the [bounded
investigation](ot715-vox-boundary.md) established stream1/mode12 transport only.
Subsequent [VOX playback](ot715-vox-playback.md) adds independently verified
GSM-HR decoding and its own native lifecycle, without changing these SEQ/IAL
trial results.

Long SEQ synthesis now uses optional generic segmented native arithmetic with
the complete Python fallback. All 24 original SEQ results differ from scalar
arithmetic by at most one signed16 unit; the measured Latinos/Zouk clips and
startup are byte-identical. The independent review found an empty clip-end
extent could otherwise create a one-past-end segment. Skipping empty extents
before native pointer construction fixes that boundary; four duration/onset
regressions and the complete arithmetic selection pass **34 tests**. The
optimized-Python selection has the expected pytest assertion-mode warning;
the normal-Python full run is recorded separately.

Natural guest completion now drains the queued host clip instead of truncating
it during elapsed catch-up. Original Sounds-page cancellation retires only
the matching completed host channel; active cancellation still follows native
STOP/RELEASE. This changes presentation ownership, not IRQ eligibility,
guest timers or a guessed ARM clock. Detailed measurements and the live-test
scope are in [host output evidence](ot715-melody-host-output.md).

The final corrected source passes another uninterrupted fresh-reset game,
native language writer and separate cold NOR reader. Their initial PC/time are
zero, all 19/37/31 protected checkpoints remain unchanged, and source, firmware
and configuration hashes are stable. Killer Expo initializer/state40,
digit6/action15, controlled movement, save/load and original6/4/2/8/5 controls
pass. English produces622B=01/6205=04 through delayed NOR and is retrieved
through original getters after process restart. Wall159.125/94.938/72.260s
include instrumentation and concurrent load, not performance measurements.
Evidence: `native-milestones-ial-corrected-final/summary.json` beneath the
private ringtone-preview directory.

Corrected Debug and Release builds pass staged and installed runtime self-tests
and eight package smokes. Four fresh OT routes (SIM present/absent in each mode)
generate the unchanged67,294-frame startup WAV. LG interactive routes generate
6,488 captured frames including host key clicks; AT routes generate5,496
firmware frames. Each mode agrees, with no output errors. The clean-package
verifier passes runtime, AT/input/audio feature and external-input checks.
Private build/smoke/audit reports are beneath
`artifacts/shared/ringtone-ial-publication-20261006/`; OT routes are beneath
`artifacts/devices/alcatel-ot715/ringtone-ial-corrected-packages-20261006/`.

One complete normal-Python corrected-source run with both external firmware
images records **6,155 passed,27 skipped,one failed** in2,089.94s. The failure
is LG's Composer native preview/stop/repeat test: the validator reports
`Wall budget expired waiting for firmware/menu readiness`, with no audio error
or rejected score contract. The exact test passes unchanged on an isolated
rerun (**one passed,53.67s**), including all four playback endings, native
cleanup, loop audition and preserved source NVRAM. Concurrent host load is a
plausible contributor; a stable whole-suite all-green result is not claimed.
Skips are17 unavailable optional pending-group exports,6 unavailable sparse-code
exports and4 Windows symlink-privilege cases. Private logs are
`artifacts/shared/ringtone-ial-full-corrected-final-20261006.txt` and
`ringtone-ial-composer-rerun-20261006.txt`.

The earlier IAL focused selection exposed four stale test expectations
(factory read-counter count and resource-error wording); all were corrected
and the eleven affected cases pass separately. Another partial broad run was
stopped when the independent review found the empty-extent bug. Neither is
counted as a complete pass or combined with the final run's result.

A final fresh minimal-observer Windows/WASAPI control verifies actual busy
host drain and physical C cancellation after native completion. Its corrected
test guard checks the original user view stack rather than transient interrupt
dispatch globals. At guest52913/wall41.964s, the original ACK/STOP/RELEASE/cleanup
is idle while SDL is still busy. Physical C then reaches the exact native
`03D5B4C2` observer at guest52976/wall42.069s and retires that owned host channel;
SDL becomes idle, with no additional DSP STOP, native cancellation or audio
error. Source hashes stay unchanged. The preceding harness-predicate exit1 is
retained as a distinct diagnostic result. See the detailed
[host output control](ot715-melody-host-output.md).
