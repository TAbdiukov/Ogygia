# Approved single virtual initial playback reply

The user separately approved one deliberate H16 test value `2` to the initial
playback-control consumer after a fresh native request and first wait are
verified. The active unlocked profile explicitly selects this policy; intrinsic
defaults remain disabled. The supplied material does not recover the physical
DSP response, and this approval authorizes no other reply, samples or engine
execution. Controlled runtime has now consumed its one approved value; the
MCU-authored storage word remains1 and later reply consumers stay diagnostic.

## Observed request and native consumer

**CONFIRMED:** the external ALNL1 image has SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Its native code reads `0x5800041C`, asserts if the initial word is nonzero,
and authors H16 `1` at `0x08188108`. The read at `0x08188112` compares the word
with `2`; equality branches to `0x08188142`. Otherwise the firmware checks a
20-iteration bound, calls its native sleep with argument `2`, increments the
16-bit loop counter and polls again. No instruction or assertion is patched.

The supplied original decompiler C, `sub_1883F0` around lines 420301–420310,
supports that sequence. The separately supplied family `l1audio/dspsyn.c`,
lines 653–663, names the word `DP_WT_CTRL` and has the same request/wait loop.
Family `l1audio_def.h` maps that name through DPRAM2 word `0x20E` to this
address. **STRONG INFERENCE:** this is the initial wavetable playback-control
handshake. These sources do not establish the DSP algorithm, physical timing,
audio samples, interrupt behavior or an authentic response for this image.

**CONFIRMED:** the complete external
`analog-power-to-playback-ack-checkpoint` is paused before the read, at CPU
185,320,692 and device tick 199,635,348. Its diagnostic SHA-256 is
`1b8b2ff4eccc2473e77008b0e848d26c666216f8a9a52409c44767281d3ec4d31`.
The authoritative SHERIF word remains MCU-authored `1` with known mask `FFFF`.
The actual MED task has SP `0x27FA4`, loop counter R5 `1`, kernel clock `855`,
an expired native sleep timer and the captured parent return chain. All 2,228
MCU receive requests remain pending; 6,657 previously approved receive test
words and three native image transfers have occurred. Home and a host-key UI
transition remain unaccepted.

## Narrow candidate contract

`VirtualInitialPlaybackAck` defaults to `enabled=False`. Disabled reads
delegate without provenance callbacks, input credit or a test value. Its
passive observer may record the genuine accepted MCU store while disabled;
recording a store does not authorize or supply an acknowledgment.

The candidate requires the exact unlocked image, live request/wait/sleep/caller
code, current MED task and saved caller frame, first consumed audio queue entry,
pending exact AFE start/configuration history and pending VBI `0838` output.
The source-cold path also requires the actual first native sleep progression:
R5 `1`, a later device tick, kernel clock advanced by exactly `2`, and the
MED timer expired. Other iterations, callers, widths and task states are
diagnostic. The raw arguments `2/0040` are type/sampling-configuration codes in
the family evidence; this candidate does not interpret `0040` as a volume.

The Board must call `observe_native_request` after **every** accepted SHERIF
write. Initialization stores before the first request create no token or input
credit. After the exact initial request is observed, any further write to this
word permanently invalidates the token, including a same-value rewrite. The
captured write ordinal must match while retained in the 64-entry owner history.
If that genuine request ages out, only its already observed token can survive:
the suffix must be full, contain no later write to this word, retain at most
one pending-read record, and have monotonic owner write counts. This relies on
continuous passive observation and does not reconstruct lost history.

`capture_existing_request()` is a separate, explicit disabled-state operation.
It requires the actual retained initial read/request/pending-read sequence and
binds only the exact current poll epoch. **CONFIRMED:** the present paused
checkpoint has already lost those records from its bounded suffix, so this
bootstrap rejects it. It cannot borrow records or a request timestamp from an
older capture. A fresh source-cold observer is needed to establish that causal
token for an actual run; this has not yet been demonstrated by these tests.

If explicitly selected after approval and all guards pass, the owner returns
one test `2` at the exact H16 consumer. It never writes the authoritative MCU
word `1`, advances time, sends an IRQ, acknowledges the AFE/VBI requests,
produces audio samples or executes a DSP algorithm. Later reads remain
diagnostic even if the candidate is disabled after issuing its one input.
Downstream native requirements remain **UNKNOWN** until executed.

## Validation

The focused candidate suite passes **52 checks, zero skips**, with the external
unlocked image and complete playback-poll checkpoint configured. It includes
disabled delegation, one-shot behavior, detached diagnostics, exact task/frame/
code/predecessor guards, native sleep progression, history rollover, later-write
invalidation and the normal earlier initialization store.

The real checkpoint test confirms the native context and rejects its missing
held-request history. Two tests execute the unchanged native consumer using
the real image and RAM/SRAM, with an **explicitly synthetic retained-history
metadata fixture**: retained `1` follows the native wait branch; isolated test
`2` reaches `0x08188142`. They preserve ordinary RAM, SRAM, ROM and authoritative
word `1`. These branch tests do not establish live eligibility or approval.
An independent read-only lifecycle audit found no remaining actionable issue.

