# OT-311 runtime discoveries

## 2027-01-01 — native reset through missing high image

**Image.** Repair dump SHA-256
`3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579`, also
loaded from the original 7z.

**CONFIRMED.** CPU reset at PC 0 in ARM supervisor state fetches the alias of
the file-offset-0 vector table and enters `0x03C01198`. That handler writes
43 MMIO halfwords, including `0x06002898/0x0600289C=0xFFFF`,
`0x06000000=0x10` and the `0x06008000` block.

**CONFIRMED.** Scatter helper `0x03C25834` copies:

| Size | Destination | Source |
| ---: | --- | --- |
| `0x458` | `0x00000000` | `0x03C00000` |
| `0x9F0` | `0x03060000` | `0x03C01550` |
| `0xE8` | `0x00002B00` | `0x03C00458` |
| `0xB44` | `0x00003200` | `0x03C00540` |

The first store to the reset-visible low alias traps write-protect; the
emulator remaps page 0 to independent RAM and retries. After remap the four
copies match the source bytes. SP is `0x00003D7C`.

**CONFIRMED.** Thumb code at `0x03C0140C` calls `0x03C1CD7A`, which reads
halfwords `0x06000818`, `0x0600080C` and `0x060080D4`. CPSR is `0xF3`.

**CONFIRMED.** Later native execution reaches `PC=0x03DFC248` with
`LR=0x03C1DC0F`. That address is outside the supplied dump.

**Disproved.** Treating the repair dump as a complete 2 MiB image, or padding
the high window with `FF`, lets the CPU fetch garbage. The supported policy
is a diagnostic stop.

**Disproved OT-715 analogy.** OT-715 vectors sit at file `+0x200000` and use
eight identical `LDR pc,[pc,#0x18]` opcodes. OT-311 vectors sit at file 0 and
the eighth opcode is `LDR pc,[pc,#-4]`.

**TENTATIVE.** TI925T/ARMv4T matches the observed ARM/Thumb boot and `BX`
interworking. Historical silicon remains UNKNOWN.

**UNKNOWN.** Whether a complete 2 MiB dump exists for this KJ155000 build.
Timer and interrupt delivery are recorded in the later 2027-01-02 notes.

## 2027-01-02 — native panel flush and first `ot311` frame

**CONFIRMED.** `0x03C221EA` rejects `x >= 0x60` or `y >= 9`. `0x03C1B680`
walks nine dirty spans and sends each span through `0x03C22372`. The page
buffer sits at `0x03000320` with stride 96. Visible height 65 sits inside
those nine pages.

**CONFIRMED.** Pixel bytes are written to serial FIFO `0x06009808`. After
the kick, `0x03C1F1DC` waits for status bit 11 or a 3-bit occupancy match.
A 96-byte row cannot match that occupancy field.

**CONFIRMED.** Keypad scan writes drive `0x06000824` and treats sense
`0x06000820` bits 6:0 `== 0x7F` as no key.

**STRONG INFERENCE.** The flushed clear is a 96×65 1-bpp frame. The first
captured image is the firmware clear, decoded through the `ot311` palette.

**TENTATIVE.** Auxiliary event `0x0600C314` returns idle zero. OT-715 uses
the same C300 bank as auxiliary serial; that analogy is not yet an OT-311
SIM identification.

## 2027-01-02 — ADC poll, service flag and idle wait

**CONFIRMED.** Native `0x03C1EEAA` polls serial command `0xEA` until status
bit 0 is set, then reads the result with `0xA8`. `0x03C1B172` expects that
ready bit to clear after the channel-2 result read. A failed poll reports
`0x1000400D` and later reaches the watchdog halt.

**CONFIRMED.** `0x03C183F6` calls `0x03DE0100(4100, request)` with word 16
and descriptor `01 00 01`. Service `0x03C0971E` receives queue `0x1004`,
requires type 0, and tests flag bit 4. After that receive it calls
`0x03C090EA` and waits again.

