# OT-311 high-window HLE services

This catalog records the current guarded HLE contracts in enough detail to
rebuild them. Native bodies in `0x03DA0000`–`0x03DFFFFF` are absent from the
repair dump. Names below are caller-shape labels, not recovered ROM symbols.
See the [HLE overview](high-window-hle.md) and
[bring-up policy](bring-up-policy.md).

Each service lists the high-window address, arguments, return, guest-visible
side effects, trap conditions, caller evidence and confidence. A rebuild
must keep unknown addresses trapping. Returning 0 for an unimplemented
address is not a valid substitute.

## Calling convention

Calls use the ARM/Thumb procedure convention: arguments in `r0`–`r3`,
further arguments on the caller stack, result in `r0`. The recorded caller
is `LR`. Dispatch masks the Thumb bit and looks up the even address.

Unknown high-window fetches trap with the address, `LR` and `r0`–`r3`.
Caller access is default-allow. An explicit denial would name one service
and one caller; the current blacklist is empty. Implemented services still
validate their own pointers and ranges.

Word stores require 4-byte alignment. Halfword stores require 2-byte
alignment. A failed guest read traps. Null pointers trap where the table
says so.

`high_window_hle=false` restores the missing-image stop. Warm restart
recreates the HLE object, so queues, tasks, mutexes and published handles
start empty again.

## Fetch and return

`owns(pc)` is true for `image_end <= (pc & ~1) < 0x03E00000`. For this dump
that range starts at `0x03DA0000`.

Factory `0x03DF9000`/`0x4000`, panel `0x03DFD000`/`0x1000` and config
`0x03DF8000`/`0x1000` stay data-only. A fetch into those pages uses the
stop-and-dispatch path. The remaining high-window gaps are mapped
execute-only and prefilled with Thumb `BX LR` (`70 47`).

| Path | Behavior |
| --- | --- |
| Thumb trampoline fetch | Dispatch without rewriting PC. Publish `r0`. Let the stub return through `LR`. |
| ARM fetch | Stop Unicorn, dispatch, then `return_call(result)` through `LR`. A code hook cannot replace an already decoded ARM instruction. |
| Slice ends on the service fetch | Complete the `BX LR` stub once on the next resume. A later resume would otherwise dispatch again with `r0` already holding the result. |
| Blocking switch inside the trampoline hook | Save the restored task context and reapply it after the slice. Unicorn writes the trampoline PC back when the hook returns. |
| Guest data read or write of a trampoline page | Trap. Host reads outside guest execution are allowed. |
| HLE resumptions in one quantum | Cap 256, then end the quantum so device clocks and IRQs can advance. |

Consecutive same-address calls with different `LR` values are real repeated
calls.

## Virtual placements

These addresses are emulator placements. Firmware receives the pointers and
then owns the bytes.

| Placement | Address | Role |
| --- | --- | --- |
| FPSCR word | `0x030F0000` | Returned by `0x03DDD7CC`. Cleared at HLE init. |
| Task stacks | `0x030C0000`, stride `0x1000` | One stack per created task or callback worker. Size is virtual. |
| Pool heap | `0x030E0000`–`0x030F0000` | Bump allocator for pool and heap services. Blocks are zero-filled. |
| Slot table | `0x0303B754`, 77 records of 20 bytes | Native `0x03C24778` indexes `(id & 0x7FF)`. HLE publishes a slot when a matching queue is opened or updated. |
| IRQ control | `0x3FC4` | Copied stub literal. `0x03DFC12C` fills it. |
| Panel command buffer | `0x03DFD900` | Command stubs store this pointer and return length 0. |

## Scheduler and tasks

`0x03DDE7C0(entry, spec)` appends a ready task. A zero entry traps. Native
`0x03C1C79C` treats a nonzero return as create failure. The current model
returns 0.

`0x03DDE4B4` is scheduler init and currently returns 0 with no further
side effect. `0x03DDE4E6` sets `scheduler_running` and returns 0. Boot then
continues on the native idle path. Tasks run when that thread or another
task blocks.

`0x03DDEC6A(handler, queue)` records a callback and ensures the queue
exists. Several handlers are noreturn loops, so registration does not
invoke them immediately. The first of `0x03DDE218`, `0x03DDE22A` or
`0x03DDED42` starts each recorded handler as a task. That start is
TENTATIVE: the library bodies are absent, and UI handler `0x03C088B0`
never ran while those ready calls were no-ops.