Validation command: `python -m pytest -q -p no:faulthandler
tests/test_ot208_virtual_initial_playback_ack.py`, using external
`OT208_UNLOCKED_FIRMWARE` and `OT208_PLAYBACK_ACK_CHECKPOINT` inputs. Firmware,
reference C and runtime captures remain outside the repository.

The intrinsic profile keeps `playback_ack_policy="strict"`. Following separate
user approval, the active unlocked profile explicitly selects
`virtual-initial-ack`, restricted to the unlocked ui-first boot-peer startup
profile. The earlier prepared checkpoint3c65bc3 retained strict selection.
Boot-peer can also run with strict playback. Its audio observers have no
virtual acknowledgement to consume in that configuration.
Four Machine checks and twelve profile checks pass without skips, including
the actual strict native read1 and unchanged rejection of lost held history.
The broader playback/analog/AFE/VBI/guard union passes481 configured checks
without skips in43.66 seconds. Compilation, whitespace and independent review
pass. A fresh headless reset with an input-disabled request observer has
started; its actual request/eligibility outcome is still pending.

Enabled startup also preserves the exact native pre-request H16 read at
`081880E6`, delegating the already authored MCU value without a test value,
token or input credit. Other pre-request consumers and widths remain strict.
The current suite passes60 checks, including unchanged native execution from
that precondition through request1, initial poll1 and the sleep2 callsite.
Its earlier-entry registers/control0 are explicit isolated test fixtures;
this does not claim that the new source-cold run has reached that point.

After the approval and startup-precondition change, the broader playback/
analog/AFE/VBI/guard union passes489 checks without skips in37.01 seconds.
The separate56 device-definition checks pass without skips. Compilation and
whitespace checks pass. These results preserve the distinction between the
actual missing-history rejection and constructed positive branch fixtures.

## Fresh observed request and first-wait proof

**CONFIRMED runtime, 2026-11-03:** a fresh headless reset run with the input
disabled reached the genuine initial request and first subsequent poll. The
complete external capture is
`cold-unlocked-playback-observer-20261103/source-cold-observed-playback-request-checkpoint`,
diagnostic SHA-256
`b239e00d28429feb3a4570ea9d3bafeb8fbbc31de07ebf1787c472baab2f6184`.
The run used the complete source-cold model path, with no hot model upgrades;
the recorded source resolution matches executable source at `3c65bc3`.
This supersedes the earlier statement that fresh observer eligibility is
unvisited. The older checkpoint's lost-history bootstrap rejection still
applies to that older state.

The disabled observer captured the actual store at write ordinal29,962,
device tick199,315,406 and kernel clock853. Its immutable request token records
frame SHA-256
`a68cc4df7552348b7f3bc68fec46b00af7045c2ec92ba008276f6ef30d4843c2`.
At the new pause, CPU185,320,690/device199,635,346, native R5 is1 and kernel
clock855. The MED timer has expired; the authoritative word remains `1/FFFF`.
The original request row has aged out of the full 64-entry SHERIF suffix, but
the continuously observed request token remains valid with no invalidating
write. No test `2` had been supplied at this checkpoint.

`test_ot208_playback_observed_native.py` loads that exact external host token,
ordinary memory, pending AFE/VBI metadata and authoritative SHERIF map. All
**seven checks pass, zero skips**, using `OT208_PLAYBACK_OBSERVED_CHECKPOINT`
and the external unlocked firmware. The unchanged native read with the input
disabled retains1 and enters its wait branch. In an isolated enabled native
test, all guards accept the genuine observed token and its first native sleep;
one test2 reaches `08188142`. This positive eligibility test needs no
synthetic retained-history records. Width, PC, token-clock/count and later-write
negative cases remain diagnostic.

The native tests preserve the captured request token, all prior pending-owner
metadata, RAM/SRAM/ROM and authoritative word1. Only isolated input selection,
one input record and its monotonic current-write accounting advance in the
enabled case. They do not execute a DSP engine, send an IRQ, produce audio or
establish Home. Later playback consumers remain unsupported under this single
reply policy.

## Approved live input and first following image

The same source-cold object retains its genuine token while selecting the
approved policy. Register/CPSR, RAM, clocks, request and earlier-input histories
are checked unchanged before activation. The single test2 is then consumed at
`08188112`, device199,635,347/kernel855. Unchanged firmware enters the equality
branch at CPU185,320,693 and its MED success-state store at185,320,823. No DSP
engine runs; the authoritative word remains1 and all earlier AFE/VBI/analog
requests retain their pending state.

Frame4 arrives at CPU187,456,729 after the native LCD store. Its complete
external `approved-reply-to-frame4-checkpoint` has diagnostic SHA256
`ca916a8b46a97d0839cf3bc08fee6c417e8557f0a3e26b2780dd81b612d0e84a`.
Every pixel equals encoded GIF frame1, raw SHA256
`6924f232084d4f83c6939d921680abcf514b381316f1dbf4d93cc51879d8341c`.
This confirms animation advancement; Home and host-key acceptance remain open.
