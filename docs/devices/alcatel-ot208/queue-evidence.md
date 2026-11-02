# Native MMI queue evidence

The queue observer records executed firmware operations. It does not implement
Nucleus, supply a message, return a status, change a task or write guest memory.
A matched native transfer is separate from a GUI key event and a visible frame
transition. Those GUI milestones retain their own acceptance requirements.

## Image and native ABI

CONFIRMED raw: the external ALNL1 scatter image has composed SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The observer requires this exact image and verifies immutable source bytes and
live copied code. Firmware, reference C, RAM dumps and message contents remain
external to the repository.

| Operation | Native entry | Native return observation | Entry arguments |
| --- | --- | --- | --- |
| Standard send | `40003E30` | `40003F92` | R0 queue; R1 source; R2 word count; R3 suspend |
| Receive | `40004E08` | `4000501A` | R0 queue; R1 destination; R2 capacity in words; R3 actual-count pointer; stack0 suspend |
| Send to front, evidence gap only | `080FC05C` | `080FC1CE` | R0 queue; R1 source; R2 word count; R3 suspend |

The return hooks execute immediately before `POP {r4-r7,pc}`. R0 contains the
native status; SP is entry SP minus20, and the saved return address is at SP+16.
Calls can suspend and finish after another task runs. Pending observations bind
the operation, current TCB, entry SP and saved return address; completion order
is allowed to differ from entry order.

CONFIRMED raw/C cross-check: checked send `080FBEFC` corresponds to original
decompiler `sub_FBA74`; checked receive `080FBE90` corresponds to `sub_FBA08`.
The original C omits meaningful return information from these wrappers. Native
instructions establish the argument widths and returned status. The complete
send/receive core spans are byte-identical to original image file offsets
`2804D4` and `2814AC`; this does not make the images interchangeable.

| Live function | Unlocked file offset | Bytes | SHA-256 |
| --- | --- | --- | --- |
| Standard send | `2803C0` | `170` hex | `0393004d394bb47ae1df9741cbca9c5eb91aeee2670f6788f58332500f92a195` |
| Receive | `281398` | `220` hex | `2c45f3f41d87ef1c8848908626fde5979a8d7a9459c7445707087a4df42812f1` |
| Send to front | `0FC05C` | `180` hex | `9d761664008cc89b206f8d20319f87fd83d4811a2bdd1725d04a47137e77ff53` |

## Queue and task provenance

CONFIRMED native RAM: task records start at `[E6EC]`, with stride34 hex. MMI is
index17; its name pointer is `0822E4EA`, native entry is `08031D99`, and record
offset14 points to its queue. The observer resolves that pointer at runtime.
Captured queue `2815C`, buffer `281A8..28388`, and MMI TCB `29490` are observations,
not preinstalled addresses or guest-state requirements.

The supported queue contract requires magic `51554555` at offset0C, name
`MMI Q`, fixed-message byte18=1, FIFO byte19=1, and four words at offset24.
Offsets20 and28 hold pending-message and free-word counts. Buffer bounds are at
2C/30, read/write cursors at34/38, and native waiter state at3C/40/44. Extents,
cursor alignment and occupancy are checked before claiming evidence.

A task origin requires current pointer `[40006594]`, a readable ordinary RAM
TCB with magic `5441534B`, an ASCII name, an ordinary executable entry pointer,
and the actual SP inside that TCB's bounded stack. IRQ/HISR or unknown origins
cannot establish a two-task transfer. Identity is checked again on return.

CONFIRMED raw: ARM stub `080015B4` targets copied wrapper `40001234`. This
wrapper routes a native sixteen-byte ILM envelope through the destination
module/task map and queue pointer. Adapter `4000156C` converts its byte size to
four words before checked send. The observer hashes the actual ordinary RAM
envelope; it supplies no protocol fields or message body.

## Acceptance and evidence gaps

The first queue observation must find an empty fixed FIFO with no pending
observed calls or native waiters. Successful sends retain their FIFO positions.
An unknown sender still occupies its position and emits an origin gap marker;
it cannot be skipped to match a later sender.

A positive two-task observation requires both actual native statuses to be0,
the same verified queue, matching four-word length and SHA-256, FIFO order, and
different valid TASK origins. A receiver may finish before its sender returns;
the observation remains unconfirmed until the sender also returns0. Failed
operations, a digest match by itself, and same-task delivery cannot establish
the milestone. Payload bytes are never included in observer diagnostics.