A task whose entry is in the missing window and has no saved context is
parked as `missing_task`. Current parked bodies include task 6 at
`0x03DDA019` and the high-window handlers `0x03DDE5A7` / `0x03DDE619`.

Blocking saves the current context and switches to the next ready task.
The boot thread is owner `boot`. Wake marks matching blocked tasks ready
and leaves the boot owner blocked until a later switch. If no ready task
exists, the scheduler traps.

`0x03DFD840` is the task-exit trampoline placed in `LR` at first start.
Exit on the boot thread traps. Otherwise the task is marked exited and the
scheduler switches.

After each quantum, if the scheduler is running and no IRQ was taken, HLE
preempts a running task when another task is ready. That rotation is a
virtual slice, not a recovered timer interrupt. Preemption is skipped
after IRQ delivery so the native exception frame stays intact.

`0x03DDE944` returns the current task index, or 0 on the boot thread.
`0x03DDE23C(task, value)` records the pair and succeeds when the index is
in range. `0x03DDE1F4` returns 0.

## IRQ and library init

| Address | Arguments | Return and side effects | Evidence | Confidence |
| --- | --- | --- | --- | --- |
| `0x03DFC12C` | none | Return 0. Zero control `+0/+4/+8`. For sources `0..27`, fill handler `0x2F8` when the slot is 0 or `0xAAAAAAAA`, write per-source mask `1<<source` at `+0x84`, zero `+0x80/+0xF4/+0xF8/+0xFC/+0x100`, set IRQ-mode SP to `0x3FC4`. | Native return at `0x03C01430`. Reset paints `0x3FC4` with `0xAA` and sets only the SVC stack. Copied stub needs a live IRQ SP. | STRONG INFERENCE for the stub fields; OT-715 init is sibling advice only |
| `0x03DFC1F2` | source-bit mask | Return previous hardware mask. Set those bits in the IRQ controller. Callers include `0x80000` and `-1`. | Native reset already uses mask-set `0x06002898/9C`. | STRONG INFERENCE |
| `0x03DFC1D0` | source-bit mask | Return previous hardware mask. Clear those bits. | Matching unmask path. | STRONG INFERENCE |
| `0x03DFC000` | source `0..31` | Return 0. Record the source bit in the HLE source set. Out-of-range traps. | Boot enable path. | STRONG INFERENCE |
| `0x03DFC01C` | source `0..31` | Return 0. Clear the recorded source bit. | Matching disable path. | STRONG INFERENCE |
| `0x03DDE528` | mask | Return 0. Store the mask. | Single boot caller `0x03C1CA06` passes the `0x03DFC1D0(0x80000)` result. | TENTATIVE |
| `0x03DDD7CC` | none | Return `0x030F0000`. | Callers dereference, clear, and test bits `0x800` and `0x1000000`. Soft-float helpers OR 8. | STRONG INFERENCE FPSCR pointer |
| `0x03DFC248` | mode byte | Return 0. Clock/power side effects remain UNKNOWN. | Callers pass small values such as 1 or 5 and ignore the result. | TENTATIVE |
| `0x03DDD7CA` | flag byte | Return 0. Store the byte. | Single caller `0x03C1C9E2` passes `0x0304C256`. | TENTATIVE |
| `0x03DDF6CC` | heap pointer | Return 0. Store the pointer. | Single caller `0x03C1C9F8`. | TENTATIVE |
| `0x03DDD7E4` / `0x03DDD808` | none | Return 0. Leave scatter/zero-filled objects unchanged. | Table `0x03C0276C` lists these constructors. | TENTATIVE |

## Mutexes, events and objects

Mutex objects are native RAM control blocks such as `0x03047458`. Create
and lock treat nonzero as failure. Lock auto-creates a missing object so a
later lock is not invented as failure. A contended lock blocks once the
scheduler is running; before that it traps. Unlock of an unlocked mutex
traps. Unlock wakes one matching waiter.

