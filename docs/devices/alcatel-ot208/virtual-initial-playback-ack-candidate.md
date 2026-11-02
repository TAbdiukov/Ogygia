# Approved single virtual initial playback reply

The user separately approved one deliberate H16 test value `2` to the initial
playback-control consumer after a fresh native request and first wait are
verified. The active unlocked profile explicitly selects this policy; intrinsic
defaults remain disabled. The supplied material does not recover the physical
DSP response, and this approval authorizes no other reply, samples or engine
execution. Active firmware execution has not received the value yet.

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