**CONFIRMED.** UI `0x03C088B0` receives a type-1 message with flags `0x10`
on queue `0x1009`. The UI loop acts only when the type is 2 or flag bit 0
is set, so it waits for a later message. The flushed frame remains the
firmware clear.

**CONFIRMED.** Startup `0x03C09686` also posts flag 1 to queue `0x1005`.
After 3000 quanta that message is still pending, and no task is blocked on
`0x1005`.

**TENTATIVE.** Idle `0xEA` ready, immediate conversion completion and sample
0 are virtual ADC inputs. `0x03DE0100` flag delivery is a provisional
library model. Buffer-shaped requests still publish only a handle.

## 2027-01-02 — IRQ, frame clock and timer walker

**CONFIRMED.** The copied IRQ stub at low `0x3C` reads inhibit peek
`0x060028C4`, then pending halves `0x060028A8/AC`, selects a source, and
calls handler table `0x3FD0+4*source`. Native reset writes mask-set
`0x06002898/9C=0xFFFF`.

**CONFIRMED.** Native `0x03C1627E` installs source-0 handler `0x03C16262`
and source-1 handler `0x03C1605A`, then writes `0x06006010=0x60` and
`0x06004008=1`. Source 1 reads `0x06004010`; bit 0 is the frame cause.
Source 0 reads `0x0600400C`; bit 3 calls `0x03C24246`.

**CONFIRMED.** Native `0x03C164BC` reconstructs
`1326*T1 + 51*((T3-T2phase) mod 26) + T3`. Native `0x03C178C0` wraps the
software copy at `0x297000`. Native `0x03C165D4` returns
`0x06006000 | (0x06006004 << 16)`. Native `0x03C1696E` writes
`0x06004008 &= ~1` while publishing a ring entry, so `4008.bit0` does not
gate the frame clock.

**CONFIRMED.** `0x03C15F10` installs source-19 handler `0x03C15E2C` at
`0x401C` and unmasks `0x80000`. Native paths write `0x060028B8=2` to
assert that software source. Handler `0x03C15E2C` writes `0x060028B8=0`
and, for queued type-2 records, calls `0x03DDEAC2`.

**CONFIRMED.** Timer walker `0x03C23DFC` runs after `0x0304C7ED` is set.
`0x03C24246` sets that byte and signals event `0x0304C7F4`. Timer task
`0x03C24052` waits on that event. Main-loop callback `0x03C08A82` sets
`0x03046AA8=1`.

**STRONG INFERENCE.** Pending reads return the masked pending bits. The
IRQ control block at `0x3FC4`, default handler `0x2F8`, per-source mask
`1<<source` and IRQ stack are HLE init for the missing library body.
OT-715 uses the same pending-half addresses; the OT-311 addresses above
come from this dump.

**TENTATIVE.** One abstract frame is advanced per machine quantum. The
physical frame period remains UNKNOWN. Packed T1/T2/T3 use the same
1326/51/26 structure independently observed in `0x03C164BC`.

## 2027-01-02 — serial, factory, NOR and panel path

**CONFIRMED.** LCD traffic uses serial FIFO `0x06009800/04/08/14`. Native
`0x03C1F1DC` writes TX while bit 15 is clear, then waits for status bit 11
or an occupancy match. Native `0x03C1F2E4` discards the command-phase RX
byte, then stores the response bytes. Empty FIFO reads return 0.

**CONFIRMED.** Factory lookup `0x03C098C2` walks a linked list whose root
literal is `0x03DF9810`. Records are `[next:u32][tag:u16][type:u16]` and
must be 4-byte aligned. A missing tag returns `0x10003420` after a
successful mutex unlock. Panel init `0x03C220C4` stores
`*sub_3C09CCE(0x16)` into `0x0304C788`. Display notify `0x03C22120` is
gated on that byte. The first flush still published through `0x03C1B680`
while `0x0304C788` stayed 0.

