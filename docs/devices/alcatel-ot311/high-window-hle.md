# OT-311 high-window HLE

The repair dump ends at `0x03D9FFFF`. Native boot calls library entries in
`0x03DA0000`–`0x03DFFFFF`. Those bodies are absent. Default
`high_window_hle` continues a call only when this dump establishes the
caller ABI. Unknown addresses trap. There is no range-wide return-zero.

Caller access is default-allow. An unfamiliar caller is not a denial.
Implemented services still validate their own arguments. See
`src/ot311/hle_access.py`.

The [service catalog](high-window-hle-services.md) records each implemented
address, its arguments, return, side effects, traps and caller evidence.

## Display-related stubs

Native panel descriptors at `0x03DFD1F4`, `0x03DFD1AC`, `0x03DFD11C` and
`0x03DFD0D8` hold function pointers whose bodies sit in the missing window.
Each observed slot targets a guarded stub:

| Slot | Native caller | Stub contract |
| --- | --- | --- |
| `+0` | serial open | setup, return 0 |
| `+4/+0x34/+0x38` | panel init | setup, return 0 |
| `+8/+0x0C` | serial send / pixel send | setup, return 0 |
| `+0x10` | `0x03C221EA` cursor | write a command pointer, return length 0 |
| `+0x18/+0x1C` | `0x03C22266` / `0x03C222B8` | write a command pointer, return length 0 |
| `+0x20/+0x24` | `0x03C2234E` / `0x03C222F8` | write a command pointer, return length 0 |
| `+0x30` | panel config | setup, return 0 |

A zero-length command lets the original `0x03C1F1DC` sender succeed without
invented LCD controller bytes. Pixel payloads still travel through that
native serial path.

## Execution model

Thumb high-window calls fetch mapped `BX LR` trampolines so a service can
finish inside the same Unicorn slice. ARM high-window calls still stop and
return through LR. A slice that ends on a trampoline fetch completes the
stub once on the next resume. After a blocking HLE switch, the restored
task context is reapplied because Unicorn writes the trampoline PC back
when the hook returns. Guest data access to trampoline pages traps.

`0x03DFC12C` initializes the IRQ control block at `0x3FC4`, default
handler `0x2F8`, per-source masks and the IRQ stack. IRQ disable/enable
helpers write the hardware mask set/clear halves.

## Later boot services

| Address | Contract | Confidence |
| --- | --- | --- |
| `0x03DDE9CC` | delay; callers pass 50, 100 or 3000 | STRONG INFERENCE sleep; tick unit UNKNOWN |
| `0x03DDA0AC` / `0x03DDA0B8` / `0x03DDA0C8` | single-caller object open, byte handle, callback bind | TENTATIVE identity returns |
| `0x03DDECE8` | timed event wait; `-1` blocks, `1` returns if clear | STRONG INFERENCE from the two callers |
| `0x03DFC3FC` | board sync after `0x0600C31C=768` | STRONG INFERENCE ignored result |
| `0x03DFCAAC` | board wait of 64 after power-control writes | STRONG INFERENCE ignored result |
| `0x03DDEAC2` / `0x03DDECC4` | event set; wake matching waiters | STRONG INFERENCE from timer wake and `0x03C15E2C` |
| `0x03DDEAD8` | event clear | STRONG INFERENCE from `0x03C0B104` |
| `0x03DDEAEE` / `0x03DDEB5A` | blocking event wait | STRONG INFERENCE from timer and task-1 waits |
| `0x03DDEBB0` | nonblocking event-flag read | STRONG INFERENCE from the native bit-8 tests |
| `0x03DDEC0E` | mutex try-lock; 0 means acquired | STRONG INFERENCE from `0x03C82C62` |
| `0x03DDFCA2` / `0x03DDFAB6` | pool free | STRONG INFERENCE from the allocate/free pair |
| `0x03DDFDC2` | queue send; RAM header cells publish the destination id | TENTATIVE publication of empty `0x03047440` cells |
| `0x03DDFDE6` / `0x03DDFE0A` | flag notify and try-receive | STRONG INFERENCE from the published handle cells |
| `0x03DDFDD4` / `0x03DE0158` | post or submit a type-1 buffer message | STRONG INFERENCE from dest halfwords at `+10` or `+2` |
| `0x03DE011A` | release the message pointer stored at the caller cell | STRONG INFERENCE from `0x03D67762` |
| `0x03DE0100` | publish a halfword handle; flag-shaped requests also enqueue a type-0 message on the destination id | TENTATIVE delivery; buffer-shaped requests such as word `0xFFFE` still publish only the handle |
| `0x03DE0440` | try-receive used by `0x03C82B98` and `0x03C3BB7E` | STRONG INFERENCE from the stored pointer and empty-zero checks |
| `0x03DE0324` | service receive writes type, pointer and flags from the queued message | STRONG INFERENCE from `0x03C029FC`, `0x03D67778` and `0x03CA9D18` |
| `0x03DDF2C0` / `0x03DDF552` | mailbox create and idle query | TENTATIVE handles and idle byte 0 |
| `0x03DDFCC8` / `0x03DDFCD4` / `0x03DDFD32` | record init, push and pop | TENTATIVE bookkeeping for native `0x03D4DA04` |

Unknown high-window calls still trap with the caller LR and argument
registers. `0x03DE0558` returns 0 for the observed callers. `0x03DDF596`
appears in native callers and is not implemented; a fetch of that address
traps. The full per-service contracts are in the
[service catalog](high-window-hle-services.md).

## Open HLE boundaries

- Buffer-shaped `0x03DE0100` delivery for queues whose receivers require
  type 1
- Pending type-1 buffer on queue `20483`; the `0x03D106D2` cache already
  holds that handle, and no task is blocked on the queue
- Whether queue `0x1005` messages should wake the service task that
  registered on that queue and receives `4100`
- Parked high-window task bodies at `0x03DDA019`, `0x03DDE5A7` and
  `0x03DDE619`
- Native library bodies, if a complete image is later supplied