Nonempty initial state, an unexplained occupancy change, unsupported overlap,
unobserved waiters, changed return/task provenance or send-to-front operations
lose the relevant evidence anchor. Reanchoring requires a validated empty
queue after all tracked operations and native waiters finish. Capacity overflow
of the observer's bounded bookkeeping disables further acceptance for that
observer instance. These cases record gaps; they do not alter firmware results.
Only an incorrect image/code contract raises an observer diagnostic trap.
The claim covers the guarded native send/receive paths and the observed FIFO
history. An unobserved direct mutation that preserves both occupancy and data
cannot be excluded by digest comparison alone. Newly identified reset,
broadcast, delete or alternate mutation paths must invalidate the anchor or
receive their own evidence before extending this scope.

## Validation and limitations

Independent synthetic fixtures exercise successful transfers, reversed return
order, later sender failure, unknown origins, initial nonempty queues, safe
reanchoring, overlapping calls, send-to-front gaps, payload/count mismatch,
failed operations, changed/same tasks, bounded bookkeeping and device-pointer
rejection. Every observation is checked for unchanged RAM and CPU registers.
Immutable and live code identity checks have separate regressions.

Validation checkpoint:25 tests pass with `OT208_UNLOCKED_FIRMWARE` configured
to the external ALNL1 package. The fresh strict boot retains its native first
frame and stops at unsupported enabled Security Engine output; it records no
invented two-task exchange. Compilation and whitespace checks pass. The
positive transfer scenarios are independent fixtures, not firmware milestone
acceptance.

That historical negative checkpoint did not establish task message delivery
or GUI input. No RTOS execution, queue behavior or status is replaced by this
component.

## Native cold-run acceptance

**CONFIRMED, 2026-11-02:** the active unlocked profile with nominal clock-domain
timing and documented passive EINT controls executes the complete positive
contract. Capture:`runs/cold-unlocked-nominal-passive-20261102`. At the following
debug-read stop,62,989,944 admissions have produced24 task creations,25 validated
dispatches and one matched FIFO transfer, with no observer evidence gap.

- Sender: native L4 TASK at`25BF4`, entry`081387B5`.
- Receiver: distinct native MMI TASK at`29490`, entry`08031D99`.
- Verified queue:`2815C`; both native send/receive return statuses arezero.
- Length: four words; matched payload SHA256
  `cac5a0319442cb03859b013ee2943b141822fbd00c59683ef770240a740ce377`.
- Observer counts: one successful send, one successful receive, one matched
  payload and one accepted two-task exchange; permanent evidence gapfalse.

The message ID is`09BA`, with local callback`080E9195`. Raw MMI registration
maps it to`08030C1D`, a pre-power-on keypad-ring drain. The captured ring is
empty; that callback returnszero. The symbolic family name
`MSG_ID_MMI_EQ_KEYPAD_DETECT_IND` is STRONG INFERENCE. Decompiler folding of
the ring reader to constant key7/return1 is DISPROVED by the raw empty-ring
check. This notification is not a power-on indication or UI key acceptance.
Native power-on message`09D2` and Home remain separate, unobserved milestones.

Only the startup logo has rendered and native UI key callbacks remainzero.
The observer supplies no task, message, queue state or return value to firmware.
The user's major-visible-milestone commit hold remains in effect.

## Later native power-on transfer

**CONFIRMED fresh source run, 2026-11-02:** external capture
`runs/cold-unlocked-runtime-audio-20261102` records a second matched four-word
transfer on queue2815C between native L4 TASK25BF4/entry081387B5 and MMI
TASK29490/entry08031D99. The second payload digest is
`438a47110456254d5889ed702c05c53825f37d02144bd3c8299dfbfe208333d0`.
Counts are two sends/returns, three receive attempts/two returns, two matches
and two task exchanges, with zero mutation errors or evidence gaps.

The FIFO observer records payload digests, not message decoding. Independent
read-only native call probes corroborate the associated power-on chain:
successful L4 NVRAM confirmation, actual09D2 send to MMI25, and arrival in the
MMI09D2 branch followed by0802EBA0. See
[power-on timer evidence](power-on-timer-evidence.md) for its arguments and
individual native boundaries. These observations supersede the earlier
unobserved09D2 status; the original09BA exchange remains a keypad-ring drain.

At the following separate OTP-marker stop the fresh run has73,969,503 CPU
admissions, one rendered startup logo and zero UI key callbacks. This accepts
the later native message path, not Home or a physical-key visible transition.
No message, queue state, timer or return value is supplied by either observer.