**CONFIRMED.** Descriptor window `0x03FA0000`, stride `0x10000`, count 2
accepts AMD NOR cycles: unlock `0xAA/0x55` at `+0xAAA/+0x554`, program
`0xA0`, erase `0x80` then `0x30`, block unlock `0x60/0xD0`, reset `0xF0`.
The second region unlocks erase at the first region base, so the window
shares one command state.

**CONFIRMED.** Keypad scan writes the drive table at `0x03C27580`
(`1e 1d 1b 17 0f ...`) to `0x06000824` and treats sense `0x06000820`
bits 6:0 `== 0x7F` as no key.

**TENTATIVE.** Virtual factory payloads, panel descriptor stubs, idle
keypad sense, serial completion before the next guest poll, and NOR
program/erase completion before the next guest read are labelled inputs.
OT-715 NOR and keypad addresses are sibling advice only where this dump
independently matches.

## 2027-01-02 — queues, callbacks and the current idle stall

**CONFIRMED.** Task 0 entry `0x03C1C68B` registers handlers through
`0x03DDEC6A(handler, queue)`. Registered bodies include UI `0x03C088B1`
on queue `0x1006`, service `0x03C0971F` on `0x1005`, and `0x03C183F7` on
`0x100A`. The registration queue is not always the receive queue: UI
binds and receives `4105`; service binds and receives `4100`.

**CONFIRMED.** Startup `0x03C09686` binds queue `4100` and sends flag
messages to queues `4106/4103/4104/4108/4105/4101` with masks
`2/4/8/512/16/1`. UI receive ignores type != 2 unless flags bit 0 is set.
Service receive requires type 0 and then tests flag bits
`1/2/4/8/0x10/0x200`. `0x03C185C0` acts only when the service-receive
type byte is 2. `0x03C029FC` treats type 0 as a flag message.
`0x03D67778` and `0x03D91570` require type 1 and a payload pointer.

**CONFIRMED.** After 3000–4000 quanta the UI task waits on queue `4105`,
the service task waits on queue `4100`, and flag 1 remains pending on
queue `4101`/`0x1005`. No task is blocked on `0x1005`. Service state
`0x03046AD3` remains 3. `0x03C090EA` ran after the flag-16 receive and
did not arm its timer because service byte `+35` was still 0. Draw helper
`0x03C0901A` requires service state 2. Ready byte `0x0304C7E5` remains 0.
Auxiliary serial wrote `0x0600C31C=768` once; no later C300 SIM traffic
was observed.

**CONFIRMED.** Firmware ASCII/UTF-16 search found no `SIM` warning phrase.
`OnInsert` at `0x03C4554E` and `text/x-vCard` near `0x03C55008` are not a
no-SIM screen identification. OT-715 no-SIM rendering after a native SIM
query is sibling advice only.

**TENTATIVE.** Callback registration starts the noreturn handlers as
tasks. Queue bind currently keeps the requested id as the receive key.
RAM-header sends publish the destination id into the empty handle cells
later read by `0x03DDFDE6` and `0x03DDFE0A`.

## Current known blockers

- No-SIM or other idle-screen content after the firmware clear
- Next UI message on queue `4105` with type 2 or flag bit 0
- Service progress past state 3, including the unread queue `0x1005` flag
  and the unopened channel behind `0x03C09578`
- Buffer-shaped `0x03DE0100` delivery for type-1 receivers
- Unimplemented later HLE `0x03DDF596`, if that caller runs. `0x03DE0558`
  currently returns 0
- Parked task 6 at `0x03DDA019`, and parked handlers `0x03DDE5A7` /
  `0x03DDE619`
- Tag `0x13` field `0x16` / `0x0304C788` still 0
- Auxiliary SIM serial beyond the idle `0x0600C314` read
- Host keypad contacts and one key-to-UI transition
- Durable NOR/NVRAM and a complete 2 MiB image if one exists
- Shared-window save-state slots; headless archives already restore the idle phone
- Labelled meaning of retained write `0x060028DC`, written as 3 by
  `0x03C1076E`
