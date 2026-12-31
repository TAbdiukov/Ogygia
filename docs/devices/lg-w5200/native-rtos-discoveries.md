# Native RTOS and callback runtime discoveries

The validated LG image runs its copied native RTOS. This page records the
observed ABI and checked callback boundary used by the current model; standalone
resident HLE is [a separate fallback](hle-kernel.md). Counts and timed test
results below are historical discovery checkpoints, not the current suite total.

## Copied firmware provides the kernel

The runtime image contains the task, queue, pool, semaphore, and scheduling implementations copied into SRAM. The old decompiler's wrapped FFFE branch targets relocate as `(machine.code_base + old_target) & 0xffffffff`. The observer in `src/w5200/native_rtos.py` records execution at those addresses; it does not replace their behavior.

An observed run recorded 53 successful native task creations, including all 50 application descriptors and additional native/storage tasks, 50 queues, four fixed pools, one variable pool, 59 fixed allocations, and seven variable allocations before a later device boundary. Native queue receives remained pending across task switches and later returned when actual guest messages arrived. `application_task_count` counts only native creates whose entry, stack, and size match the real descriptor table. No tasks are constructed by the observer.

## Current task and structure fields

Copied native `current_task` code at 0x00FEA174 loads the scheduler pointer from 0x080077E8. Native `task_info` at 0x00FEA64C checks handle byte +0x13 against 0x50, then returns the pointer at handle +0x28.

| Meaning | Verified access |
| --- | --- |
| Scheduler state | u32[0x080077E8] |
| Current TCB | u32[state + 0x14] |
| Current task handle | u32[TCB + 0x0C] |
| Handle type | u8[handle + 0x13] == 0x50 |
| TCB from handle | u32[handle + 0x28] |
| Firmware logical task ID | u32[TCB + 0x70], low byte used by firmware |
| Task entry | u32[TCB + 0x30] |
| Saved native SP | u32[TCB + 0x34] |

Instruction 0x00FE5614 explicitly stores SP at TCB +0x34 during native context switching. This field is not an immutable stack top. Stack bounds used by callback checks come from the arguments actually observed at native task creation.

At the original shared-handshake stall, scheduler state was 0x080C99A0, TCB 0x080269A0, handle 0x080CA8F0, logical task ID 5, entry 0x01033EDB, and SP 0x08026950. The firmware-defined stack range matched that SP. Later RTC initialization stalled in task 8, rather than the GUI task. Calling all activity after bootstrap "bootstrap" obscured these real owners; the observer's `context()` and `current_id()` resolve them without guest calls.

## Native queue ABI correction

**Confirmed:** At native queue-send entry `0x00FEBCDC`, R0 is the queue
handle and R1 points to a transfer buffer whose first word is the guest message
pointer. Reading R1 itself as a message header decodes the caller's stack
incorrectly. On the verified V309 image, the native transfer copies **three
words (12 bytes)**, including that pointer. It is not a four-byte transfer.
Native receive at `0x00FEB010` copies the same transfer size to its R1 output
buffer. The separately allocated key-event payload is still four bytes.

**Confirmed:** The observer dereferences only the first transfer word to record
the message header/payload and adds a producer-to-consumer dependency only after
native send returns success. That observation does not describe the full native
copy width or a queue-record stride.

**Confirmed:** A queue handle has type byte `0x4D` at `+0x13`; `+0x24` is
logical capacity, `+0x28` is a signed balance that can be negative while receives
wait, and `+0x1C/+0x20` form the queue's list sentinel. The GUI queue handle is
loaded from `u32[0x08038C48 + 64*4]`; one historical run held `0x080CB8FC`
there. The task-queue creation caller supplies capacity `0x7FFF`.

**Confirmed:** Queues share a linked-record pool rather than each owning an
array sized by `handle+0x24`. **Inferred from static initialization:** the pool
occupies `0x080CC080..0x080CCE7F`, with 128 records of 28 bytes each. Each
record's 12-byte transfer payload starts at `record+0x10`. Capacity equality
rejects a send with -23; an empty shared free list rejects allocation with -15
and rolls back the reservation counters. These fields do not authorize
fabricating native queue nodes.

The [Phase 1 static input-capacity investigation](native-input-capacity-phase1.md)
records the exact guards, allocation arithmetic, callers, and separate
Confirmed/Inferred/Unknown conclusions. Its validation executed no guest code.

