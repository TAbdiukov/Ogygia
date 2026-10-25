# Stopped phones and visible errors

Native `POWER_OFF` stops the phone, while the emulator window remains open.
Its status reads **Phone is off — Reset to restart**. Reset, load/save controls
and window close remain available. Waiting does not execute more instructions,
advance device time or transfer host serial bytes into the stopped phone.
Closing this normally stopped phone returns status 0. Native power-off already
stops host audio at both fresh and restored off boundaries. Other successful
stop points and the window's work-budget pause now stop host playback too,
without changing native sound data, settings, clocks or return status.
Backend cleanup failures remain persistent audio advisories.

Execution traps and other runtime, interface or presentation errors leave a
persistent notice in the emulator window and preserve the last native LCD image.
The guest stays paused until a successful Reset or state load, or window close.
Closing after an unrecovered error retains status 1. A failed replacement keeps
the existing phone; an error after adopting a validated replacement reports that
replacement. After a successful state load, the old phone's output is retired;
a rejected load keeps the current output and settings. Cleanup failure while
rebinding still attaches the validated replacement's input and display, then
reports the failure. A failed NVRAM import restores the source phone's mute and
volume lazily after disposing its rejected replacement, without opening audio
or executing guest work. Recoverable rejected user actions remain notices without trapping
the running guest. If no usable host window can be constructed, errors retain
the existing launcher/console reporting path.

The window also observes the original firmware's flagged error-log requests.
Original `B7EB14` with mode `0x80` sets bit 15 of the halfword code, and
`B5CD70` enters `B5CC04` with no payload. At `B5CC04`, original shifts and
conditional branches distinguish that flag from ordinary logging. The notice
shows the actual event and code, for example `Firmware error 0x12:0x3441`.
This is advisory: the native logger and its subsequent handling still execute.
The flag alone does not establish a fatal condition; original initialization
state selects the handling policy. Ordinary unflagged messages stay silent.

This passive observer checks the supported image, immutable backing ownership,
live logger bytes and Thumb/SVC entry. It reads registers and adds no guest
events, values, stop flags or saved fields. Its hooks and bounded records belong
to the window; rebind/close removes them, including during failed input cleanup.
No OT-715 logger or shutdown ABI is reused.

## Validation and limits

Focused **114 passes all 178 selected checks**, with zero failures, errors or
skips: 19 new stopped-window/error cases and 159 retained host, input and power
cases. Original `B7EB14 → B5CD70 → B5CC04` instructions construct both flagged
and ordinary requests; observer hooks preserve full CPU/banked/CP15 state.
An SDL fixture confirms persistent error presentation without a guest stop or
physical contact. Error/recovery cases also cover interfaces, window polling,
trace failure and adopted replacement failures.

The 114-r2 follow-up passes all 14 affected stopped-window checks. It adds a
persistent old-display failure case: Reset already collected by event polling
can still adopt a healthy replacement even if presentation fails repeatedly.
Only the replacement receives guest work. Across the overlapping selections,
all 179 distinct checks pass (20 new and 159 retained); the counts are not added.

The power case executes the original normal caller's `B39E2E` call and complete
`B42790` prepare/poll/off leaf, then waits in the host window with equal CPU,
work, NOR and power state. Preceding cleanup is a declared fixture prerequisite.
This proves the native off boundary and host retention; it does not prove that
a physical key completes all normal cleanup, NOR flush or shutdown from Home.
The physical End/Deny route is a separate bounded check. Native 262 holds only
that public contact, and original duration 80/unit 3 books a 174-frame timer.
The firmware delivers `1681` at opportunity 5612 and enters Home's `D924F4`
handler at 5625. It requests native media closure, but does not reach `E12260`
or `POWER_OFF` within 10,000 ordinary opportunities. The clean budget result
has no errors; both saved archives pass CRC, all 78 blob hashes, full CPU and
saved-work checks. The no-input 270 continuation adds 6000 ordinary opportunities, with no errors
and no power request or off boundary. The media object remains in native state 5.
Its two archives also pass all 78 blob hashes, CPU and saved-work checks.
This preserves a native media-cleanup blocker rather than simulating a callback;
no timer, contact mapping or shutdown flag is manufactured.
The closed 262 proof is
`artifacts/devices/alcatel-ot756/hle-investigation/native262-semantic-audit/closed-physical-long-hold-proof.json`,
SHA-256 `d8a98350e98253ebc2de35486a459844450152720c35f09582d27142977e6bac`.
The corresponding 270 proof is
`artifacts/devices/alcatel-ot756/hle-investigation/native270-semantic-audit/closed-no-input-media-stop-proof.json`,
SHA-256 `6a8964c29277107a1b62ee0555e988140868467c9e37f1f74fb1ea94f56c8b53`.

Ignored evidence paths:

- `artifacts/shared/ot756-port/focused-114-stopped-window-errors-20261025.json`, report
  SHA-256 `c958eaf3e63563a165b94c0a513995719258a25f0996cc42350235bfecf6d0b7`.
- `artifacts/devices/alcatel-ot756/hle-investigation/native-window-errors-2026-10-25/original-error-log-request-proof.json`,
  SHA-256 `df13da48bd8a3d90458567e67cc11edd2243a3c86a94e9ca58fec79f6b469965`.

The Sound batch's focused 118 also passes all 57 selected CLI, stopped-window
and error-window checks, including 11 added audio option/lifecycle/notice cases.
The initial whole Sound batch preserved 28 separate state/catalog fixture failures;
affected follow-ups close those failures with 120's 173 selected passes. The
new host cases also pass there. Focused 121 passes all 16 stopped-window cases
and two metadata checks, including stopping prior asynchronous audio after an
emulation error while preserving that original error if output cleanup fails.
Audio notices remain advisory, with native firmware error notices taking priority.
Focused **122 passes all 63 selected checks**, with zero failures, errors or
skips: 24 stopped-window cases, 10 native-error/window cases, 28 Sound cases and
one retained SDL rebind case. The new checks cover budget/stop-point pauses,
nonraising backend errors, accepted/rejected loads, cleanup failures and an
actual forced NOR `_persist` failure. Source CPU, NOR and work remain equal
across that failed import, and source settings return without host output.
The source tree stays unchanged during the run. Its report is
`artifacts/shared/ot756-port/focused-122-audio-lifecycle-20261026.json`, SHA-256
`b5d1da1f549b69f0575585f31cf8574ee2791941302f30c33eb433ec703c8b22`.

A separate physical long-End route from accepted Settings 266 was tested in
native 272. Its original 174-frame timer delivers `1681` at opportunity 5583;
the firmware returns to Home 28. The clean 10,000-opportunity budget still has
no power request or off boundary. Both saved archive containers pass CRC,
all 92 saved blob hashes, full CPU and saved-work checks. This result is
preserved in
`artifacts/devices/alcatel-ot756/hle-investigation/native272-semantic-audit/closed-settings-long-key-proof.json`,
SHA-256 `71d8ee7ed585b856e6c13ce21d96d13f430c0ff9dc261028c0c2673ef2a841a9`.
The native normal-off endpoint and host retention are supported; ordinary
physical shutdown from Home/Settings remains unaccepted by these probes.

Full regression is deferred for this milestone. See [host controls](host-window.md)
and the preserved [normal shutdown scope](virtual-time.md) for related evidence.
