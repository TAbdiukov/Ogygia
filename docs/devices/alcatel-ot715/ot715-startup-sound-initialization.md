# OT-715 intermittent startup sound initialization

The October 6 fresh-reset investigation reproduced the reported silent startup
with an isolated copy of the installed NOR deltas. The first sound initialization
and native file reads succeeded. An old action-countdown interrupt then dispatched
a replacement action before its native callback was registered. The firmware
legitimately returned from the empty callback and never resumed the audio driver.

Evidence uses KK188451 image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`
and source `07989bb` before the correction. ROM file offsets are native PC minus
`03A00000`; copied-code offsets are `00507188 + PC`. Register accesses, queue
operations and callback branches below are **CONFIRMED** from original bytes and
passive execution observations. The hardware acknowledgement inference is stated
separately.

## Reproduction and the first successful operations

The affected route was an uninterrupted cold reset, inserted local SIM, elapsed
pacing and the normal GUI/audio path, without keypad input. Each copied-NOR trial
started from the same separately copied deltas. Fresh empty-NOR resets and some
copied-NOR resets produced sound; other copied-NOR resets were silent. Ordinary
CLI runs without the detailed observers also reproduced silence, so the symptom
was not an observer-only result.

In both outcomes the native kick `03C25356 -> 03C254EC -> 03C02D26` ran.
`1922` was queued and consumed, its selector callback completed, and the native
`1916` handler restored event set `1005`. The sound consumer and three file reads
ran. The original setup packet `013A,0437,0001,1CBA,0000,04F5,1458,0000,00FF`
completed. Silent runs had no subsequent CONTROL or DATA transactions, no
generated PCM, and no opened host audio backend. This is earlier than mixing or
host output and differs from historical event-set-`1004` investigations.

## Original producer, cancellation and premature consumer

1. An action-six callback enters `03CD8CD8` in driver state one. Original
   `03CD8D24` changes `03098715` to state two. `03CD8530` queues action six for
   frame+3 through `03CDB0DC -> copied 16828 -> 81FC`; `03CD8558` sets its
   armed flag at `03093DA4`. These flag stores occur before hardware programming
   in the failed captures, ruling out a callback preceding the armed store.
2. The native frame worker `8716` programs low/high halfwords at
   `06006014/06006018` through `877A/877C`. A head record in `03084E00` has
   twelve-byte stride; `03085040` holds its index. The normal programmer
   predecrements the head's remaining delay and clears the dirty flags.
3. The RF worker subsequently calls `03CC05E4` through original dispatcher
   `03CB5156`, return `03CB515B`. `03CC069E` reads mode byte `03093997`, zero
   in these runs, and `03CC06A0` calls `03CB4230`.
   `03CB4296 -> 03CC0F1C(0,FF,1)` records cancellation, and
   `03CB429A -> 03CDB0EC -> copied 168B6 -> 8596` removes the action queue.
   This is native cancellation, not emulator removal of an audio request.
4. The same `03CC05E4` body queues replacement action zero for current frame+3
   at `03CC0748/03CC0750`, then continues unrelated native work. Only later
   does `03CC08AC` select `03CC039B`, with `03CC0960` publishing that callback
   at `03093968`.
5. The previous device policy preserved an unread action-six bit-two cause
   across the replacement head's high-halfword commit. Source-zero status
   `63F8` therefore delivered the old expiry after `8716` programmed action
   zero and cleared the dirty flags. Collector `8622` uses those flags to
   recognize an expired current head and forces its remaining delay to zero.
   It has no old action ID attached to the hardware cause. Consequently it
   collected action zero before action zero's own deadline.
6. The original `CA2C/CB74` dispatcher selects outer callback `03CB432F` for
   action zero. At `03CB435A`, this wrapper loads `u32(03093968)`;
   `03CB435C/03CB435E` returns if it is zero. Otherwise `03CB4360` calls it
   through the original interworking helper. `03CC039A` subsequently schedules
   action one; that route rearms audio action six, allowing the state-two
   continuation at `03CD8D60` to publish CONTROL and begin DATA delivery.

The old cause dispatched the new head two native frames before its requested
deadline in both deep trials two and three: `224 -> 222` and `246 -> 244`
respectively. Whether the late callback store had executed depended on elapsed
host batching and interrupt ordering. A second good/bad pair captured the
decisive pointer itself:

| Trial | Action-zero dispatch, board phase | `u32(03093968)` | Native result |
| --- | ---: | --- | --- |
| Deep driver 5, audible | 4920 | `03CC039B` | Action one, audio action six, CONTROL/DATA and 67294 startup PCM samples. |
| Deep driver 6, silent | 5136 | `00000000` | Wrapper returns; no action-one restart, CONTROL/DATA or PCM. |

These phase numbers describe the respective recorded trials. They are not
physical cycles, frequency measurements or fixed milestone deadlines. Later
registration cannot recover an action whose native queue record was already
consumed. No evidence of a host mixer failure or corrupt melody payload was
found on this path.

## Device-local correction and evidence boundary

**STRONG runtime inference:** committing the current action countdown replaces
its old unread expiry cause, as the already-supported empty-queue disable does.
`FrameTimer.write` now clears only `action_pending` and resynchronizes its IRQ
line after a valid low/high action-countdown commit. Low writes alone and
malformed high writes do not acknowledge anything. Status already returned to
the native handler remains in its guest snapshot. Frame, command, response and
software-timer causes remain independent.

The queue implementation supports this boundary: first-head insertion and new
head insertion set the programmer's dirty flag (`82A2`, `8372`); ordinary
later-node insertion does not. Head removal (`8450`) and whole-queue removal
mark the head for replacement. Thus a committed new countdown belongs to the
current native head, rather than retaining a notification for a removed head.
The exact chip's electrical acknowledgement mechanism remains **UNKNOWN**.

The change does not alter the provisional N+1 frame-countdown interpretation,
clock rates, DSP completion latency, guest branches, callback addresses,
readiness flags, sound initialization requests or startup score. It introduces
no universal DSP success or forced action restart. Native callback publication,
deadline expiry and audio continuation must succeed themselves. LG W5200 does
not use this OT-local frame device.

The corrected second causal reset retained the full original path: cancellation
at phase 5312/native action frame 664 queued action zero for frame 667.
`03CC0960` published `03CC039B` at phase 5320/frame 665. The outer wrapper
consumed that registered callback at phase 5344/frame 668, after the requested
deadline; action one and audio action six then resumed. The state-two CONTROL
branch ran at phase 5407/frame 675 and generated 67294 startup PCM samples,
submitted through the actual host audio backend. This establishes the repaired
producer/consumer ordering; it is not an estimate of handset clock frequency.

No save-state fields or archive version change. The unread cause and partial
low latch already belong to the device state. A state captured after the old
premature native dispatch cannot recreate its consumed queue record; reset the
phone to exercise corrected initialization rather than resuming that failure.

## Evidence and validation

Ignored captures are under
`artifacts/devices/alcatel-ot715/startup-audio-init-20261006/`:

- `quiet/saved-1/`: ordinary uninstrumented CLI silent reset.
- `repro/copied-nor-window-2/`: current complete silent checkpoint and native
  state, with the first initialization/file-read path observed.
- `action-trial-1/actions.json`: old action-six expiry followed by replacement
  head-zero programming and premature collection.
- `repro/copied-nor-deep-driver-{2,3,5,6}-driver.json`: controlled causal
  timelines and good/bad callback pointer comparison.
- `repro/after-causal-order.json`: corrected callback publication, actual native
  action frame, deadline and subsequent CONTROL branch.
- `native/native-action6-cancellation-evidence.json`: compact extracted
  producer/consumer addresses, timing relationships and callback values.

Final correction validation on October 6:

- Ten quiet fresh-process resets passed: six copied-NOR and two fresh-NOR with
  SIM, plus one of each without SIM. Two separate causal resets also passed.
  No native PC probes or boot-measurement observer ran in the quiet cohort.
  SDL dummy video exercised the normal GUI path with actual WASAPI audio.
  All twelve produced unchanged 67294-frame startup PCM, eight native DATA
  transfers, one ACK/STOP/RELEASE/cleanup and 181 nonzero host mixer blocks,
  without host audio errors. Source/helper fingerprints remained unchanged.
- Timer, original queue operations, service snapshots, save states, DSP sound
  lifecycles and shared audio selection: **833 passed in 484.53 seconds**.
  A final mixed-cause disable fixture coverage improvement was separately
  checked: **22 passed**. The original cancel/rearm test runs both Python and
  native hooks; restoring only obsolete pending behaviour makes both fail.
- The separate IRQ/NOR/game-input selection recorded **301 passed, four
  failures**. These were an isolated IRQ fixture's missing host mixer service
  from the preceding audio change, not a timer failure. Repairing that fixture
  preserved real CPU/controller arbitration; its targeted rerun was **four
  passed**. This is not described as one all-green broader run.
- Restored current-version Home reached native Killer Expo state40,
  initializer `03EEC6D8`, update/render execution and physical digit6 action15
  at `03EE519A`. Compared with a no-key clone, the original handler moved
  `(0,-2)`; controls and protected NOR remained unchanged. This is a restored
  Home regression, not a new fresh-reset game milestone. A separate cold NOR
  reader reached Home but exceeded its 120-second observational cap before
  Language; a complete write/restart persistence cycle was not revalidated.
- Debug and Release built, passed staged and installed runtime self-tests and
  were installed by the normal merge workflow. Each installed package's fresh
  startup produced unchanged default-gain WAV SHA256
  `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`
  and native cleanup. Both devices' packaged GUI construction smokes passed.

Private validation reports are in the reproduction directory above and
`artifacts/shared/startup-audio-init-20261006/`. Actual-WASAPI recordings use
diagnostic gain 0.03, so their common WAV hash is instead
`b75a80ef27e64c743a305b24f4ac8b124e39d9bb48feb2139e3aa4e2fa34435e`.
Whole-trial host times include loading, extended execution and captures under
concurrent build/test load; they establish no startup performance change.
The full repository suite was not rerun. Pre-fix successes remain reproduction
controls rather than validation of the correction.