| Address | Arguments | Return and side effects | Evidence | Confidence |
| --- | --- | --- | --- | --- |
| `0x03DDEBD8` | object | Return 0. Create unlocked. Null traps. | Callers treat nonzero as failure. | STRONG INFERENCE |
| `0x03DDEBEE` / `0x03DDED0C` | object | Return 0 after acquire. Block if held. | Same objects as unlock. | STRONG INFERENCE |
| `0x03DDEC0E` | object | Return 0 if acquired, 1 if held. Does not block. | `0x03C234A4` and `0x03C82C6E`. `0x03C82C62` uses lock when the argument is 1, else try-lock. | STRONG INFERENCE |
| `0x03DDEC30` / `0x03DDED1E` | object | Return 0. Release and wake. | Matching unlock. | STRONG INFERENCE |
| `0x03DDECFA` | object | Return 0. Create the object if needed. No waiter model. | Callers pair this with earlier creates. | TENTATIVE |
| `0x03DDEAC2` / `0x03DDECC4` | object, mask | Return 0. OR the mask into the event word and wake waiters whose mask intersects. | Timer wake, `0x03C15EBA`, handler `0x03C15E2C`. Callers treat nonzero as failure. | STRONG INFERENCE |
| `0x03DDEAD8` | object, mask | Return 0. Clear the mask bits. | `0x03C0B104` clears at the start of a guarded section; `0x03C0B3E0` sets after unlock. | STRONG INFERENCE |
| `0x03DDEBB0` | object, out | Return 0. Store the current event word. | `0x03C08C5A` and `0x03C234CA` test bit 8 and continue when it is clear. | STRONG INFERENCE |
| `0x03DDEAEE` | object, mask, mode, out | Return 0. If any mask bit is set, store the matched bits and, when mode is 1, consume them. Otherwise block. | Callers pass mode 1 or 2. | STRONG INFERENCE |
| `0x03DDEB5A` | object, mask, mode, out | Return 0. If the mask intersects, store the intersection. Otherwise block. Does not consume. | Timer task `0x03C24052`. Callers require return 0. | STRONG INFERENCE |
| `0x03DDECE8` | object, timeout, mode, out | Return 0. Match bit 0 only. Timeout `-1` blocks. A finite timeout returns 0 when the bit is clear. Mode 1 consumes bit 0. | `0x03C17B66` later sets mask 1. | STRONG INFERENCE |
| `0x03DDEA66` | unused | Return 0 immediately. | Single caller `0x03C3B6A8` polls this, then rechecks native bytes. | TENTATIVE |
| `0x03DDFE54` | none | Return 0. | Boot ignores the result. Later callers treat nonzero as a pending event. | TENTATIVE |
| `0x03DDFA56` | out cell | Return 0. Store the next handle starting at 1. | `0x03C3C200` returns the stored word; `0x03C1C5D4` passes it to queue bind. | TENTATIVE |
| `0x03DDEAAC` | object | Return 0. Record the object. | Null traps. | TENTATIVE |
| `0x03DDECB2` | object | Return the object pointer. | `0x03C17AE2` feeds the return to `0x03DDE944` without reloading `r0`. | TENTATIVE |
| `0x03DDED54` | cell, table | Return 0. Record the pair. Leave cell bytes under firmware ownership. | `0x03C088F8` and `0x03C185FA` then read `*cell`. Invalid pointers trap. | TENTATIVE |
| `0x03DDE206` | event id | Return 0. Record the id. | Null traps. | TENTATIVE |

## Pools, heaps and records

Pool create stores a handle starting at 1. Alloc accepts a pool handle or
an object handle, because `0x03C04BA0` allocates through `0x03DDFB22` from
an object created at `0x030467E4`. Size must be `1..65536`. The bump
pointer advances by the 4-byte aligned size. Free ignores a missing block
and returns 0.

