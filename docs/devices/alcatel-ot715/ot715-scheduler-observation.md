# OT-715 task and scheduler milestone evidence

These observers are OT-only and read original execution state. They do not
allocate a task, change its registers, advance the scheduler or replace its
context-switch code. All addresses are physical executable aliases in the
external KK188451 image.

The nonzero current-TCB word at `000025D4` is insufficient evidence of a
running scheduler: bootstrap already installs an idle/current pointer.
Likewise, entering a function that later serves as a task can be an ordinary
bootstrap call.

## Creation before the public call returns

Original `03C4320C` receives its descriptor through the caller's stack and
eventually creates a native register frame through `03C42A2C`. That builder:

- Copies descriptor `+8` (task entry) to the task's stack base.
- Stores `stack_base + stack_size - 0x28` at TCB `+0x14`.
- Initializes the saved R10 word at frame `+0x18` to the stack base.
- Initializes saved LR at frame `+0x24` to native trampoline `03C4310D`.

The observer at `03C432B8`, immediately after that builder returns, verifies
these values against the observed create call, descriptor, TCB and stack. It
then records `MILESTONE_FIRST_TASK_CREATED`, with the real TCB and entry.
The public handle remains `None`: firmware has not produced it yet.

This point precedes the enqueue/scheduling call at `03C432CC`. That call can
dispatch the new task before the original create invocation reaches its
handle store at `03C432D8` and returns. Waiting for the public return would
therefore incorrectly put the scheduler milestone before task creation.
The later successful return attaches the actual handle to the existing task
record without counting the task twice.

## Native dispatch proof

`03C43138` receives the requested TCB. The observer at `03C43142` verifies
that the original store at `03C43140` installed that same TCB at `000025D4`.
The `context_switches` diagnostic counts these installations; it is not alone
proof that the subsequent register restore completed.

The real Thumb-to-ARM switch at `03C3C858` saves the outgoing registers and SP,
loads the incoming SP, restores R4–R12/LR and uses `BX LR`. A first dispatch
therefore reaches original trampoline `03C4310C`. That trampoline loads the
entry from the current TCB's stack base and calls it, leaving LR=`03C4311F`.

`MILESTONE_SCHEDULER_RUNNING` requires the observed created TCB, its verified
native installation, the matching saved entry and that trampoline return
address at the actual task entry. A bootstrap pointer, a direct function call,
an installation mismatch or a different saved entry cannot establish it.

## Regression boundary

`tests/test_ot715_scheduler_observer.py` requires external `OT715_FIRMWARE`.
Its controlled fixture supplies caller-owned TCB/stack storage and a tiny
synthetic Thumb task body; original context-building, ARM register restoration,
trampoline, handle-store and return instructions execute unchanged. It checks
restored SP/R10/LR/Thumb state and an executed task instruction, plus negative
cases for a preexisting current pointer, wrong LR, wrong saved entry and an
inconsistent installed TCB. These fixtures do not claim normal boot success.

A separate test starts at the real reset vector with the explicit factory
fallback and stops at the first native scheduler milestone. It verifies the
ordered creation/dispatch milestones, first entry `03C42511`, the real current
TCB, and the still-unreturned handle. Both paths verify unchanged physical NOR
and executable aliases. All seven tests passed with the external image; all
seven skip when it is absent. This establishes the first native dispatch,
not GUI readiness, application initialization or an interactive phone.
