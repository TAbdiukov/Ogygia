# Native Games audio investigation, 2026-10-07

**Update, 7 October 2026:** this is the pre-implementation investigation at the
revision recorded below. Its diagnostic declines, strict traps and missing codec
proof are historical observations. Subsequent [codec proof](ot715-vox-codec.md)
and [native VOX playback](ot715-vox-playback.md) establish supported Games/A3
decoding, original transport/EOF/cancellation and retained-state replay.

**VERIFIED OBSERVATION:** the two native games, **Killer Expo** and **Run Run
Run**, request effects from a separate bank of eighteen `.VOX` files. The
tested effects do not use the startup SEQ instrument. The recorded baseline's
default sound policy declined their format2 requests before resource parsing or DSP
ownership. With diagnostic declines disabled, the native service opens the
file and reads `.VOX`, then stops at the unresolved VOX-specific factory170C
read. Neither tested path reaches game PCM or a host submission.

**VERIFIED OBSERVATION:** a declined first sound leaves the original game's
admission byte cleared. A later Run Run Run explosion reaches its sound
wrapper but cannot publish another request. This is a second, upstream
boundary; it is not evidence that a synthesizer or host mixer failed.

**UNRESOLVED / INSUFFICIENT EVIDENCE:** all eighteen encoded effects are
recoverable and their transport framing is understood, but their fourteen-byte
frame bodies, codec state, sample clock and original DSP decode are not
identified. No production playback, factory defaults, acknowledgements,
timers, resources or instrument substitutions were added in this investigation.

The complete supporting audits are [resource references and inventory](ot715-game-audio-resources.md),
[DSP and codec dependencies](ot715-game-audio-instruments.md), and
[pre-implementation startup and regression validation](ot715-game-audio-validation.md).
Those reports distinguish rechecked older findings from new evidence. In
particular, the existing VOX framing notes remain relevant; the newly followed
Games A6 bank and native game-to-request traces establish their relevance here.

## Environment and initialization provenance

**VERIFIED OBSERVATION:** all native trials used source revision
`c777d5893ca9f3b6760eea411bba70f754b69c0e` plus the read-only diagnostic scripts
in this change. No production runtime source changed. CPython3.14.7 ran without
`-O`, with Unicorn2.1.4 and the repository's native helper, SHA256
`483cc629ea5d2da074bf4a2502d0a8944a79069d3c3157f4dda95609be6114f0`.
This is source execution, not a newly built Debug/Release package.

The external raw image is
`dist/w5200emu-release/___103_KK188451 (BF51G-1CALCN1).dat`, 6,291,456 bytes,
SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
It remains external and unchanged. Physical addresses below subtract
`03A00000` to obtain raw offsets.

The profile enables guarded factory compatibility, automatic native power-on,
offline DSP compatibility and a local test SIM. `sound_diagnostics=true` is
the baseline's default; the strict sound trials explicitly select false. This
does not disable the separate factory/DSP compatibility profile.
Timing is deterministic, with `quantum=1000`, `cpu_work_scale="1/2"`,
`cpu_slice_divisor=1`, `ticks_per_quantum=1`, `frame_interval=32`,
`free_counter_ratio="6144/325"`, `timer0_board_clock=true`,
`nor_deadline_clock=false`, `native_poll_cache=true`, and the existing native
IRQ/read/store acceleration. Modeled seconds are phase ticks times `3/5200`;
this establishes no physical ARM/DSP frequency.

Host audio is enabled, unmuted, gain0.25, 22,050Hz signed16 mono, with headless
WAV capture and playback disabled. There are no host output errors. Startup
submits 67,294 nonzero-containing PCM frames; every tested game event adds
zero frames and zero submissions. A physical output device and audibility
are **UNKNOWN / not tested** in these captures. The game failure is already
located upstream of PCM. Dummy SDL drivers belong to the diagnostic runner.

