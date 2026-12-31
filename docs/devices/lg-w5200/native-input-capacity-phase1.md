# Phase 1: native queue and held-key capacity

## Scope and evidence

**Confirmed:** This investigation statically inspected the external
`W5200P16_7_V309_040827.bif` selected through `W5200_FIRMWARE`, SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
The source checkpoint was `3c16a2e3a9505969d42de00c1b6dc5f8839079da`.
The inspection read original instructions and initialization literals with
Capstone 5.0.7. It did not execute the bootstrap, call guest functions, create
an emulator session, or deliver input. Firmware and reference inputs remain
external; no guest bytes or runtime captures are included here.

**Confirmed:** Addresses below are runtime addresses. The BIF has an eight-byte
header and image base `0x01000000`. Bootstrap literals identify the copied RTOS
source at `0x014A41A8`, destination `0x00FE4E00`, and length `0x76D4`.
The queue routines are Thumb code; their ARM helpers are reached through the
original interworking veneers. See the [BIF address evidence](bootstrap-blocker-analysis.md).

**Confirmed, investigation provenance:** The queue and held-key candidates were
the requester's hypotheses, selected from the capacity-bearing input structures
described in the device documentation. No prior finding that either structure
overflowed was supplied or identified in the documentation reviewed for Phase 1.
This phase evaluated those two hypotheses; it did not reproduce an established
bug in either structure.