| Address | Arguments | Return and side effects | Evidence | Confidence |
| --- | --- | --- | --- | --- |
| `0x03DDFC48` | out | Return 0. Store the next pool handle. | Callers allocate with the stored handle. | STRONG INFERENCE |
| `0x03DDFC6C` / `0x03DDFB22` | handle, size, out | Return 0. Store the block pointer. Unknown handle traps. | Native allocate/use/free pairs. | STRONG INFERENCE |
| `0x03DDFAB6` / `0x03DDFCA2` | pointer | Return 0. Drop the block record. | `0x03C18DC2` frees the pointer from `0x03DDFC6C`. | STRONG INFERENCE |
| `0x03DE06CC` / `0x03DDFE2E` | flags, size, handle, out | Return 0. Same bump allocator. Null out traps. If `flags` is a guest pointer, copy `min(16, aligned size)` header bytes onto the block. A zero first argument leaves the block cleared. | `0x03D107EE` and `0x03D0E61C` pass a 16-byte header, then submit the allocated buffer without a later attach. Callers use the stored pointer and treat nonzero as failure. | TENTATIVE |
| `0x03DE011A` | cell | Return 0. Read the pointer stored at the cell and drop that block if present. | `0x03D4D1FC`, `0x03C3BBFA`, `0x03C085D2`. Nonzero is failure. `0x03C3BBFA` clears the cell after success. | STRONG INFERENCE |
| `0x03DDFCC8` | record, kind | Return 0. If record is nonzero, publish a 12-byte cell with kind at `+0` and count 0 at `+4`. | `0x03D4DBAC` initializes three cells. Kind values 5, 5 and 20 match `0x03D4DBC8`. | TENTATIVE |
| `0x03DDFCD4` | record, node, tag | Return 0, or `0x10001000` when full. Append the node. | `0x03D4D910` treats 0 as success. `0x03D4DBC8` retries on `0x10001000`. | TENTATIVE |
| `0x03DDFD32` | record, out | Return 0. Store the next node, or 0 if empty. | `0x03D4D938` zeros the output, then reads `node+4`. | TENTATIVE |
| `0x03DDF2C0` | cell | Return 0. Store a provisional byte handle starting at 1. Reuse the handle for the same cell. | `0x03CA9C42` then `0x03C8ED48` loads that byte. | TENTATIVE |
| `0x03DDF552` | handle, out | Return 0. Store idle byte 0. | `0x03CA9EC0` returns the stored byte. One caller treats nonzero as pending. | TENTATIVE |

## Queues and messages

Queue ids are the receive keys. Open and bind store the requested id as a
halfword. Bind currently keeps that id until a runtime assignment is
observed. Registration queue and receive queue are not always the same:
UI registers on `0x1006` and receives `4105`; service registers on
`0x1005` and receives `4100`.

A queued message is `{type, flag, payload, word}`. Blocking receive writes
a 12-byte record: type at `+0`, payload word at `+4`, flag word at `+8`.
An empty blocking receive stores the waiter and switches. An empty
try-receive stores 0 and returns.

Slot refresh writes a 20-byte record at `0x0303B754 + (id & 0x7FF)*20`
when the index is below 77: bytes `+0`, `+2` and `+10` are 1, and the
pending flag is the word at `+16`.

| Address | Arguments | Return and side effects | Evidence | Confidence |
| --- | --- | --- | --- | --- |
| `0x03DE04A8` / `0x03DDED78` / `0x03DDFE1C` | id, out | Return 0. Create the queue and store the id. | `0x03C1DC44` later reads the stored halfword at `0x0304C298`. | TENTATIVE |
| `0x03DDFDB0` / `0x03DDFF22` | id, object, out | Return 0. Create the queue and store the id. | Callers pass the stored halfword to receive. | TENTATIVE |
| `0x03DDFDC2` | dest, payload, header | Return 0. If the header is a RAM handle cell, enqueue a type-0 message whose flag is the payload word. Otherwise decode type/flag from the header. If a RAM cell halfword is 0, publish `dest` into that cell. | `0x03C09686` passes empty cells `0x03047440/48/44/4E/4C/50`. A 12-byte read from `0x0304744C` overlapped factory-ready `0x03047454`. Later `0x03DDFDE6` / `0x03DDFE0A` callers read those cells as handles. Stack sends keep a 3-byte descriptor at frame `+8`. | TENTATIVE publication |
| `0x03DDFDF8` | id, out | Return 0. Pop one message into the 12-byte record, or block. | UI `0x03C088B0` reads type at `+0` and flags at `+8`. | STRONG INFERENCE |
| `0x03DE0324` | id, out | Same 12-byte record as queue receive. | `0x03C029FC` treats type 0 as flags at `+8`. `0x03D67778` and `0x03D91570` require type 1 and a pointer at `+4`. `0x03CA9D18` returns the pointer for type 1 and the `+8` word for type 0. | STRONG INFERENCE |
| `0x03DDFDE6` | handle, mask | Return 0. Enqueue a type-0 message with `flag=mask`. Zero handle or mask traps. | Callers load published handles and masks 1, 4, 8, 16 or 512. | STRONG INFERENCE |
| `0x03DDFE0A` / `0x03DE0440` | id, out | Return 0. Store the payload pointer, or 0 if empty. Does not block. | Callers treat stored 0 as empty. `0x03C82B98` returns the stored word. `0x03C3BB7E` treats nonzero status as failure. | STRONG INFERENCE |
| `0x03DDFDD4` | message | Return 0. Destination is the halfword at `message+10`. Enqueue type 1 with that pointer. | Receive consumers that expect type 1 read a pointer. | STRONG INFERENCE |
| `0x03DE0158` | buffer | Return 0. Destination is the halfword at `buffer+2`. Enqueue type 1. | Attached headers start with sender id then destination id. | STRONG INFERENCE |
| `0x03DE0682` | header, buffer | Return 0. Copy 16 header bytes onto the buffer. | Callers ignore the result, then submit. | TENTATIVE |
| `0x03DE0100` | dest, request, out | Return 0. Read 8 bytes: `u32` word then 3 descriptor bytes. Store the next sequential halfword handle. If descriptor is `01 00` and the word is `<= 0xFFFF` and not `0xFFFE`, also enqueue a type-0 message with that flag on `dest` and wake. | `0x03C183F6` posts dest 4100, word 16, descriptor `01 00 01`. Service `0x03C0971E` then receives type 0 and tests flag bit 4. Callers treat nonzero as failure; some accept `0x10004021`. | TENTATIVE flag delivery |