Primary `killer-final-fresh`, `runner-final-fresh`, `killer-strict-fresh` and
`runner-strict-fresh` trials each begin at original PC/time/quanta zero with
fresh isolated NOR. Only physical keypad contacts navigate or change gameplay.
The final default trials observe the game sound loader at phase3729, before
startup EOF at3987, before native Home and before opening Games. All eighteen
source IDs are resolved at boot; the game state/input still initializes through
its later native launcher/introduction. This ordering was not inferred from
a checkpoint.

Each fresh run saves `post-startup-carousel.ppst`, `native-launcher.ppst` and
`native-gameplay.ppst` after those respective native transitions. The game
archive precedes the candidate inputs and retains sound enabled/admission1,
resolved resources, completed startup DSP cleanup and the original selected
engine. Checkpoint continuations only test subsequent behavior. Their origin
path/hash, CPU/RAM/NOR identity and full profile are recorded in `origin.json`.
The uninterrupted fresh trials provide the initialization proof.

## Physical reproduction and event evidence

**VERIFIED OBSERVATION:** from original Home, physical **OK → Down×5 → OK**
opens Games. The runner waits for a committed animated splash, then **OK**
opens Killer Expo's landscape launcher. **Left → OK → OK** selects New game,
enters its introduction and starts a round. For Run Run Run, insert **Down**
in the launcher before Left. Engine byte `030DA064` is0/1 respectively;
framework state40 alone cannot identify a game.

These are phone digits, independent of host numpad arrangement. A contact is
held until the original translator consumes it, then released; the runner
waits for native release and, during tested gameplay, another250 modeled
ticks. The extra dwell attributes the queued game handler to its triggering
input: the translator can return before game dispatch. Exact press/release
times are in `report.json/contacts`, not reconstructed from host elapsed time.

| Fresh default case | Native event / PC / LR | Modeled phase | Request evidence | Result |
| --- | --- | ---: | --- | --- |
| Killer: digit6 after round start | `03EE519A`, LR`03EEC6FB`, action15 | 13456 | Movement branch; no sound-wrapper call | No native audio request in this bounded action |
| Killer: then digit5 | Input action14; projectile`03EE5110`; wrapper`03EE875C`, LR`03EE52A7` | 13662 | R0=7, R1=5; slot7/source`90A6A60E`, `shoot_1.vox` | Default format2 decline at13664 |
| Killer: then digit2 | Input action11 at`03EE519A` | 13926 | Movement; admission already0 | No new sound request observed |
| Killer: then digit5 | Input action14 at`03EE519A` | 14192 | Existing fire/game state; no second wrapper call | No new request; not classified as another DSP failure |
| Runner: digit8, digit8 | `03EEE620`, LR`03EEC705`, action17 | 13620,13885 | Facing/movement branches | No unconditional sound request |
| Runner: then digit5 | Input action14 at14159; jump search`03EEE9F2`; transition`03EEE576` tries3 then4; call`03EEE5DE` | 14300 | Wrapper LR`03EEE5E3`, R0=8,R1=5; source`90A6A60F`, `shoot_2.vox` | Default format2 decline at14302 |
| Runner: then digit8,digit5 | Input action14 at14711; actor explosion branch`03EEE9A4` | 14852 | Wrapper LR`03EEE9A9`, R0=2,R1=5; source`90A6A607`, `explode_1.vox`; admission0 | Wrapper returns before event publication |

The final Killer dwell ends at18434 and Runner at18922. Both remain native
gameplay with protected NOR unchanged. The names “jump” and “explosion” refer
to observed native state/actor branches; filenames alone did not establish
their triggers. The tested Runner states and player bytes are retained in
every probe record.

**VERIFIED OBSERVATION:** the first admitted game effect clears byte
`030DA110` from1 to0 before publishing event90 through `03EF034C`. Both games
then converge at sound request dispatcher`03D1920A`, stream descriptor
builder`03D199DC`, and API`03C0592E`, LR`03D19AA5`. The descriptors are:

```text
Killer shoot_1: 0e a6 a6 90 01 02 00 01 ff ff 01 00
Runner shoot_2: 0f a6 a6 90 01 02 00 01 ff ff 01 00
```

Source kind1 means encoded file; format2 means VOX. The retained caller
argument is5. No SEQ channel/program/family/variant is selected in these
transactions. At that baseline, `SoundDiagnostics.stream` selected original native error
`03C05952`, status`10003C00`, before event1905 allocation. Its A3-only metadata
helper logs the A6 source as unresolved; the independent linked-bank audit
proves that this is a diagnostic limitation, not an absent file.

The observer at`03C05934` can see CPU PC already changed to`03C05952` because
the existing sound-policy hook runs first. Records retain both
`observer_address` and actual CPU PC. The earlier API entry and original
decline log establish the descriptor and native error decision.

## Where each path stops

**VERIFIED OBSERVATION:** stage statuses below describe actual execution;
static recoverability is a separate column of evidence in the resource audit.
“NOT REACHED” does not mean that a downstream stage is absent from firmware.

| Stage | Default first Killer/Runner effect | Strict first effect | Later Runner explosion |
| --- | --- | --- | --- |
| Native game input/state and sound decision | OBSERVED | OBSERVED | OBSERVED actor branch |
| Wrapper eligibility | OBSERVED: enabled1, admission1 | OBSERVED | FAILED HERE: admission0 |
| Game event90 publication and sound entity dispatch | OBSERVED | OBSERVED | NOT REACHED |
| Source selection / resolved ID | OBSERVED A60E/A60F | OBSERVED | OBSERVED selected A607 in wrapper |
| Native stream API | FAILED HERE: explicit format2 decline | OBSERVED | NOT REACHED |
| File open | NOT REACHED for this request | OBSERVED, status0 | NOT REACHED |
| Four-byte header read / format selection | NOT REACHED | OBSERVED, status0, `.VOX` | NOT REACHED |
| VOX factory170C routing / parser completion | NOT REACHED | FAILED HERE: unresolved bits4/5 caller | NOT REACHED |
| Body read / ring staging | NOT REACHED | NOT REACHED | NOT REACHED |
| Game DSP setup / START / DATA | NOT REACHED | NOT REACHED | NOT REACHED |
| Codec / sample generation | NOT REACHED; implementation UNKNOWN | NOT REACHED; implementation UNKNOWN | NOT REACHED |
| Game PCM / host submission | NOT REACHED, zero incremental frames/submissions | NOT REACHED, zero incremental frames/submissions | NOT REACHED |
| Game EOF / deadline / B7 completion | NOT REACHED / UNKNOWN contract | NOT REACHED / UNKNOWN contract | NOT REACHED |
| Physical host audibility | UNKNOWN | UNKNOWN | UNKNOWN |

Strict Killer fire executes at13809. Native open at`03C03F9C` succeeds at13813;
the original `03C1510A` read requests four bytes and returns status0/count4
at`03C03FAC`, with `2e564f58`. The next native factory getter stops at
`03C215BC`, LR`03C0418F`, R0=4,R1=`170C`: the existing guard supports the
proved SEQ caller, not this distinct VOX bits4/5 extraction. The strict trial
is an **expected diagnostic failure**, not a passing complete-game test.
Strict Runner publishes its slot8 request at14452, enters the stream API at
14454, opens and reads `.VOX` at14457, then stops at the same PC/LR and getter
arguments. Both strict pre-effect archives repeat these exact transitions in
separate continuations, whose failed input cases retain zero PCM deltas and
the final error context.