**Inferred verdict: STOP.** Neither candidate supplies a static basis for an
out-of-bounds-write stress run. From valid native initialization, overcapacity
input encounters rejection before the relevant storage writes. This conclusion
concerns the two paths below, not every allocation or GUI operation. It does not
establish that a separately reported W5200 bug is absent. Any such report needs
its own concrete address, function, or prior evidence to define its scope. The
[separate software-timer allocation limit](scheduling-stalls.md#software-timer-pool-limit)
remains independent evidence and was not a target of this phase.

**Unknown:** Native responsiveness, error recovery, and whole-system behavior
under sustained non-physical-rate input were not measured in this phase. No
dynamic result or physical keyboard timing is claimed.

## Native queue admission

**Confirmed:** Native `queue_send` starts at `0x00FEBCDC`. R0 is the queue
handle; R1 points to the transfer buffer. The queue handle for GUI task 64 is
read through `u32[0x08038D48]`, which is a handle-pointer cell, not a message
array base. Handle byte `+0x13` must equal `0x4D`.

**Confirmed:** With the handle in R4, the routine compares the existing signed
balance at `+0x28` against capacity at `+0x24` before incrementing the balance:

```asm
0x00FEBD02: ldr   r0, [r4, #0x28]
0x00FEBD04: ldr   r1, [r4, #0x24]
0x00FEBD06: cmp   r0, r1
0x00FEBD08: bne   0x00FEBD1A
```

**Confirmed:** Equality takes the rejection path. After restoring interrupt
state, it returns `~0x16`, or -23, through the original error-report helper:

```asm
0x00FEBD10: movs  r0, #0x16
0x00FEBD12: mvns  r0, r0
0x00FEBD14: bl    0x012836C0
0x00FEBD18: b     0x00FEBCF2
```

**Confirmed:** The balance increment and store begin at `0x00FEBD1A` and
`0x00FEBD1C`, after the rejecting branch. A full queue rejects the send; this
path does not overwrite an old message, allocate another record, or block for
capacity. The guard tests equality, not greater-than-or-equal. The balance can
be negative while receivers wait, so it is not simply an unsigned occupancy.

**Confirmed:** Queue creation at `0x00FEA250` initializes the list sentinel at
`handle+0x1C`, stores capacity at `+0x24`, and zeros `+0x28/+0x2C`. The
task-queue creation loop at `0x0102876A` supplies `0x7FFF` as R2 to
`queue_create` at `0x010287B2`, including the queue for task 64. Thus `+0x24`
is a logical admission limit, not the size of a per-queue backing array.

### Shared storage and transfer width

**Confirmed:** Queue records come from a shared free list, addressed through
`u32[state+0x64]+8`. The normal send helper at `0x00FEB4A4` removes a free
record, stores metadata at record offsets `+8/+0x0C`, copies the transfer to
`record+0x10`, and links the record into the destination queue. Native receive
removes a queue record and returns it to the shared free list.

**Confirmed:** Configuration at `0x012841A0` supplies 128 records and a
12-byte transfer size through halfwords `+0x0C/+0x0E`. The initializer at
`0x00FEC0F4` stores the word count 3 at `state+0x3C`. The copy helper
`0x00FE5AF0`, reached through veneer `0x012837A0`, takes a word count.
Consequently the send copy at `0x00FEB50A` and receive copy at `0x00FEB096`
transfer three words, or 12 bytes.

**Confirmed:** The first transfer word is the original guest message pointer.
The observer decodes that word; this does not make the native transfer four
bytes. The key message's separately allocated four-byte event payload is a
different object and retains its documented size.

**Unknown:** The application-level meaning of the other two transfer words in
the key-send wrapper was not established. Their copy width is confirmed; the
observer's message decoding uses only the first word.

**Inferred from the static initializer:** The storage layout is:

| Region | Base | Count and extent |
| --- | --- | --- |
| Shared queue-record pool | `0x080CC080` | 128 records, stride `0x1C` (28 bytes) |
| Transfer payload of record zero | `0x080CC090` | 12 bytes at each `record+0x10`; stride remains 28 bytes |
| Entire record allocation | `0x080CC080..0x080CCE7F` | 3,584 bytes; exclusive end `0x080CCE80` |

**Inferred calculation:** Configuration supplies scheduler state `0x080C99A0`,
two `0x400`-byte stacks, and 144 object records. The object arena starts at
`state+0x100+0x400+0x400+0xA0 = 0x080CA340`. The initializer at
`0x00FEA3DC` advances by `144*0x34` bytes, leaving the queue-record arena at
`0x080CC080`. The intervening initializers allocate handles from that object
arena without advancing this cursor. At transfer size 12, the loop at
`0x00FEC124..0x00FEC136` advances the record cursor by 28 bytes. Its final
cursor equals the independently configured kernel-workspace end:
`0x080CC080 + 128*28 = 0x080C99A0 + 0x34E0 = 0x080CCE80`.
These are derived addresses, not newly observed RAM contents.

**Confirmed:** An empty shared free list is checked before record metadata or
payload stores:

```asm
0x00FEB4EC: bl    0x012837C0
0x00FEB4F0: adds  r4, r0, #0
0x00FEB4F2: beq   0x00FEB52E
```

**Confirmed:** At `0x00FEB52E..0x00FEB54A`, allocation failure decrements the
reserved balance and transfer counter and returns `~0x0E`, or -15. The deferred
send allocation path at `0x00FEB924` also checks for a null record; its failure
returns through the reservation rollback at `0x00FEBD46..0x00FEBD50`.
Shared-pool exhaustion therefore has its own checked failure path before the
GUI's much larger logical capacity could require a larger storage array.

### Key producer and conclusion

**Confirmed:** The original logical key helper at `0x0104C670` allocates the
key message and calls the send wrapper at `0x010296D0`. That wrapper resolves
the destination queue from `0x08038C48`, supplies the message pointer in the
first transfer word, sets R2 to zero, and calls `queue_send` at `0x010296E8`.
The native routine owns admission and record allocation; the caller does not
index a queue slot array directly.

**Inferred:** Starting from valid initialized state, sustained key input alone
does not reach a write beyond the shared record pool through this send path.
Capacity equality rejects, and lack of a free record rejects before copying.
The code proves those rejection mechanisms statically; this phase supplies no
runtime saturation measurement.

## GUI held-key admission

**Confirmed:** The raw-key handler at `0x011BFC9C` checks current resource
pointers for null before its normal press/release dispatch. A nonzero action
uses the following held-count admission guard:

```asm
0x011BFDB4: ldr   r1, [pc, #0x34]  ; literal: 0x08141950
0x011BFDB6: ldrb  r0, [r1, #0x12]  ; count: 0x08141962
0x011BFDB8: cmp   r0, #4
0x011BFDBA: bge   0x011BFDDC       ; handler return path
```

**Confirmed:** `LDRB` zero-extends the count, so this rejects every count of
four or greater. A fifth distinct down event cannot reach the press dispatcher
at `0x011BFDC4`. The return sequence at `0x011BFDDC..0x011BFDE4` returns 1
(handled), without appending another held-key code.

**Confirmed:** The append helper at `0x011BF638` has no local capacity guard.
It increments the count and stores the key byte using the old count:

```asm
0x011BF63C: ldrb  r1, [r0, #0x12]
0x011BF63E: adds  r2, r1, #1
0x011BF640: strb  r2, [r0, #0x12]
0x011BF642: adds  r0, r1, r0
0x011BF644: strb  r3, [r0, #0x13]
```

**Inferred layout:** With structure base `0x08141950`, the held-key list is
four one-byte key codes at `0x08141963..0x08141966`, with stride 1. Its exclusive
end is `0x08141967`, which the code uses independently as the last-key field.
These bytes are not the larger GUI resource records selected elsewhere in the
handler. Initialization at `0x011BFB70` zeros the held count.

**Confirmed:** The two statically identified append calls are `0x011BF7A4` in
the press worker at `0x011BF69C` and `0x011BF8BC` in the worker at
`0x011BF878`. Both are reached
through the press dispatcher at `0x011BF9AC`, downstream of the raw handler's
four-key guard. The GUI caller at `0x01142C1E`, the caller at `0x01139FE6`, and
the synthesized releases at `0x01142B1E/0x01142B2C` all enter that same raw
handler rather than calling the append helper directly.

**Confirmed:** The lookup helper at `0x011BF64C` returns sentinel 4 for an
unheld key. On release, `cmp r2, #4` at `0x011BFDCA` and `beq 0x011BFDDC` at
`0x011BFDCC` reject that sentinel before the removal worker. Removal at
`0x011BF67C` decrements the count, replaces the removed entry with the last held
key, and marks the vacated last byte `0xFF`.

**Inferred:** Through the inspected raw-handler paths from valid initialized
state, sustained transitions do not produce a fifth-slot write. The append
helper relies on its caller's precondition, and that precondition is enforced
before either inspected press worker is dispatched.

## Shared-pool exhaustion: separate reliability question

**Confirmed:** The inspected native queue implementation obtains message
records from one scheduler-wide free list, shared across destination queues.
Allocation failure returns -15 before the record writes, with reservation
counters rolled back. It does not block waiting for a free record or write
beyond the pool in that failure path.

**Inferred:** The statically derived 128-record pool is a tighter aggregate
storage constraint than an individual GUI queue's `0x7FFF` logical capacity.
Queues using that pool can compete for the same finite resource. That creates
a resource-exhaustion question across tasks, but is not evidence that starvation
or another reliability defect actually occurred.

**Unknown:** Phase 1 did not inventory every subsystem using these queue
services, establish whether any subsystem uses an alternate message path, or
audit every caller's response to -15. Whether callers check the error, retain
or release their message allocations, retry, drop work, or recover remains
unresolved. An unchecked allocation-failure return is a hypothesis, not a
confirmed caller bug.

**Inferred:** A separate static reliability review could inventory participating
subsystems and their send-error handling. That would address resource ownership,
delivery failure, and possible starvation across tasks. This Phase 1 result does
not report an exhaustion run or a completed caller audit.

**Unknown:** No memory-corruption or redirected-execution path was established
by the shared-pool finding. Possible resource starvation would not by itself
answer whether input can reach CPU control. This phase neither establishes such
reachability nor rules it out elsewhere in the firmware.

## Validation and disposition

**Confirmed, passed static checks:** The supplied image hash and BIF header;
queue comparison and rejection instructions; GUI count guard and byte-store
instructions; the `0x7FFF` queue-capacity literal; and shared-pool
count/stride/end arithmetic were checked directly against the image. Static
caller inspection connected the key producer, queue storage helpers, raw-key
dispatcher, and both append paths. Documentation link and whitespace checks
also passed when recording these findings.

**Confirmed, deferred by user instruction:** Direct guest function calls,
bootstrap, automated input, and all dynamic/headless firmware tests were not
run. They are not passes. SDL and desktop automation were not used.

**Inferred verdict: STOP** for a dynamic overflow investigation of these two
candidates. The disposition closes these hypotheses only; shared-pool caller
recovery is a separate unresolved reliability question. **Unknown:** runtime
flood behavior beyond the static rejection and allocation contracts documented
here. The scope clarification and research-changelog update add no new firmware
execution or validation claims.