Header decode for a non-cell `0x03DDFDC2` send reads 12 bytes. If byte `+9`
is 0 and the header is in main RAM, type is byte `+8` and flag is byte
`+10`. Otherwise type is byte `+0` and flag is byte `+2`. RAM handle cells
are two bytes and do not use that 12-byte read.

Buffer-shaped `0x03DE0100` requests, including word `0xFFFE` or descriptor
`00 00 01`, still publish only the handle. Delivering those as type-0
flags would break type-1 receivers.

## Board, serial and panel

| Address | Arguments | Return and side effects | Evidence | Confidence |
| --- | --- | --- | --- | --- |
| `0x03DFC214` | none | Return 0. | Single caller `0x03C1EA38` ignores the result. | TENTATIVE |
| `0x03DFC35C` / `0x03DFC372` | none | Return 0. | Native registrar `0x03C1F190` stores the start callback; transfer code `BX`-calls it before the `0x06009800` FIFO write. | STRONG INFERENCE |
| `0x03DFC3FC` | leftover `r0` | Return 0. | Callers `0x03C13C76` and `0x03C13FB0` after `0x0600C31C=768`. | STRONG INFERENCE |
| `0x03DFCAAC` | ticks | Return 0 immediately. Negative ticks trap. | Callers pass 64 or 0 after power-control writes. | STRONG INFERENCE |
| `0x03DDE9CC` | ticks | Return 0 immediately. Negative ticks trap. Tick unit UNKNOWN. | Callers pass 50, 100 or 3000. | STRONG INFERENCE sleep |
| `0x03DFE39A` | count `0..16` | Return 0. Store the count. | Single caller `0x03C1CBEC` passes 3. | TENTATIVE |
| `0x03DFD59C` | out | Return 0. Store status byte 0. | Callers compare the byte with `0x03047B37`. Value 5 is a special unavailable state. | TENTATIVE |
| `0x03DDF2AC` | none | Return 0. | Boot caller `0x03C1CD3E` ignores the result. | TENTATIVE |
| `0x03DFD598` | none | Return 0. | `0x03D0E1C8` passes the result to `0x03C086CA`, which ignores it. | TENTATIVE |
| `0x03DFE08C` | out | Return 0. Store board-state byte 0. | `0x03D053E6` treats 1, 2 and 3 as distinct paths. | TENTATIVE |
| `0x03DFE02C` | out | Return 0. Store 8 zero bytes. | `0x03D04EA4` reads bytes `+0/+1/+2/+4`. | TENTATIVE |
| `0x03DFE0A6` | field | Return 0. Leave the field unchanged. | `0x03D05456` ignores the result. | TENTATIVE |
| `0x03DFE0AE` | out | Return 0. Store mode byte 0. | Same caller treats 1, 2 and 3 as distinct paths. | TENTATIVE |
| `0x03DDE728` / `0x03DDF6C8` / `0x03DDE278` | optional unused | Return 0. | Task init chains treat nonzero as failure. | TENTATIVE |
| `0x03DDE2B4` / `0x03DDEE3E` | id | Return 0. Record the start. | Callers pass ids such as `0x2000`. | TENTATIVE |
| `0x03DDE35A` | id, flags | Return 0. Record the query. | `0x03C826D0` and `0x03CA9FDE` treat nonzero as failure. | TENTATIVE |
| `0x03DDE72C` | callback, id | Return 0. Reject a null callback or id. Record the bind. If the scheduler or callbacks have started, spawn the bound noreturn handler as a task; otherwise queue it until then. | `0x03D0E152` binds `0x03D0823E` to 20480; that handler later receives the type-1 buffer submitted to 20480. Callers treat nonzero as failure. | TENTATIVE |
| `0x03DDE2E6` / `0x03DDE3D8` / `0x03DDE95E` | none | Return 0. | Ready/open path. | TENTATIVE |
| `0x03DDA0AC` | token | Return the token. | Single caller `0x03C02AA6`. | TENTATIVE |
| `0x03DDA0B8` | token byte | Return the token. | `0x03C02AAA` stores the result as a byte at `0x03046674`. | TENTATIVE |
| `0x03DDA0C8` | handle, index, callback | Return 0. Record the bind. | `0x03C02AB4` calls this as `(handle, 1..3, callback)`. | TENTATIVE |
| `0x03DFD800` | profile header and payload | Return 0. | `0x03C220C4` calls descriptor `+0x30`. Pixel upload remains UNKNOWN. | TENTATIVE |
| `0x03DFDE76` | mode byte | Return the same mode byte. | `0x03C18606` feeds the result to `0x03DDE944`. | TENTATIVE |
| `0x03DFDFF0` | status | Return the same status. | `0x03C18630` feeds the result to `0x03C1DB2C`. | TENTATIVE |
| `0x03DFD810` / `0x03DFD820` / `0x03DFD830` | none | Return 0. | Descriptor hook slots. | TENTATIVE |
| `0x03DFD850` / `0x03DFD860` / `0x03DFD8C0` | none | Return 0. | `0x03C28904` ignores the result. | TENTATIVE |
| `0x03DFD870` / `0x03DFD890` | out | Store `0x03DFD900`, return length 0. | `0x03C22266` / `0x03C222B8` send the returned length. | TENTATIVE |
| `0x03DFD880` | x, y, out | Store `0x03DFD900`, return length 0. | `0x03C221EA`. | TENTATIVE |
| `0x03DFD8A0` / `0x03DFD8B0` | arg, out | Store `0x03DFD900`, return length 0. | `0x03C2234E` / `0x03C222EA`. | TENTATIVE |