| Blocker | Last successful transition | First unmet transition | Confidence / role |
| --- | --- | --- | --- |
| Default VOX admission | Native game/event/sound descriptor | Supported format2 API admission | VERIFIED OBSERVATION; immediate default blocker |
| Strict VOX factory flags | Native open and `.VOX` header read | Original170C VOX bits4/5 read | VERIFIED OBSERVATION; immediate strict blocker; no recovered default |
| Later game requests | Native actor selects a sound slot | Wrapper admission0→publication | VERIFIED OBSERVATION; subsequent upstream blocker |
| Stream1 transport guards | Original scanner/packer available statically | A live VOX setup, stream1 packets and original ownership/completion proof | UNRESOLVED; downstream requirement |
| Codec/PCM | Encoded frames recoverable | Identify/decode opaque bodies with proved state/rate | UNRESOLVED; downstream requirement |

**STRONG DEDUCTION:** `030DA110` is an outstanding-work/admission flag, not a
host mute/gain control. The wrapper separately retains its caller argument.
Read-only hooks at`03EF0D34/0CE2/0D04/0D10/0CA4/0CC0` observe real responses
during earlier navigation, but none runs after the tested VOX decline before
the final dwell. The native response branches and exact rearm statuses are
tested separately in the resource audit. The lack of rearm plus the later
observed gate0 explains the rejected Runner explosion. It does not authorize
resetting the flag, manufacturing a response or assuming every failure has
the same callback contract.

## Startup versus Games

**VERIFIED OBSERVATION:** current strict startup still traverses the original
resource, packet, EOF and delayed completion paths. The independent control
records sixteen notes, eight DATA packets, 67,294 PCM frames, B7 at9277,
original STOP/RELEASE/cleanup and native Home. Trace-on/off controls have
identical guest state and PCM. The family1/variant0 renderer remains
provisional; existing separate approximate ringtone programs are not original
Games instruments.

| Contract | Startup, newly revalidated | Games VOX, actual or explicitly static |
| --- | --- | --- |
| Service | Native generic sound entity/file API | Actual event90 converges on same sound dispatcher/API |
| File bank/source | A3,`90A3A307`, physical`03AFB880` | A6, game slots, A60E/A60F observed |
| Parser | `03C03F70..03C041A8`, SEQ branch/type1,100 bytes | Same entry; different format2/four-byte header branch, strict routing trap |
| Native mode / stream | SEQ mode11 / stream2 | VOX mode12 / stream1: verified native static selection; live setup NOT REACHED |
| Producer | Original SEQ scanner/staging | Native framed scanner`03CD8F32` and producer`03CD8A86..03CD8B12`, statically followed |
| `0437`,`04F5` | Actual startup setup; `04F5` carries5208 timebase | No game instance observed; do not copy startup timebase/config |
| `0225` | Actual START3, STOP2 | Original stream control code exists; live game values/ownership NOT REACHED |
| `093C` | Eight packets, seven sequence halfwords each;12 final padding bytes excluded | Static `0990→093C` conversion copies9 halfwords, preserving7 opaque body words and flag; live DATA NOT REACHED |
| EOF | Native transport EOF plus decoded musical terminator/deadline | Native framed extent recoverable; no SEQ musical EOF or proved codec deadline |
| Request ID / `02B7` | Actual request0, retained musical deadline, original response/IRQ/ack | No game DSP request/response observed; lifecycle guards require new evidence |
| Instruments | Program8/family1/variant0, explicit provisional modal renderer | No SEQ instrument request; VOX encoded-frame decoder is the unresolved dependency |
| Save/load | Existing pending/deadline/suffix cases rerun | Pre-effect full states restore deterministically; in-flight VOX codec/transport restoration not implemented or claimed |

**UNRESOLVED / INSUFFICIENT EVIDENCE:** no new SEQ opcode was encountered in
the eighteen game resources. Their opaque body words must not be interpreted
as notes or silently skipped. This audit does not exclude an indirect,
downloaded or unaudited alternative Games path; it reports all practical
direct references and marks five loaded slots without a direct immediate-slot
caller in the bounded code range.

## Firmware sufficiency verdict