**Inferred:** The shared 128-record limit makes competition between queues a
separate resource-exhaustion question. **Unknown:** the complete subsystem
inventory, caller handling of -15, and any resulting starvation or recovery
failure have not been established. The Phase 1 STOP applies to two proposed
write-bounds hypotheses, not to the existence of other firmware bugs or CPU
control reachability. See the [reliability scope](native-input-capacity-phase1.md#shared-pool-exhaustion-separate-reliability-question).

## FIQ masks are not scheduler locks

The old HLE policy described FFFE6034/FFFE6024 as scheduler nesting operations. Actual copied ARM code disproves that interpretation:

- 0x00FE602C sets CPSR bit 0x40 (FIQ mask).
- 0x00FE601C clears CPSR bit 0x40.

Neither updates the scheduler's nesting counters. Native trace names are therefore `fiq_mask_set` and `fiq_mask_clear`.

Actual scheduler mechanisms include:

| Native code | Effect |
| --- | --- |
| ARM 0x00FE5338, Thumb veneer 0x012836D1 | Increment state byte +4; set deferral bit 0x80 at state +1 |
| ARM 0x00FE5368, Thumb veneer 0x012836C9 | Decrement +4; may synchronously dispatch when the outermost region ends |
| ARM 0x00FE53FC | Increment separate notification depth at state +5 |
| ARM 0x00FE542C | Decrement +5 and process a pending notification callback |
| ARM 0x00FE55E8 | Save active task SP and enter native dispatch |

Normal task execution has signed state byte +0 equal to 1. Native dispatch sets it to zero and switches to the scheduler stack at state +0x10. Native FIQ entry at 0x00FE4F98 decrements that signed byte, and return increments it and can dispatch newly ready tasks. The physical interrupt-controller selection/remap still needs separate modeling; these observations do not establish a cold-reset vector alias.

## Safe original timer/key callbacks

`src/w5200/callbacks.py` implements an explicit emulator callback mechanism tested against real native scheduling. It invokes:

- Thumb pointer 0x01028989: original timer delta callback (file offset 0x28990).
- Thumb pointer 0x0104C671: original logical key helper (file offset 0x4C678).

The callback targets use the configured legacy analysis code addresses minus
`firmware.payload_offset`; the default profile therefore yields the two Thumb
pointers above. Native observer and instruction-fingerprint addresses resolve
through `machine.code_base`. These conventions are distinct when changing the
image base; see [address conventions](configuration.md#address-conventions).
Tick calls the native semaphore signal; key calls the original allocator and
send wrappers. Application logic and message construction remain guest code.

Start is deferred unless a real current task exists, task 64 has been created, native mode is ordinary task mode, both native nesting depths are zero, the deferral flag is clear, CPSR FIQ is unmasked, and the firmware-defined task stack has configured spare room. Tick additionally checks the timer semaphore type. Key validates the firmware destination byte at 0x08007FCC against the configured destination task.

The mechanism saves the complete backend CPU context, retains the active task's existing SP, sets arguments and LR to a reserved synthetic return sentinel, and enters the original function. It allows the native callback to block/yield and other tasks to run. It restores the saved CPU context only when the sentinel is actually reached with the original TCB and original SP. It never restores another running task over the saved task and never forces a native unlock on a synthetic stack. Only one callback is active globally; additional input/ticks queue until it finishes.

In the observed timer experiment, task 8 signaled the timer semaphore, original task 0 ran and processed work, then task 8 resumed and returned to the sentinel. The software counter increased from 0 to 1. All interrupted registers/CPSR were restored after return. Native queue and timer memory changes were retained.

Observed original key callbacks for physical Numpad7 / logical code 6 produced successful native queue sends with:

| Field | Down | Up |
| --- | --- | --- |
| Event ID | 0x1A01 | 0x1A01 |
| Destination | 64 | 64 |
| Payload length | 4 | 4 |
| Payload first three bytes | 06 00 01 | 06 00 00 |

The firmware allocates four payload bytes although only three bytes are semantically documented by the handoff. The observer captures that runtime result without shortening the allocation.

The callback mechanism is an emulator policy, not a claim about historical keyboard interrupt wiring. It intentionally defers during native idle/dispatch mode zero; a machine that remains there with every task blocked would need a separately evidenced native interrupt/idle wake path. It must not be bypassed by pretending the scheduler stack belongs to an active task.

At the initial native-callback checkpoint, `tests/test_native_callbacks.py` passed both tests with the supplied runtime image, including native yield/resume, complete CPU restoration, and both documented key messages (`2 passed in 1.73s`). Original-image checks require `W5200_FIRMWARE` and skip when it is unset;
skipped checks are not passes. No firmware is embedded.

## Shared handshake is read once

The original code at 0x0104648E performs one halfword read from 0x40000C48 into R1. Its later loop compares retained R1 to 0x110; it does not repeat the shared-memory read. Writing completion after the first read cannot release that loop. If the specific GUI-first handshake completion policy is enabled, completion must be visible on that first read. At 0x010464BC, original firmware clears the halfword after observing success. This disproves a decompiler-derived assumption that the memory location was polled continuously.