A zero-length panel command lets native `0x03C1F1DC` succeed without
invented LCD controller bytes. Pixel payloads still travel through that
serial path.

## Companion virtual data

HLE alone is not enough to rebuild the current boot. The missing window
also held factory, panel and config data.

The virtual factory directory is mapped at `0x03DF9000`/`0x4000` with root
`0x03DF9810`. Records are 4-byte aligned `[next:u32][tag:u16][type:u16]`.
Tags `0x10`/`0x11`/`0x12` keep the compiled `0x1002` tables from the dump
and add matching `0x1001` payloads. Other boot and storage tags are
provisional `0x1000` records. Notable provisional fields:

- tag `0x16` field 0 = 0, field 1 = 1, so `0x03C0DC02` takes the formatter path
- tag `0x14` byte `0x17` = 0
- tag `0x1A` fields start `04 01`
- tag `0x30` field `0x1F` = 1
- tag `0x13` remains zeros, so panel byte `0x0304C788` stays 0
- tag `0x19` fields point at provisional clock tables after the last record

Panel descriptors at `0x03DFD1F4`, `0x03DFD1AC`, `0x03DFD11C` and
`0x03DFD0D8` hold the stub pointers listed in the overview. Config
`0x03DF8000` is mapped read-only zeros. Native `0x03C18550` takes a
documented failure path when the `0xAA55` magic at `0x03DF800C` is absent.

## Unimplemented callers

These addresses appear in native callers and are not in the service map.
A fetch traps.

| Address | Observed callers | Current status |
| --- | --- | --- |
| `0x03DDF596` | `0x03C086CA` and others | Not implemented; boot has not trapped on it yet |
| `0x03DE0558` | `0x03D0814E` with leftover `20480`/`20481`; `0x03C19132` and `0x03C1AAB4` with ids 4100/4101 | Implemented as return 0. `0x03D0814E` treats nonzero as failure, then receives 20480. Side effects remain UNKNOWN |

Any other high-window address also traps. A rebuild should add a service
only after the caller ABI is established from this dump.