These verdicts concern the supplied image and current hardware model together,
not the historical handset's capabilities.

| Dimension | Verdict | Evidence/confidence |
| --- | --- | --- |
| Locate game audio | Yes, all 18 native loaded entries | VERIFIED OBSERVATION: loader→A0 catalogue→A6 linked bank |
| Read resources | Yes offline; native header open/read proved for tested strict paths | VERIFIED OBSERVATION; native body staging still blocked |
| Recover game events | Tested triggers and68 direct slot calls recoverable | VERIFIED OBSERVATION; exhaustive dynamic event coverage unproved |
| Instrument dependencies | No SEQ family/variant here; VOX codec unidentified | VERIFIED OBSERVATION of framing; dependency UNRESOLVED |
| Pitch | No decoded note/pitch fields | UNRESOLVED for encoded acoustic content; not evidence of absent pitch |
| Timing | Frame order/count and native event phases known; codec frame duration/rate unknown | VERIFIED structure; original timing UNRESOLVED |
| Dynamics | Caller argument/flags retained; decoded gain behavior unknown | VERIFIED values; acoustic dynamics UNRESOLVED |
| Polyphony | Native admission serializes tested requests | STRONG DEDUCTION; DSP mixing/voice arbitration UNRESOLVED |
| Original synthesis / decoding | Not recovered | UNRESOLVED: VOX decoder/state/tables not identified |
| Native DSP execution | No instruction interpreter or verified codec dispatch | VERIFIED current boundary; ISA/ROM ownership UNRESOLVED |
| Approximate game audio from native data | Not yet justified | UNRESOLVED until codec/packing/rate are independently identified |
| Faithful original game audio | Not established | UNRESOLVED: original PCM/clock/codec and calibration/control proof missing |

**WORKING HYPOTHESIS:** a112-bit frame body is compatible with a GSM-HR lead.
The DSP audit compares primary reference tables and instruction-layout leads,
records negative results with their exact scope, and identifies a separate
optional patch upload bank. Width, filename/header strings and failed byte
matches do not identify the codec, DSP ISA, instrument tables, absent sample
banks or mandatory internal-ROM dependencies. No substitute renderer follows
from these observations.

## Proposed next steps, separate from implemented diagnostics

No functional fix is claimed. The smallest discriminating experiments are:

1. **VOX routing:** observe the original170C value/return at`03C215BC`,
   LR`03C0418F`, and extracted bits4/5 at`03C04180..03C041A8` on a matching
   physical phone or recover their original factory record. Compare with the
   proved SEQ bits6/7 caller. A recovered value would justify only the VOX
   factory getter, not stream completion or PCM. A guessed byte would not.
2. **Actual codec:** identify the native DSP command3C/stream1 dispatch and its
   algorithm/state, or use an independent original Alcatel converter with a
   known input and compare output across several A6 payloads. One proved frame
   mapping plus state/rate would distinguish the GSM-HR lead from another
   compressed format. A14-byte width or plausible listening result alone
   would not. Follow upload/ROM references rather than infer code absence from
   the bounded pattern search.
3. **Game error/rearm:** observe original stream API return`03D19AA6`, sound
   arbitration return and any response at`03EF0D34`, retaining packet class and
   status. This distinguishes no callback from a callback whose native status
   intentionally leaves admission0. The current traced default reaches the
   former bounded observation; error policy changes require the original
   response contract, not a forced flag or successful completion.
4. **After routing and codec proof:** retain the original VOX body read,
   mode12 setup, stream1 packet counts/IDs, unread-response/active-transport
   guards, true EOF and native B5/B7/STOP/RELEASE. Then capture actual PCM and
   test mute/output independence and in-flight save/resume. Before/after
   success must be native VOX frames→proved decoder PCM with original
   completion, not merely an audible host clip.

## Diagnostic tools, artifacts and current checks

