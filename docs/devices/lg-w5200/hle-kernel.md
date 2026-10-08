# Exact-address resident HLE kernel

`w5200.kernel.Kernel` implements the missing resident-service contract from the
handoff. It is separate from the native RTOS observer. It never aliases an
`0xFFFE....` service to `0x00FE....` or hooks copied executable RAM implicitly.
The validated image executes its copied native service and scheduler code;
this fallback does not replace those services. HLE FIFO scheduling and allocator
choices are emulator policies, not confirmed properties of the handset RTOS.

The implemented exact entries are task create/resume/current/info, scheduler
locks, queues, semaphores, event flags, fixed and variable pools, and callback
registration. The legacy HLE critical-region handlers at FFFE6034/FFFE6024
model scheduler locks, while their relocated native implementations only mask
and unmask FIQ. These are separate contracts; [native RTOS evidence](native-rtos-discoveries.md#fiq-masks-are-not-scheduler-locks)
supersedes the handoff interpretation for actual copied code. Every call logs guest registers, CPSR, caller, and stack arguments;
every HLE output memory write receives its own trace entry. Unknown addresses
trap. Arbitrary NOOP_SUCCESS overrides are deliberately unsupported.

## Machine integration

Construct `Kernel(machine)` using a machine exposing `config`, `trace`, `cpu`,
`read`, `write`, `u32`, `w32`, and `mark`. The CPU interface requires `reg`,
`set_reg`, `cpsr`, `save`, `restore`, `branch`, and `return_call`.

After stopping the CPU at a missing exact resident entry, call
`kernel.dispatch(target)`. Run `after_quantum()` only when this HLE scheduler
owns the task contexts; do not run it alongside a native firmware scheduler.
A resume call marks a child ready and returns to its creator. A blocking call
saves the complete backend context and switches immediately to a ready context.
FIFO round-robin ordering is emulator policy; firmware priority metadata is
retained without claiming the original RTOS's priority ordering.

`kernel.current` is a child Task or None for the bootstrap context.
`current_id()` reads the current guest-writable TCB field at offset 112. Child
logical IDs are not manufactured from a host table. Bootstrap identity is
allocated lazily only when the resident contract needs it.

When `kernel.idle` is true, do not execute the CPU until a host event or modeled
interrupt/callback produces work. `enqueue(queue_handle, guest_message_pointer,
producer="host")` wakes a blocked receiver and resumes execution from idle.
The message must belong to a legitimate guest allocation so firmware's eventual
free/accounting path remains valid.

New task LR points to `kernel.task_return_address` in the collision-checked
synthetic HLE aperture. The machine should intercept that exact address and call
`terminate_current()`. It is an emulator return sentinel, not a resident service
or historical hardware address. It must never be interpreted as firmware code.

## ABI details verified by regression tests

- A670 receives output handle, name, entry pointer, and stack base in R0-R3;
  stack size is at SP+0 and priority at SP+8. An odd entry starts in Thumb.
- A654 writes a guest TCB pointer through R1. TCB+112 remains guest writable.
- BCE4 receives a **pointer to the guest message-pointer cell** in R1. It reads
  that cell once; queues hold the resulting 32-bit pointer without copying data.
- B018 writes its output pointer before returning/waking. Timeout zero blocks;
  all-ones is a nonblocking attempt. Failure returns nonzero and clears output.
- Semaphore initial all-ones maps to one available permit. Released permits are
  reserved for FIFO waiters before they become runnable.
- Event masked updates preserve unrelated bits. Wait results remain set until
  firmware performs its documented separate clear operation.
- Fixed-pool backing is inferred from firmware-provided arguments and checked
  against configured writable RAM; no known pool table is pre-created.
- Variable allocations return aligned pointers and actual sizes; frees validate
  ownership and coalesce adjacent free ranges.
- Callback index and guest function pointer are retained exactly, including
  ARM/Thumb pointer bit zero.

The firmware descriptor backing extent can exceed `count * capacity`. Host HLE
free-list metadata is kept outside the guest blocks; it does not manufacture the
native allocator's inferred per-block overhead. Descriptor size and this policy
appear in allocator creation traces.

## Strict boundaries

Positive finite RTOS timeouts require an established tick/timeout contract and
currently trap. The event-wait implementation accepts the evidenced
`(mask=0xFFFF, expected=0xFFFF, mode=0, timeout=0)` argument form; other predicate
forms trap pending evidence.

The A198 status query can zero its documented 36-byte output only with an exact
configured caller LR under `hle.services.<address>.callsites`. The settle barrier
at FFFE4E08 is a logged synthetic completion with an optional device barrier.
The bootstrap producer/consumer pair remains in the machine's bootstrap handler.

Quarantine requires an exact configured service policy and an explicitly allowed
logical task ID or name. Task 64 and its observed transitive message producers
are protected from quarantine. Queue messages record producer, destination,
message ID, and queue handle for dependency diagnostics. Unknown dependencies
are not evidence that a task is safe to suspend.

Tests exercise actual guest output writes, root/child switches, blocking and
nonblocking paths, allocation ownership, and unknown-service trapping. The
Unicorn regression additionally checks real FIQ banked SP/SPSR restoration and
Thumb state across task contexts. Python's fault handler on this Windows runtime
reports an access-violation diagnostic at Unicorn's first CPSR read; standalone
initialization and these checks continue successfully with exit code zero. Its
cause has not been established or suppressed by the kernel.