`scripts/trace_ot715_game_audio.py` is an opt-in standalone observer, absent
from ordinary startup. It records original PC/LR/registers, task, modeled
time, input phase, sound/entity state, game slots/player/admission bytes,
descriptor bytes, narrowly bound native file reads, raw DSP snapshots and
host frame/submission counts. `--no-probe` installs none of its extra hooks.
Unknown code/state and evidence budget exhaustion stop diagnosis explicitly.
It never supplies device data/status, patches memory/code, changes guest
timers, adds responses or bases sound timing on host time.

`scripts/inspect_ot715_game_audio.py` follows the original loader/calls and
linked catalogue/bank, validates all extents and framing, reports explicit
unknowns and optionally extracts original files privately with exclusive
creation. `scripts/inspect_ot715_dsp_dependencies.py` reports native parser/
packet instructions, DSP-looking registered and optional-download regions,
tuning/reference-table and ISA-layout leads without executing reference C.

Reproduction from the repository root:

```powershell
$env:OT715_FIRMWARE='C:\Projects\w5200emu\dist\w5200emu-release\___103_KK188451 (BF51G-1CALCN1).dat'
$env:W5200_FIRMWARE='C:\Users\Movies\Downloads\W5200P16_7_V309_040827.bif'
.\.venv\Scripts\python.exe -X utf8 scripts/trace_ot715_game_audio.py --firmware $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/game-audio-rerun/killer --game killer --dwell-ticks 4000
.\.venv\Scripts\python.exe -X utf8 scripts/trace_ot715_game_audio.py --firmware $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/game-audio-rerun/runner --game runner --keys 8,8,5,8,5 --dwell-ticks 4000
# Same routes with --no-sound-diagnostics reproduce the explicit strict blocker.
# Use a fresh output directory each time; --checkpoint is only an iteration aid.
```

The primary private captures are under
`artifacts/devices/alcatel-ot715/game-audio-20261007/`: the four fresh trial
directories named above contain `origin.json`, `cases.json`,
`game-audio-events.json`, `evidence.json`, `report.json`, `trace.jsonl`, LCD
PNGs, isolated NOR, WAV and checkpoint archives. Failed strict runs preserve
`failure-low.bin`/`failure-ram.bin`; they are never committed. Default runs
also retain `sound-errors.jsonl`. The static metadata inventory is in
`game-audio-static-20261007/inventory.json`; DSP dependencies and validation
artifacts have their exact commands/locations in the supporting audits.
The native traces and all extracted/reference inputs remain ignored.

**VERIFIED OBSERVATION:** paired `killer-events-on/off` continuations load the
same fresh pre-effect archive and perform identical contacts/dwells to18434.
Initial and final CPU/RAM/NOR/IRQ/timer/guest identities, contact phases and
sound/DSP output are identical with the extra probe enabled/disabled. Startup
has a separate fresh trace-on/off equality control. These are deterministic
invariance checks, not host performance or elapsed-clock measurements.

The [validation audit](ot715-game-audio-validation.md) records actual new
commands, results, firmware environment and test scope. The resource/codec
audits record their new tests. Firmware-backed checks use external images;
skips are never counted as passes. Existing packing, tuning, timing, dynamics,
polyphony, strict rejection, PCM/mute/failure, delayed IRQ/response, reset,
pending save/resume and LG isolation suites were rerun without weakening
expectations. No full repository suite or new packaged build is claimed for
this diagnostics/documentation change.

The final selection ran all four new tool/gate/probe test files with both
external firmware variables set: **87 passed, zero failures/skips**, in8.08s,
recorded in `game-audio-20261007/final-tools.xml`. Together with the447-case
core and1,780-case broader selections, XML identity deduplication gives
**2,314 distinct passing tests**, zero failures/errors/skips; six probe cases
occur in both the baseline audit and final tools rerun. The deduplication
report is `game-audio-20261007/final-validation-summary.json`. Expected strict
runtime exits1 above remain reported blockers, not passing playback tests.
