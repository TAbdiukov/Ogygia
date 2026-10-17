# OT-756 native context construction and dispatch

This evidence concerns the supported external image SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are runtime addresses; original upper-ROM backing is recorded
separately in [reset evidence](reset-evidence.md). All offsets are hexadecimal
and all ranges have exclusive ends. Binary confidence and observed execution
coverage remain separate.

## Native context blocks and register frames

**CONFIRMED — BINARY:** native pool initialization uses 50 blocks of `0x40`
bytes in `[0x1A3C,0x26BC)`. The live pool descriptor is at `0x660`: base at
`+0x00`, count at `+0x04`, stride at `+0x08` and free head at `+0x0C`.
Copied configuration supplies scheduler-extension offset `0x2C` through
`0x32DC`. Each context therefore has a `0x2C`-byte header followed by a
`0x14`-byte scheduler node. Observers validate the initialized pool fields;
they do not infer a context from an arbitrary nonzero pointer.

| Header offset | Instruction-established field |
| --- | --- |
| `+0x14` | Saved register-frame SP |
| `+0x18` | Stack allocation base used by the new-context builder |
| `+0x1C` | Stack byte extent |
| `+0x28` | Byte describing whether stack storage was supplied externally |
| `+0x29` | Context flags byte |
| `+0x2C` | Scheduler node start |

Within the scheduler node, `+0x00/+0x04` hold ready-list links, `+0x08`
holds priority, `+0x0C` links pending admissions and `+0x10` holds runnable
state. Native creation validates priorities through `0x32`; the bootstrap
context receives `0x33`. Physical CPU modes and the RTOS product name are
not inferred from these priority values.

**CONFIRMED — BINARY:** creator `0x03B80FD8` obtains a block, clears the
header, obtains or accepts stack storage, initializes its scheduler node, then
calls `0x03B80604`. That builder writes the supplied entry pointer to the
first stack word and constructs a frame at
`stack_base + stack_bytes - 0x28`. The frame contains ten words:

| Frame offset | Restored register / initial value |
| --- | --- |
| `+0x00` through `+0x14` | `r4` through `r9`, initially zero |
| `+0x18` | `r10` / SL, initially stack base |
| `+0x1C` | `r11`, initially zero |
| `+0x20` | `r12`, initially zero |
| `+0x24` | LR, initially odd trampoline pointer `0x03B80EE1` |

The frame size is `0x28` bytes. Earlier investigation messages used bare
decimal offsets 20/24/28 for the header and 24/36 for frame fields. Their
unambiguous hexadecimal equivalents are header `0x14/0x18/0x1C` and frame
`0x18/0x24`; they must not be reinterpreted as header `0x20/0x24/0x28`.

## Separate observation boundaries

The ignored passive harness installs observers before original reset. It
records these events independently, retaining original code/literal identity,
execution state, pool/frame bounds, CPU context and work counters:

| Boundary | What the observation can establish |
| --- | --- |
| `0x03B80138` | Native publication of the bootstrap current-context pointer |
| `0x03B80FD8` | Context-create API entry and output/caller locations |
| `0x03B80604` | Entry to the native frame builder |
| `0x03B81084` | Builder has returned; completed header/frame can be checked before runnable admission |
| `0x03B80E30` | Native runnable-admission entry, not completed enqueue |
| `0x03B80EA4` | Pending-head publication at `0x67C` has completed |
| `0x03B8097A` / `0x03B80988` | Native ready-list tail/head links have completed |
| `0x03B80F0C` / `0x03B80F14` | Switch request and completed current-context publication at `0x2D30` |
| `0x03B80F22` | Old-SP output pointer and new saved-SP arguments are ready |
| `0x03B69FD4` | Native ARM register restore has completed, before its final `BX lr` |
| `0x03B80EE0` | Actual entry to the initial context trampoline |
| `0x03B80EEE` | Native code has loaded the entry pointer from the current context's stack |
| Dynamic entry and next instruction | Native `BX r0` reaches the saved entry; the next observation is recorded separately from pre-instruction entry |

The harness installs the dynamic entry observer at the completed-frame
boundary, before enqueue. It also matches the creator's later public return
separately. Native admission can switch to a higher-priority context before
that public return, so waiting for the API return to install entry observation
would miss a valid first dispatch.

**CONFIRMED — BINARY:** `0x03B80F0C` passes old-context `+0x14` as the
saved-SP output and the new context's saved SP in `r1`. The original bridge
`0x03B69FC0` enters ARM code at `0x03B69FC4`, which pushes `r4..r12,lr`,
stores old SP, loads new SP, pops those ten registers and executes `BX lr`.
This callee-saved frame contains no CPSR/SPSR slot. Exception state remains
a separate CPU/IRQ contract; it must not be manufactured from this frame.

The initial odd LR reaches `0x03B80EE0`. Its native lock-release call can
itself schedule work before the trampoline loads the saved entry and reaches
`BX r0` at `0x03B6AD80`. Entering the trampoline, reaching the saved entry,
and running an application are distinct observations.

## Corrected API and idle-hook interpretations

**CONFIRMED — BINARY:** `0x03B81148` validates a context handle, can return
its priority, and can apply a priority update bounded through `0x32`.
It is not evidence of starting, resuming or dispatching a task.

**CONFIRMED — BINARY:** `0x03B8057C` calls `0x03B5D59E`, whose sole
instruction is `BX lr`, then returns. The kernel loop through that hook is
not a scheduler dispatcher in this image. Actual selection/admission paths
include `0x03B80278`, `0x03B803A0` and `0x03B80E30`, converging on
`0x03B80F0C` when a context switch is required.

The kernel creates its bootstrap current context before calling platform
initialization through `0x03B5D5AE` / `0x03B48830`. That bootstrap publication
does not establish a constructed application frame. The kernel's later explicit
creation supplies saved entry `0x03B7FE1D`; that original entry runs another
initializer interval and retires itself. It is not identified as a GUI/Home task.

## Original-reset observation 001

**CONFIRMED — NATIVE RUN WITH HLE:** ignored run
`m3-context-observation-001/` starts at original reset with source `0x10`,
held startup contact and 32 virtual raw ticks per returned CPU opportunity.
Its executable/test fingerprint is
`e7977e5fe31d6a69f99bdd7593ffefd7d3133462fe7ff4dee3fd430d272b0da7`;
the fingerprint remained unchanged during execution.

The observer records one bootstrap publication at `0x03B80138`, current
context `0x1A3C`. At that boundary the header's saved-SP and stack-base fields
are both zero and its stack-byte field is `0x400`. It is explicitly classified
as bootstrap, without treating copied vectors at address zero as a task frame.
The historical raw snapshot is preserved; a later observer correction removes
that misleading derived-frame interpretation.

No context-create entry, completed new frame, enqueue, context restore,
trampoline or saved-entry event occurs before this run's strict stop. After
2,492 quanta and 2,423,039 pre-instruction entries, guarded byte copy stops at
`0x00010E8E`, LR `0x03B729FB`, SP `0x291C`, CPSR `0x40000033`:
`r0=0x030025D0`, `r1=0xFFFFFFFF`, `r2=0`. The zero-count import contract
was unsupported on that tree. Exit 1 is a diagnostic stop, not an M3 pass.

The first lower-NOR import metadata was also **NOT OBSERVED**: the production
code hook stopped Unicorn before a later observer hook ran. No flash mode or
ownership is inferred from a later state. The corrected ignored wrapper observes
metadata before the production hook and awaits a separately recorded run.
Both observer versions and hashes remain with their own run records.

## Original-reset observation 002

**CONFIRMED — NATIVE RUN WITH HLE:** `m3-context-observation-002/` repeats
original reset with the corrected metadata hook, source `0x10`, held contact,
32 virtual raw ticks per CPU opportunity, fresh read-only NOR and a 10,000-quanta
budget. The executable/test fingerprint before and after is
`aaef77e86ce2cffcf1423eb37f83c6a382c24cf7800c2ede0a9a9eb6544f4bc7`.
Its independently captured observer script has SHA-256
`7d7e700b27156adb8d5d5be9166a4fd657867555103c0ea1659242f72559afc3`.

This run reaches native startup admission and `LCD_STARTUP_FRAME`, including
all 20,480 native-written GRAM pixels and panel-on retirement. Its captured
128×160 logical surface contains the Alcatel startup wordmark and website,
under the LCD's explicit virtual projection policy. Physical panel wiring/orientation remain unknown;
the capture does not establish Home or a created application task.

Only the bootstrap current-context publication is observed. There are no
context-create, completed new frame, enqueue, switch, trampoline or saved-entry
events before the next strict import stop. The observer reports no diagnostic
errors. After 2,493 quanta and 2,423,059 pre-instruction entries, byte-copy import
`0x00010E8E` stops at another zero-count caller: LR `0x03B72A3D`, SP `0x291C`,
CPSR `0x33`, `r0=0x030025D4`, `r1=0x030025D0`, `r2=0`. This caller/source contract
was unproved on that tree. Exit 1 is diagnostic, not M3 completion or an exhausted
budget. No NOR operation completed or remained pending, so this stop is unrelated
to the deliberately read-only storage policy.

The first lower-NOR import is now observed **before** production preparation:
`PC=0x00010E8E`, `LR=0x00013AAF`, destination `0x29A4`, source `0x0281FFF8`,
count 8. The original caller at `0x13AAA` matches raw offset `0xFD3006`.
At that moment flash is in ARRAY mode, command phase/address and pending operation
are absent, no guest device transaction is active, and the library's NOR owner
is the live machine flash. There are 68 lower-NOR import candidates; only this
first bounded metadata record is retained, without inferring later transaction
states. Run manifests, bounded traces, observer record and `lcd.png` are ignored
runtime evidence.

Static instruction/span evidence is ignored under
`hle-investigation/m3-context-evidence.json`; the reusable diagnostic wrapper
is `hle-investigation/observe_m3.py`. Neither is a runtime dependency. Context
creation, dispatch, native IRQ/timer wake, Home and applications remain separate
acceptance requirements; no scheduler HLE or guest-state injection is used.

## Original-reset observation 003

**CONFIRMED — NATIVE RUN WITH HLE:** `m3-context-observation-003/` starts
from original reset with source `0x10`, a held startup contact, 32 virtual raw
ticks per returned CPU opportunity and fresh writable NOR. Its executable/test
fingerprint remains
`51d85577d6cea212df72de1a364036947c64ee3080837da8e31180aacd33ec14`.
The unchanged observer script has SHA-256
`7d7e700b27156adb8d5d5be9166a4fd657867555103c0ea1659242f72559afc3`.

This run exhausts its 10,000-quanta budget with exit 2 after 10,000,000
requested instructions and 3,561,120 pre-instruction entries. Guarded imports
complete 7,507 calls and 177,643 copied bytes. Only the bootstrap context
publication is observed; no new context frame, enqueue, dispatch, trampoline,
saved entry or native IRQ delivery is established. The same native startup
image remains visible; this is neither Home nor a completed boot. No NOR write
completes or remains pending, and no delta file is written.

**CONFIRMED — BINARY AND NATIVE RUN:** the final PC `0x13AAE`, LR `0x13AAF`
is the instruction after a completed eight-byte lower-NOR import in copied
wrapper `[0x13A9C, 0x13AB8)`, backed by raw `[0xFD2FF8, 0xFD3014)`.
The original next instruction is `MOVS r0,0`; this wrapper discards the import's
status before returning. The last 31 imports advance by eight bytes through
`0x029C0188` through `0x029C0278`, into stack destination `0x29B4`.
Native scan registers identify logical block `0x18`, mapped physical block
`0x0E`, and header index `0x4F`. A nonmonotonic physical block order follows the
native logical-to-physical map; it does not by itself identify a loop defect.

**CONFIRMED — BINARY:** the scan entered at `0x03B707A4` advances its header
index at `0x03B710DE`, bounds it against `0x3FFF` slots at `0x03B710EA`, and
terminates a block when `(header_byte_at_0x6 | 1) == 0xFF`. It advances the
logical block at `0x03B71114` and compares against the descriptor's physical
block count minus one at `0x03B71120`. The supplied native descriptor specifies
`0x36` physical blocks of `0x20000` bytes. Static header/trailer metadata
contains `0x35` valid logical blocks and 6,718 header reads including erased
terminators. The observed position accounts for 3,316 of those reads, leaving
3,402 in this pass. This bounded metadata analysis does not dump file payloads.

**STRONG INFERENCE:** the final native scan is making finite progress; the
captured tail does not indicate an HLE return-status or cursor loop defect.
A larger bounded run is justified to finish this pass, but cannot establish
what later firmware initialization requires. The trace retains only 100 import
events, while the summary retains the last 32; neither is a complete import
history. Ignored `fs-scan-analysis.json` records this distinction and the
calculation. A future comparison at the same natural budget boundary can
compare observable summaries and LCD RGB, but run 003 has no complete RAM or
banked-register hash for a claim of full-state equivalence.

## Original-reset observation 004

The host-only immutable backing cache passes the comparison proposed above.
On executable/test fingerprint
`a195d9675584e4aa0e0108b133dfb9d606b9a2cdc7d95a33af1c2a5b2a4c25bd`,
run 004 starts from original reset, captures the ordinary 10,000-quanta budget
boundary, and matches run 003's observed summaries and logical RGB exactly.
The comparison excludes CLI result/capture metadata and the isolated storage
path; it makes no full-RAM or banked-state equivalence claim. No guest state or
time is changed by capture. The same live machine then continues normally.

At 17,966 quanta / 17,966,000 requested instructions / 5,076,336 entries,
original Thumb SVC code reads halfword `0x0600E810` at `0x03B24E1E`,
LR `0x03B24E1D`, SP `0x2A2C`, CPSR `0x40000033`. This new unimplemented
transaction stops the run with diagnostic exit 1. The helper has completed
15,160 calls / 236,400 bytes, with 12,341 NOR-source candidates observed.
Only bootstrap-current publication is recorded; no regular context frame,
enqueue, native dispatch, IRQ entry or observer error is observed. Fresh
writable storage has no completed or pending NOR operation and no delta file.
The native startup logo remains visible. Source fingerprints before/after
match; no reset, manual PC entry or fixture is used between the prefix and stop.
Full reports remain ignored under `m3-context-observation-004/`.

## Original-reset observation 005

**CONFIRMED — NATIVE RUN WITH HLE:** on executable/test fingerprint
`23a2b8beb9e7c820b4b2e6951a4485b7f2596cac02323d3327cfb4991781edcd`,
run 005 naturally reaches the [external-port](external-port.md) unavailable
probe. Passive observations see the original error `0x11001020` return to
`0x03B48C5A`, its native call to `0x03B4790C`, and the following instruction
after that routine loads its own flag pointer. No return or PC is injected.
Those observations have matching original code identities and no observer error.

The run then stops at copied byte-import `0x10E8E`, LR `0x03B74CDD`,
SP `0x29C4`, CPSR `0x40000033`, with `r0=0x03008948`, `r1=r2=0`.
This caller's zero-byte contract is not implemented at this checkpoint.
Diagnostic exit 1 follows 18,067 returned quanta, 18,068,000 requested
instructions and 5,112,276 pre-instruction entries. The final failed request
is included in requested work but not returned quanta. Imports completed
15,238 calls / 243,965 bytes; 12,413 NOR-source candidates were observed.

Only bootstrap-current publication is observed; no initialized regular frame,
enqueue, switch, trampoline, saved entry or IRQ delivery is established.
Fresh writable NOR has no completed/pending operation or saved delta. The native
startup logo remains visible. This is progress through a native error path,
not completed M2/M3 or Home. The before/after executable fingerprints match;
bounded evidence remains under ignored `m3-context-observation-005/`.

## Original-reset observation 006

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`bc86c2fa95330ac60deeae045f1ce0768aaab937d7ff8caf0d4b7cb7784cf34d`
passes the pair-table boundary during original startup. Separate passive events
record the zero call at `0x10E8E`, virtual completion at `0x03B74CDC`, native
pointer-store retirement at `0x03B74CEA`, count-store retirement at
`0x03B74D02`, and native return to `0x03B2FC5E`. Allocation `0x03008948`
contains native pair `0x80000001 / 0x80010000`; owner count is 1.
The HLE supplies no allocation, table publication or pair/count store.

Observer script SHA-256 is
`fea5a035f5d4615ca3c88a6e8bcddb23102427c4ddeb7138707ca717fb80cfd3`.
Its span list checks the original pair body/pool and enclosing caller body;
the extra caller literal pool is checked by production HLE guards rather than
independently repeated in this observer. All recorded identities match and no
observer error is seen. The external-port native failure/continuation events
also recur.

The next strict stop is halfword store `0x06009800=0` at copied `0x1632A`,
LR `0x16327`, SP `0x29F4`, CPSR `0x40000033`. Live `r4=r5=0x03168314`,
`r6=r7=1`, and six earlier transmit-only transfers total 13 bytes. The separate
receive routine's data/cleanup protocol is outside that existing FIFO policy.
This is diagnostic **FAIL**, exit 1, after 19,436 returned quanta / 19,436,000
requested instructions / 6,410,559 pre-instruction entries. Imports complete
15,336 calls / 282,525 bytes, with 12,503 NOR-source candidates observed.

Only bootstrap-current TCB publication is observed. There is no regular frame,
enqueue, dispatch, IRQ or completed/pending NOR operation, and no saved delta.
The same native startup logo remains visible. This is not complete M2/M3 or
Home. Full evidence is ignored under `m3-context-observation-006/`.

## Original-reset observation 007

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged fingerprint
`14a9c5f9d87ccf8e2db5edd8b06db242ac18026258b0e69a141521485f3b1e04`
passes the [E0 virtual-error boundary](serial-evidence.md) naturally. Independent
events observe controller-reset retirement at `0x163F0`, native transport
return at `0x03B4A5B2`, wrapper return at `0x03B4A904`, and platform return
at `0x03B48D10`. All return values are zero. The original initialized output
stays zero, reply scratch is unchanged, pins/descriptor/global owner/clock retire
natively, and no host return or reply is injected. There is one completed error
and cleanup, with no pending error or token. Previous external/pair events recur.

The next receive entry is an unsupported F0 transaction, captured before its
halfword store `0x06009800=0` at `0x1632A`, LR `0x16327`, SP `0x29D4`,
CPSR `0x40000033`. The frame differs from E0: copied caller LR at `S+0x34`
is `0x03B4A5EB`; outer saved returns include `0x03B4A661`, `0x03B395D3`
and `0x03B48D33`. Its buffer is `S+0x38`, with native request byte `0xF0`.
This new context fails before a second device transaction is admitted.

Overall **FAIL**, diagnostic exit 1, follows 19,437 returned quanta /
19,437,000 requested instructions / 6,411,438 pre-instruction entries.
Memory imports complete 15,336 calls / 282,525 bytes; 12,503 NOR-source
candidates are observed. No observer error or IRQ entry occurs. Only bootstrap
publication is observed, with no regular frame/enqueue/dispatch. Fresh writable
NOR has no completed/pending operation or saved delta; the native logo is
unchanged. M2/M3 and Home remain incomplete. Captured scripts, bounded frames
and reports remain ignored under `m3-context-observation-007/`.

## Original-reset observation 008

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged fingerprint
`4084089a0e133a527dc9516b7f900d611f429114be930ec0ebc84b8195d2d38a`
passes the initial [F0 virtual-error route](serial-evidence.md). Separate passive
events record controller-reset retirement at `0x163F0`, transport return at
`0x03B4A5EA`, wrapper returns at `0x03B4A660`/`0x03B395D2`, native fallback
store retirement at `0x03B395F0`, and consumer return at `0x03B47CFA`.
All returns are zero; native output remains zero and reply scratch is unchanged.
Original `STRB` at `0x03B395EE` sets `0x031629D5` to 1. The host supplies
neither that store nor a peer reply/result. E0/F0 error and cleanup counts
are each 2; no token or pending error remains.

The next strict entry is EA, before copied `STRH` at `0x1632A` writes zero to
`0x06009800`: LR `0x16327`, SP `0x29CC`, CPSR `0x40000033`.
The full captured `0xC8`-byte frame has saved returns `0x03B4A5B3`,
`0x03B4ABA5`, `0x03B39583`, `0x03B47D19` and `0x03B48D33` at offsets
`0x34/0x3C/0x4C/0x5C/0x74`. Its output pointer at `S+0x38` is `S+0x54`;
the preserved output word is `0x0315F460` and saved loop count is 10.
The ordinary TX endpoint has completed seven transfers / 15 bytes, including
the preceding native resource-derived two-byte transfer. No EA response is
supplied; other contexts still stop diagnostically.

Overall **FAIL**, exit 1, follows 19,439 returned quanta / 19,439,000 requested
instructions / 6,413,367 pre-instruction entries. Imports remain 15,336 calls /
282,525 bytes, with 12,503 NOR-source candidates. Only bootstrap-current
publication is observed: no regular frame, enqueue, dispatch or IRQ entry.
There are no observer errors or completed/pending NOR operations or delta file.
The native logo is unchanged; M2/M3, Home and settings remain incomplete.
Captured scripts and bounded frames remain ignored under
`m3-context-observation-008/`. Full regressions remain deferred by the user.

## Original-reset observations 009 and 010

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`8bf6648b56a0fc82b81869e685fbd65137d25027ca271e46a65f559c6ea4f483`
passes the [finite serial-query route](serial-evidence.md). Original E0/F0 and
ten loop EA plus two later EA transactions fail through the bounded virtual
error endpoint without receiving payloads. Twelve separate EA candidates,
controller-reset retirements, transport returns, wrapper returns and consumer
returns are recorded. Native return values are zero, output bytes `0x60` and
`0x12` remain unchanged, and the original loop return and bit-three-clear branch
execute. The later native packet is `CE E0` from `0x0315F57B`; this resolves the
earlier neighboring-buffer assumption. All 14 attempts/errors/cleanups are
retired with no pending work or token. No guest result or cleanup is injected.

The next EA caller is outside that finite contract. It stops before halfword
store `0x06009800=0` at copied `0x1632A`, LR `0x16327`, SP `0x2984`,
CPSR `0x40000033`. Original blocks include `0x03B3962C`, `0x03B4AD36`,
`0x03B4ACD8`, `0x03B415F2` and `0x03B4AD70`. Its preceding ninth ordinary
TX is `CE F2`, from the same source but at a distinct native TX SP `0x2974`.
That transaction does not authorize another generic EA error response.

Run 009 preserves two observer diagnostics only at this new context: the
bounded stack capture allowed `0x100` bytes while its full platform extent is
`0x110`, and the finite observer tried to classify an out-of-scope thirteenth
EA candidate. Those errors do not invalidate the separate earlier return
events; they are not removed from the original report. No guest state was
changed by either observation.

Run 010 corrects only the ignored passive observer: the capture bound becomes
`0x200`, and unknown post-sequence candidates remain separately captured. It
starts independently from original reset on the same frozen code, profile and
fresh storage policy. There are no observer errors. Its complete observable
summary matches 009 after excluding only the isolated storage path. Neither
run contains complete RAM or all banked-register hashes, so this is observable
agreement rather than full-state equivalence.

The new terminal frame confirms saved returns at offsets
`0x34/0x3C/0x4C/0x64/0x94/0xA4/0xBC` of
`0x03B4A5B3/0x03B4ABA5/0x03B4AD7F/0x03B415FF/0x03B3EA9D/0x03B47D4B/0x03B48D33`.
The query word at `S+0x50` is native `0x03B4AC85`, and the result at `S+0x98`
is initialized to `0x03FF`. Arguments at `S+0x28/0x2C` point to `S+0x80/0x98`.
This is captured entry evidence, not a completed queued operation.

Both runs are overall **FAIL**, diagnostic exit 1, after 19,474 returned
quanta / 19,474,000 requested instructions / 6,448,397 pre-instruction entries.
Imports remain 15,336 calls / 282,525 bytes, with 12,503 NOR-source candidates.
Nine TX transfers total 19 bytes. Only bootstrap-current publication is observed;
there is no regular frame, enqueue, dispatch or IRQ. No completed/pending NOR
operation or delta file occurs; the native logo is unchanged. The implemented
E2/sample services have not been reached naturally. M2/M3, Home and settings
remain incomplete; full regressions stay deferred by user instruction.

## Original-reset observation 011

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`3e896ada3691a2e7674196eca52ecdae7045cde7ce9a1c1348eb078e05f186ca`
passes the first [queued-EA error route](serial-evidence.md). Separate passive
events observe the candidate, controller reset, transport/wrapper/consumer
returns, native tail advancement, result/flag stores, busy clearing and outer
returns at `0x03B415FE`/`0x03B3EA9C`. The original instructions clear the
halfword result and byte flag, advance tail to head and clear busy. The host
supplies no payload, result, queue store or return. All fifteen errors and
cleanups have retired; no pending error or discard token remains. There are
no observer errors, and previous E0/F0/twelve-EA boundaries recur.

The next original queued job remains unsupported. It stops before halfword
store `0x06009800=0`, copied `PC=0x1632A`, `LR=0x16327`, `SP=0x297C`,
`CPSR=0x40000033`. Its captured frame extends `0x118` bytes to the shared
platform extent. Saved poll return is again `0x03B4AD7F`, but outer saved
returns at `S+0x94/0xAC/0xC4` are
`0x03B4011D/0x03B47D5F/0x03B48D33`. Query word `S+0x50` is still
`0x03B4AC85`; the halfword result at `S+0x98` is `0x03FF`. Ring head/tail
are 2/1, full/busy 0/1, selected callback `0x03B4AC85` and control byte zero.
These raw bounded snapshots preserve the new context without authorizing it.

Overall **FAIL**, diagnostic exit 1, follows 19,476 returned quanta /
19,476,000 requested instructions / 6,450,409 pre-instruction entries.
Memory imports remain 15,336 calls / 282,525 bytes; no regular initialized
task, enqueue, dispatch or IRQ is observed. Fresh writable NOR has no
completed/pending operation or saved delta. The startup logo remains unchanged.
E2/sample startup, native Home and settings are unverified. Full regressions
remain deferred by the user. Run manifests, copied passive observer, bounded
stack/serial context and LCD capture remain ignored under
`m3-context-observation-011/`.

## Original-reset observation 012

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`393d2494297d7f269191b838fa08c239061485877765e485695750f0b98777e7`
passes both observed [synchronous query API callers](serial-evidence.md).
Each job has separate candidate, controller-reset, transport/wrapper/consumer
return, tail advancement, result/flag stores, busy clearing and public-return
events. The second return reaches `0x03B4011C`; the surrounding original
query routine returns at `0x03B48D32`. All sixteen error transports retire,
with no pending error, token or host payload/result/queue store. There are no
observer errors. Native E0/F0/twelve-EA and earlier pair/external boundaries recur.

The next strict boundary is a halfword read of `0x060068C0`, original Thumb
`PC=0x03B2BC78`, `LR=0x03B2BCA7`, `SP=0x2A34`, `CPSR=0x40000033`.
Its bounded `0x60`-byte terminal frame includes saved return
`0x03B48D91` at `S+0x0C`. This is evidence for the next board-service
investigation, not permission to make the aperture readable. Full platform
return and E2/sample remain unexecuted.

Overall **FAIL**, diagnostic exit 1, follows 19,515 returned quanta /
19,515,000 requested instructions / 6,470,958 pre-instruction entries.
Memory imports complete 15,361 calls / 282,684 bytes; 12,514 NOR-source
candidates are observed. Eleven ordinary TXs total 24 bytes. There is no
regular initialized task/enqueue/dispatch or natural IRQ. Fresh writable NOR
has no completed/pending operation or saved delta. The same native logo remains
visible. The separate controlled source-19 fixture is documented in
[IRQ evidence](irq-evidence.md); it does not change this run's coverage.
Manifests, copied passive observer, bounded terminal context and LCD capture
remain ignored under `m3-context-observation-012/`. Full regressions remain
postponed for this and the next milestone.

## Original-reset observation 013

**CONFIRMED — NATIVE RUN WITH HLE:** executable/test fingerprint
`077a64b57a19f6317f2a647af2c162f767c021e2b3136636c5b7279da9d74362`
reaches all eight separate [channel-configuration boundaries](channel-config.md).
Original instructions perform the nine configuration RMWs, release clock9,
obtain resource `0x180A` at `0x02FFDB39`, read its actual byte `0xFF`, clear
their RAM fields and return from the initializer. The original registrar then
creates handle2 and stores it at `0x031639A0`, with native callbacks
`0x03B2BC11/0x03B2BC09` in descriptor `0x03168324`. The wrapper returns
at `0x03B48D90`. These are separate observations, with no host RAM, handle,
callback or return injection and no observer errors. E800 retains the existing
external-port owner's value `0x80`; its completed probe history is unchanged.

The new strict stop is halfword write `0x06006010=0x60`, original Thumb
`PC=0x03B76A74`, `LR=0x03B76A71`, `SP=0x2A3C`, `CPSR=0x33`.
The bounded terminal frame is `0x58` bytes and includes saved platform return
`0x03B48DA1` at `S+4`. E2/sample initialization and the full platform return
remain unexecuted. The overall run is **FAIL**, diagnostic exit1, after
19,517 returned quanta / 19,517,000 requested instructions / 6,472,464
pre-instruction entries; completed instructions are unmeasured. Imports remain
15,361 calls / 282,684 bytes, with 12,514 NOR-source candidates. No natural
regular task, IRQ, NOR completion/pending operation or saved delta is observed.
The native logo capture has the same SHA-256 as012. Manifests, copied passive
observer, terminal context and LCD remain ignored in
`m3-context-observation-013/`. Full regressions remain postponed by the user.

## Original-reset observation 014

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`d5537495ec9445aacf0503ca8f1ee93924b0b431f96d5481859d3e0bc688f753`
passes all five [interrupt-setup boundaries](irq-setup.md): original entry,
first store, completed pair, native RAM clear and original POP return. The
host supplies neither IRQ causes nor the native RAM/return values. All eight
channel boundaries recur. Source11 initialization and command/sample now
complete naturally as [separate observed operations](platform-services.md#original-reset-continuation014),
with explicit virtual no-event/type1/payload0 inputs. No observer errors occur.

The next strict transaction is halfword write `0x06004800=0x11`, original
Thumb `PC=0x03BB9174`, `LR=0x03B4D31D`, `SP=0x29D4`,
`CPSR=0x20000033`. Its terminal stack capture is `0xC0` bytes. This is
an entry into another resource-driven configuration path, not proof that
its hardware transfer behavior works. The enclosing platform routine has not
returned and no new initialized task, native dispatch or natural IRQ occurs.

The overall run remains **FAIL**, diagnostic exit1, after 19,521 returned
quanta / 19,521,000 requested instructions / 6,477,115 pre-instruction entries.
Memory imports remain 15,361 calls / 282,684 bytes; eleven ordinary TXs total
24 bytes. E2 is `initialized` with18 writes/one discarded read; the sample is
`done` with one completion and no pending owner. Fresh writable NOR has no
completed/pending operation or saved delta. The native logo remains unchanged.
Artifacts remain ignored under `m3-context-observation-014/`.

The passive observer now copies each event's host metadata when captured.
The archived013 candidate ownership dictionary accumulated later pointer/handle
metadata by host reference; its separately timestamped resource and handle
events remain the execution evidence. This diagnostic correction writes no
guest state. Physical mappings/peripheral values remain virtual or UNKNOWN;
M2/M3, Home and native settings acceptance remain incomplete. Full regressions
remain deferred for this and the next milestone.

## Original-reset observation 015

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged fingerprint
`895e4576e3f9b6bb3ac53e3012062510cb13fc6ec07e626570fe6a5ad3069ea7`
passes all11 separate [window-configuration boundaries](window-config.md),
including native resource consumption, callback token0 in the original
five-record provider, guest state update, address-field stores and RMW.
The original enclosing platform and wrapper return atB5D5B4/B7FC7C.
No configuration transfer, IRQ, handler or application is called by the host.

The original creator constructs TCB`0x1A7C`, distinct from bootstrap`0x1A3C`,
with stack`[0x163C,0x1A3C)` and initialized frameSP`0x1A14`. Native direct
runnable-state publication and context switch occur before the creator's
public API returns. Original ARM code saves/restores registers, then the
trampoline reaches saved entry`0x03B7FE1D` and its next original instruction.
There is no pending-node or ready-queue enqueue event, public creator return,
natural IRQ or wakeup/resumption proof. These are separate coverage facts;
M3 acceptance remains incomplete.

Two passive intermediate guards have errors: `0x03B80F22` and`0x03B80EEE`
are four-byte Thumb BLs, while the observer expected two. Their full original
code identities and Thumb/SVC state match. The archived errors remain; do not
count switch-arguments-ready or saved-entry-loaded events in this run. Other
frame/restore/trampoline/entry guards are separate and pass. The future observer
corrects those exact widths and captures a bounded raw terminal stack when
execution has left the bootstrap stack. Run015 itself has no terminal-frame
capture because its old bootstrap-bound calculation no longer applies.

The strict stop is fetch-protected`0x02EF2F58`, Thumb SVC,
`LR=0x03B5D563`, `SP=0x19EC`, `CPSR=0x20000033`. It is backed by raw
`0x6F2F58` in lower NOR, not raw`0xEF2F58` or an invented address alias.
The original relative constructor table`[0x03C0141C,0x03C014C8)` contains43
entries; its final five point at this and four adjacent lower-code entries.
Bytes there decode as original Thumb code, but the current NOR device mapping
is not executable. Terminal ARRAY mode was not captured; zero completed NOR
operations alone cannot establish it. A future execute view must verify live
ARRAY mode and preserve bus-owned command/status semantics before execution.

Overall status is **FAIL**, exit1, after19,535 returned quanta /19,536,000
requested instructions /6,491,573 pre-instruction entries. The requested last
slice raised before returning; completed instructions remain unmeasured.
NOR has no completed/pending operation or delta, and the same logo remains.
Run artifacts are ignored under`m3-context-observation-015/`. This establishes
essential platform startup under named virtual/HLE policies and partial native
dispatch, not Home, completed M3 or settings. Full regressions remain deferred.

## Original-reset observation 016

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged fingerprint
`44a336ad8c3babca09f40332a50d27fb9fbb1222acd5702a13dbc12e6a376812`
passes all five final constructor-table entries through the
[protected original lower-NOR view](flash-execute.md). Each original return
reachesB5D562; the table retires atB5D56E and returns toB5D584. The first
entry is table index38 atC014B4, not index0 of the43-entry table. Live NOR
ARRAY/no-phase/no-pending state is captured at these entries. Native vtables
are02EF3354/02EF3368; geometry bytes at033C12D4 are8000a00011000000.
All object initialization, calls, stores and returns execute as instructions.

The observer records22 initialized new contexts,22 native runnable-state
publications,41 ready-queue entries, one head link,40 tail links and21 public
creator returns. Two original switch/save/restore/trampoline/saved-entry paths
pass their guards. Both corrected Thumb-BL width guards pass; there are zero
observer errors. The context registry retains22 entry/frame identities.
The first256 detailed event snapshots are archived; after that limit, guarded
aggregate counts and the registry continue, so later events lack full individual
snapshots. The first creator remains unfinished because its dispatched task
has not returned to that caller. There is no natural IRQ or task wake/resumption
proof. First native task execution and queued task creation do not complete M3.

The next fault is original Thumb byte-copy store at `0x03FCBC62`, writing7A
to unmapped033FE000 with r0=033FE000/r1=02FF8000/r2=1608/r3=0,
LR03CD75CD/SP0314E290/CPSR80000033. A passive128-byte terminal RAM
snapshot is retained, explicitly labelled incomplete stack ABI. The destination
lies beyond the observed main scatter RAM end033CEBB8. Its physical role,
authorized extent and lifetime require a separate mapping investigation;
there is no new RAM aperture or substituted copy result in this run.

Overall016 is **FAIL**, exit1, after19,560 returned quanta /19,561,000
requested instructions /6,516,253 pre-instruction entries. The last requested
CPU call raises before its quantum retires; completed instructions are unknown.
The native logo SHA-256 remains
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
There is no completed/pending NOR operation, saved delta, execute-view repair
or retry. Artifacts remain ignored under`m3-context-observation-016/`.
Home, timer IRQ/wakeup, gameplay and durable native settings remain unproved.
Full regressions remain deferred for this and the next milestone by the user.

## Original-reset observation 017

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged fingerprint
`1c5c84a45f1bd1c05e9e51f6cdd3b5a9d8c3a09f18170e961fbe9bb596eae69b`
completes the original `0x1608`-byte copy into
[independent runtime RAM](runtime-overlay.md). Original loader entry,
copy arguments and actual return atCD75CC are separate guarded events.
The copied SHA-256 is
`1e2d17f1ca4dc181af7d2470176d6634d3ffa263b6b415567b053c88b257db51`,
matching the lower-NOR source. There is no host copy or transformed-code output.
All22 task frames,41 queue entries/links and two native dispatches recur.
The future detail cap is1024; this run retains399 events with zero errors.

The new strict stop is the missing-ROM copy veneer10E8E, Thumb SVC,
LR03CEEA9F/SP0314E198/CPSR33. Its actual zero-length arguments are
r0=0314E234 (S+9C), r1=0314E1B8 (S+20), r2=0, r3=0400E769;
r4=r6=8, r5=0314E218 (S+80), r7=0314E1B0 (S+18).
The final two retired imports are the original updater's8-byte block fill at
CEEA6A and compression's64-byte working copy atCEE992. The original finalizer
pads to56 bytes, adds eight bytes, compresses the full block, then unconditionally
reaches its zero-byte tail copy. This is a real unavailable library contract,
rather than evidence that metadata or a task was manufactured.

No transform record retires, no generated RAM entry executes, and M3 remains
partial with no natural IRQ/wake/resumption. Overall017 is **FAIL**, exit1,
after19,981 returned quanta /19,982,000 requested instructions /6,872,953
pre-instruction entries; completed instructions are unknown. Memory imports
total15,494 calls/287,551 bytes. The logo is unchanged and no NOR operation
completes or remains pending. The archived terminal snapshot is128 bytes;
it does not cover the whole outer frame. A separate explicitly controlled
loader fixture captures its full frame after the same strict stop. The run and
its limitations remain ignored under`m3-context-observation-017/`.

## Original-reset observation 018

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`ec730b7ee0136886f419ecc96d7c7461c47d52beb8527ce5074d8e7e4e242aa7`
completes the original full copy into [independent runtime RAM](runtime-overlay.md),
then all four native hash/finalizer/transform routes and the loader return.
Each missing-import zero tail completes under the
[v6 owned no-op contract](rom-library.md#native-hash-finalizers-zero-byte-tail).
The four candidate/completion pairs preserve the full captured frame and CPU
apart from the existing virtual status-zero/return ABI. Four native updater
POPs and four finalizer returns are separate observations, with20 original
one-byte digest stores per finalizer. No host digest, transform result, task,
queue operation or return is supplied.

At each transform retirement, original `0x03CD76E2` has exhausted the native
count and both source/destination cursors have advanced by that count. The
four retired sizes are `0x502/0x734/0x44/0x490`. The final original loader POP
returns to `0x03B48632` with its entry SP restored. The transformed full-block
SHA-256 is
`4d4f876a5436d870d1e15767359eeee8fc1cd16d99e4e86f90f1b50de20a7cf5`;
raw bytes and per-range snapshots remain ignored runtime evidence. No
generated-code veneer, generated entry or its following instruction is
observed. Those execution stages remain **NOT_RUN**.

The observer records32 distinct initialized new TCBs and32 direct runnable-state
publications. Native ready-list processing produces61 entry observations, one
head-link store and60 tail-link stores, including repeated priority/admission
operations. These are not61 distinct tasks. The head path may enqueue the
alternative node selected by the original code, including the bootstrap node;
it need not be the argument at that invocation's entry. There are31 returned
creator calls, four original switch/save/restore/trampoline/saved-entry paths,
four separately observed following instructions and two native ready-queue
selector entries. The first creator remains unfinished after dispatching its
task. Native pending-list publication, natural IRQ and task wake/resumption
remain unobserved, so M3 is still partial.

All544 detailed events fit below the1024-event bound, with zero observer errors.
The copied observer, source identity before/after, ordinary run manifest,
bounded terminal frame, traces and native LCD capture remain under
`artifacts/devices/alcatel-ot756/m3-context-observation-018/`. The observer's
pre-instruction import candidate correctly retains last executed instruction
`0x10E8C`: the intercepted BX at `0x10E8E` does not execute or enter the
machine's instruction counter. Its completed no-op is checked separately.

The next strict stop is the existing copied-scatter destination exclusion for
the original copy8 veneer, Thumb SVC `PC=0x10E8E`, `LR=0x23BE5`,
`SP=0x03150CE0`, `CPSR=0x33`; arguments are destination `0x033CB780`,
source `0x02FFDC50`, count2 and target register `0x0400E769`.
The destination lies in the copied range `[0x033C9958,0x033CEBB8)`;
that exclusion alone does not establish executable content at this location.
The128-byte terminal frame is explicitly an incomplete ABI capture. No later
copy completion, generated-code entry, Home or settings result is inferred.

Overall018 is **FAIL**, exit1, after21,702 returned quanta /21,703,000 requested
instructions /8,360,073 pre-instruction entries; completed instructions remain
unmeasured. Memory imports total15,935 calls/302,607 bytes. Fresh writable NOR
has zero completed operations, no pending operation and no saved delta.
The native logo PNG remains
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Full regressions remain deferred for this and the next milestone; current
packaging is NOT_RUN. Component acceptance is limited to the native copy,
hash-finalizer and transform/return stages documented here.

## Original-reset observation 019

**CONFIRMED — NATIVE RUN WITH HLE:** unchanged executable/test fingerprint
`dff3431502ba4c9dae1f9cb0304d16b860ab4af8d2ef37bee7e4e1c362e14b6c`
passes the two [owned initialized-data imports](copied-data.md). Each has four
separate observations: pre-import candidate, bounded HLE completion, actual
checked-wrapper POP return and actual helper POP/initializer continuation.
Selectors311F/3120 use sources02FFDC50/02FFDC52 and destinations033CB780/
033CB784, two bytes each, at the original import caller23BE0. Both imports use
SP03150CE0. Their consumed frames, complete register snapshots and original
code identities are retained before the production guard.

The original descriptor is now observed: handle11 selects0316367C, with
tag31, positive reference byte1, narrow index flag0, data base02FFDBC0 and
index table02FFDBC6. The opaque upper half of the handle word remains0315.
Descriptor bytes are unchanged across each operation. Source NOR is ARRAY
with no command phase or pending operation at both candidates. The original
checked wrapper returns toC84518 with SP=S+8; the helper POP returns to
C83A74/C83A88 with SP=S+20. The host supplies no handle, pointer-getter result,
reference count, native flag or return from either original wrapper.

The two fields already equal their source values before the imports. The
observations establish guarded calls and completion under the v7 byte-copy
policy, with four accounted bytes; changed-data write semantics are separately
proved by focused fixtures. They are not evidence of new display pixels or
whole table/subsystem initialization. The original018 strict failure remains
unchanged as historical evidence.

There are34 distinct initialized new TCBs,34 runnable-state publications,
65 ready-queue entry observations, one head/64 tail link stores,33 public
creator returns and five native ready-queue selector entries. Seven native
switch/current-publication/ARM save-restore/trampoline/saved-entry-loaded
paths pass their guards. Only **six** saved entries and six following
instructions execute. The seventh loaded pointer is02EEF535 for TCB1BFC;
the protected-NOR fetch guard stops at02EEF534 before that instruction can
execute or reach the entry observer. Do not call these seven executed tasks.
The first creator remains unfinished. Natural pending-list publication, IRQ,
task wake/resumption and generated-RAM execution remain unobserved; M3 is partial.

All606 detailed events fit below the1024-event limit, with zero observer errors.
The earlier full RAM copy, four hash finalizers/80 native digest STRBs, four
transforms, loader return and five lower-NOR constructors recur. No new
generated-code veneer, generated entry or following instruction is observed.
The bounded observer and its ordinary run manifest remain separate: the latter
retains generic no-task-dispatch-pass wording, while this observer proves only
the scoped paths above, not complete M3 acceptance.

The next diagnostic is protected fetch `0x02EEF534`, backed by raw `0x6EF534`,
width2, Thumb SVC `CPSR=0x20000033`, `LR=0x03B80EF3`,
`SP=0x03156350`. This address is on an existing protected lower-NOR page but
outside the eight admitted instruction intervals. Its entry is **NOT_EXECUTED**.
Terminal NOR ARRAY state was not captured at this new stop; source ARRAY at
the earlier two imports is a separate observation. The128-byte terminal frame
is an incomplete ABI capture, not a new execute-view contract.

Overall019 is **FAIL**, exit1, after21,808 returned quanta /21,808,000 requested
instructions /8,419,433 pre-instruction entries. Memory imports total15,992
calls/302,748 bytes, with12,680 NOR-source candidates. Fresh writable NOR has
zero completed operations, no pending operation or saved delta; execute-view
repair/retry state is empty. The native128×160 logo PNG retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Artifacts are ignored under`m3-context-observation-019/`. Component acceptance
is limited to the two owned fields and native checked/helper returns. Home,
games, durable settings, full regressions and current packaging remain unpassed.

## Original-reset observation 020

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged final
executable/test fingerprint
`709e756a471d4d129d5e7b6fbe12b2df26e93c6dc3d65ba941a6a9276d2723ad`
continues original reset with fresh writable NOR, startup source16/contact and
32 explicit virtual ticks per returned opportunity. The
[protected C000 view](lower-worker.md) supplies original NOR bytes in the exact
listed Thumb/ARM states. Native task allocation, queueing, switching, resources
and application/service instructions execute normally; no task/service return
is installed by the host.

The prior019 boundary is now crossed natively. Original task record5 selects
odd entry02EEF535, selectorC000; profile record26 reserves stack
[031553B8,03156358). TCB1BFC's native trampoline reaches02EEF534 with
SP03156350/LR03B80EF3. The pre-entry candidate is separate from02EEF536,
which proves the original PUSH retired and SP became03156348. The original
BL enters02EEF4A2, then02EF303C executes Thumb `BX PC` and reaches ARM
02EF3040. The ARM literal load retires at02EF3044 with ip03B7BEED; its
original BX reaches upper Thumb03B7BEEC. Native `MOVS r0,0` retires before
03B7BEEE and returns through original BX to02EEF4A8. Its condition flags
come from that native instruction, not a host successful-result override.
The original initializer POP returns to02EEF53A with SP03156348. Each of
these ten guarded observations occurs once, with original identity/state/route.

The next original readiness call does not return in020. Group/context return,
queue-loop entry and copied native receive/wait boundaries are also unobserved.
The completed initializer is therefore a narrower result than a completed
worker start-to-wait route. Binary identification of the remaining closure is
not runtime coverage; no callback, queue result, readiness value or wakeup is
forced to make progress.

The observer records37 distinct initialized new TCBs and37 direct runnable
publications. Native ready-list activity produces71 entry observations,
one head-link and70 tail-link stores; these are not71 tasks. There are36
public creator returns, seven selectors and nine switch/current-publication/
ARM save-restore/trampoline/saved-entry-loaded paths. **Nine distinct saved
entries execute and each has a separately observed following instruction.**
The observer admits each first entry only once; later visits are not counted
as new starts. No noninitial saved-frame resume event is recorded, nor is any
IRQ/wakeup causality inferred. The initial creator remains unfinished.

All672 detailed events fit below the1024-event cap, with zero observer errors.
The earlier five constructor returns, native RAM copy, four hash finalizers/
80 digest STRBs, four transforms/loader return and both owned copied-data
returns recur. No generated-RAM veneer/entry/next instruction is observed.
Native pending-list publication remains absent and natural IRQ entries/causes
are0; M3 remains partial. The ordinary CLI manifest's generic
no-task-dispatch-pass limitation remains archived unchanged; the passive
observer establishes only these scoped entries and initializer return.

The next strict stop is the original copied copy8 veneer:
`PC=0x10E8E`, `LR=0x15D2B`, `SP=0x03158CE8`, `CPSR=0x33`, Thumb SVC;
`r0=0x0300E4B4`, `r1=0x0304F4A0`, `r2=0`, `r3=0x0400E769`.
This caller's zero-count contract is unproved. No import effect/return is
supplied, and the128-byte terminal frame is labeled incomplete ABI. It does
not authorize another zero-count exception or establish a resource/task owner.

Overall020 is **FAIL**, exit1, after22,079 returned quanta /22,080,000 requested
instructions /8,475,057 pre-instruction entries; completed instructions are
unmeasured. Memory imports total16,228 calls/324,460 bytes with12,680 NOR-source
candidates. Fresh writable NOR has0 completed operations, no pending operation
or saved delta; protected-view repair/retry is empty. The native128×160 logo PNG
retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Ignored artifacts are under `m3-context-observation-020/`; the separate component
acceptance covers C000 entry, original interworking/zero-return instructions
and initializer return only. Readiness/wait/resumption, Home, games, durable
settings, full regressions and current packaging acceptance remain unpassed.

## Original-reset observation 021

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged fingerprint
`ee0fc0643c1611c0f59031b7e4ca7792787d06507b03d338a232688205035e84`
continues original reset under the recorded source16/contact/32-virtual-tick
profile and fresh writable NOR. The [owned directory prefix](directory-prefix.md)
uses a virtual no-op only at the original missing-memory import; enumeration,
native allocation/free, concatenation, outputs and scheduler remain instructions.

Two pre-import candidates at10E8E/LR15D2B use SP03158CE8 and count0. The first
has destination0300E4B4/source0304F4A0/outer030072E8, the second destination
0300F204/source03056CA4/outer03007400. Both full90-byte frames confirm
S88=outer, S8C=B2D8BD and S74/S78=outer+14/+2C. These words were not captured
in020;021 supplies new independent live evidence. Captures retain owner/profile,
directory record/count, pool bounds03002324..0312EEA8, class-owner pointers,
actual header/trailer words and20-byte descriptors before the production guard.
Both source allocations are live class23/capacity30720; both destinations are
live class12/capacity280, without making those classes an ABI restriction.

At15D2A, separate guarded completion events establish status0/return, one
additional import and zero written bytes, with captured registers/CPSR and
the full frame unchanged. Banked state is covered by separate fixtures, not
this native snapshot. The unexecuted import BX leaves last_instruction10E8C and the
instruction-entry count unchanged; its board-time opportunity remains distinct.
Original instructions load the temporary source into r0 and call free1B5A0.
At native return15D30, the actual allocated-header bit has cleared and descriptor
used count decreases1→0. After subsequent original append/publication, return
B2D8BC has SP=S+90, the original output pointer contains the destination and
native count is3 in both calls. Each of these five stages occurs twice; no
native free or output/publication return is called from the host.

The observer retains43 distinct initialized new TCBs and48 runnable-state
publications, including readmissions rather than five additional contexts.
There are84 ready-queue entry observations (one head/83 tail links),42 public
creator returns and20 selectors. Thirty original switch/current-publication/
ARM save-restore paths divide into21 first trampolines/loaded entries and nine
noninitial continuations. **All21 distinct first saved entries have separately
observed following instructions.** The nine noninitial resumes span eight
previously started TCBs; each native restored frame/BX reaches original
scheduler return03B80F26 with matching expected CPU state and a later instruction.
They are neither nine new task starts nor evidence of IRQ-caused wakeup.
The first creator remains unfinished; natural pending-list publication, IRQ
entries/causes and generated-RAM entry remain absent.

All980 detailed events fit below1024 without truncation, with zero observer
errors. The separate NOR-source candidate census totals12,697 without one
snapshot per candidate. Earlier constructors, RAM copy/hash/transforms,
C000 initializer return and the two copied-data returns recur. C000 readiness/
group/context returns and queue-loop/native wait are still unobserved.
The ordinary manifest retains generic no-task-dispatch-pass wording; scoped
passive first-entry/noninitial-resume evidence does not pass complete M3.

The observer changes its own phase metadata in pre-instruction hooks. Before
using it for future IRQ/wakeup acceptance, those transitions need an idempotent
protocol for an instruction interrupted/retried before retirement. Current021
has zero IRQ entries and zero observer errors, so this prospective limitation
does not negate its no-IRQ sequence. No guest state is changed by the observer.

The next diagnostic is protected fetch `0x02ED6D28`, raw `0x6D6D28`, width2,
Thumb SVC `CPSR=0x33`, `LR=0x03C4E8FD`, `SP=0x03150548`.
Its original instruction does not execute. Terminal NOR mode and complete
calling ABI are not captured; the128-byte frame is bounded diagnostic data,
not a recovered executable-page contract or permission expansion.

Overall021 is **FAIL**, exit1, after23,352 returned quanta /23,353,000 requested
instructions /8,849,541 pre-instruction entries; completed instructions remain
unmeasured. Imports total17,215 calls/416,141 bytes. NOR has0 completed
operations, no pending operation or saved delta; protected-view repair/retry
is empty. The native128×160 logo retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Artifacts remain ignored under `m3-context-observation-021/`. Component PASS
covers both owned zero-prefix imports and original free/publication returns.
M3 natural IRQ/wakeup, Home/game/settings, full regressions and current
packaging acceptance remain unpassed.

## Original-reset observation 024

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** final fingerprint
`7065aba2c26af0766058b997406dc11d6e6b212c1773de7fc43aee3f111da6a5`
continues original reset with fresh writable NOR/source16/contact/32virtualticks.
The [auxiliary configuration endpoint](aux-serial-config.md) supplies only its
explicit tentative virtual cold fields/BASE snapshot/discarded input. Native
gates, delays, RMW, RAM caches, callback registration and returns execute.

All29 accepted configuration transactions and14 independent native observations
pass with zero errors. The original helper caches A150/0300/A000/0100/8000
and consumed BASE snapshot0; separate081C retains8. Helper POP returns to
B45FE8, four original callbacks register, and outer POP returns toB3D768.
The component step29/done/ownerNone is recorded separately from those returns.
No ready/data/FIFO/peer reply/card/IRQ/power transition is supplied. Physical
function remains UNKNOWN and the virtual zeros are not recovered reset values.

There are43 initialized new TCBs,60 runnable publications including readmissions,
84 queue entries(one head/83 tail),42 creator returns,32 selectors and66 native
switch/save/restore paths. Thirty-three trampolines load saved targets, but
**32 distinct first entries and next instructions execute**. Thirty-three
noninitial resumes plus next instructions occur across22 started contexts;
they establish no natural IRQ wakeup causality. IRQ entries/causes are0;
generated-RAM entry and C000 readiness/wait remain unobserved.

Whole024 is **FAIL**, exit1, before target02EFA6FC/raw6FA6FC,width2 executes,
Thumb SVC CPSR20000033, LR03B80EF3/SP03158A90/r10=03158138. TCB23BC's
native stack is[03158138,03158A98), loaded odd entry02EFA6FD. This is not
a33rd executed entry. All1,414 detailed events fit below2,048 without errors.
Work is24,010 returned quanta/24,011,000 requested instructions/9,492,685
entries; imports17,236calls/418,866bytes. Fresh writable NOR has0 completed
operations/no pending/delta, and the native128×160 logo is unchanged.

Artifacts remain ignored under `m3-context-observation-024/`; archived observer
SHA-256 `da03aa3740637dc188f1e0705a31007b678514bb60540d1936f50a3993d1e969`.
The initial focused314PASS/19FAIL remains retained;62 affected checks pass on
this final tree, while278 existing risk checks passed only the initial5c958dd…
tree. No full333-case final-tree claim follows. Ordinary generic manifest
limits remain preserved; component PASS is bounded native configuration only.
M3/Home/game/settings/current packaging remain unpassed; full regressions deferred.

## Original-reset observation 022

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged fingerprint
`b749899d0f6b47f5bab3aa7d2807122226f02698d8ea284cebe0c8fe2a345358`
continues original reset with fresh writable NOR under the source16/contact/
32-virtual-tick profile. The [v3 lower initializer view](lower-initializers.md)
permits only the exact original code/state intervals. It supplies no new HLE
service, result, native object, handle or task routine.

Original task3001/TCB21FC calls3018,3019,upper301E,301A,301B and301C in order.
All six pre-PUSH entries have SP03150548, r10/stack-base03150180 and original
caller/bridge/code identity. Five original PUSH frames are18h bytes;301B's is10h.
Five pointer stores separately publish the passed object. Native POPs restore
SP03150548 and return through C4E8FC/C4E902/C4E908/C4E90E/C4E914/C4E91A.
Observed r0 returns are respectively032E6428/032E6418/032F29C0/032E6FD8/0/2.
The3019 route confirms the actual C823BC literal targetED4B1C; adjacentED6D56
is not called. At301C's after-store pointEE6260 the next instruction is an
original four-byte BL; its corrected width and byte identity pass.

The first3018 route has seven additional distinct observations: lower Thumb
bridgeEEB744, ARM entryEEB748, ARM literal-load retirementEEB74C, original upper
selector leafC83788, selector STRH retiredC8378A, native leaf returnED6D34 and
native handle-call returnED6D3C. The native selector local becomes3018 and the
slot-claim routine returns status0 with actual handle59. Earlier local residue
is not mistaken for a handle/result supplied by the host. The30 initializer
events are6 entries+6 PUSH+5 stores+6 returns+7 bridge/leaf/handle stages, all
retained with no observer error. Existing guarded memory primitives remain
separate; no original allocator, claim routine, diagnostic or return is replaced.

There are43 distinct initialized new TCBs and52 runnable-state publications,
including readmissions. Native ready-list processing records84 entries,
one head/83 tail link stores,42 public creator returns and24 selectors.
All42 switch/current-publication/ARM save-restore paths pass. Twenty-five
initial trampolines load targets, but **24 distinct first saved entries and24
following instructions execute**. Seventeen noninitial restored-frame resumes
and17 following instructions span13 previously started contexts, each reaching
original scheduler return03B80F26 with matching captured CPU expectation.
Those continuations are not new task starts or proof of IRQ-caused wakeup.
The first creator is still unfinished; natural pending-list publication and
IRQ entries/causes remain absent, as does generated-RAM entry. C000 readiness/
group/context returns and native wait remain unobserved; M3 is partial.

The25th loaded entry is odd02EC09D1 for TCB22FC, with stack
[03156D80,03157580) and restored SP03157578. Protected fetch at02EC09D0,
raw6C09D0,width2, Thumb SVC `CPSR=0x20000033`, LR03B80EF3, stops before that
first instruction executes or reaches the dynamic entry observer. Do not count
25 executed entries. Terminal NOR mode and complete new-task ABI are not
captured; the128-byte terminal frame is bounded diagnostic data, not another
permission/mapping contract.

All1136 detailed events fit below the new2048 limit, without truncation or
observer errors. The12,697 NOR-source candidates remain a separate counter-only
census. The022 observer adds host-only phase deduplication for repeated delayed
IRQ prehooks; current natural IRQ count is0 and provides no IRQ validation.
Its archived script SHA-256 is
`f50db11ebb8017d3c8dcaec2db88e7ac364171c473d4bdf570beb48cd8781af8`;
future ignored-harness changes do not alter this run. Prior native021 evidence/
limits and fingerprints remain unchanged. The ordinary CLI manifest's generic
no-task-dispatch-pass limitation stays archived; the passive observer establishes
only these scoped initialization/entry/continuation paths, not complete M3.

Overall022 is **FAIL**, exit1, after23,419 returned quanta /23,420,000 requested
instructions /8,911,010 pre-instruction entries; completed instructions remain
unmeasured. Memory imports total17,224 calls/416,577 bytes. Fresh writable NOR
has0 completed operations, no pending operation or saved delta; execute-view
repair/retry is empty. The native128×160 logo retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Ignored artifacts are under `m3-context-observation-022/`. Component PASS covers
the original3001 sequential initialization calls/returns under named policies;
Home/game/settings, natural IRQ wakeup, full regressions and current packaging
acceptance remain unpassed.

## Original-reset observation 023

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** final fingerprint
`e4ad64b398933d1aa150f492995b4aa3ea6195aecf9d8f7a5e52748b0b89b61d`
continues original reset with fresh writable NOR under source16/contact/
32-virtual-tick policy. The [v4 worker4002 view](worker4002.md) adds exact
original code/state intervals and no new HLE service or result endpoint.
The initial focused run's271PASS/1FAIL and one-case test repair remain separate
records; production source is unchanged and272 current selected cases pass
across those batches.

Native TCB22FC reaches saved entry02EC09D0 with original parent4000 registration
and profile30 identities, SP03157578/LR03B80EF3/r10=03156D80. Its original PUSH
retires at02EC09D2 with SP03157564; separate SUB retires at02EC09D6 with full
frame SP03157550. The original STRB publishes software byte11 at032F3658,
observed at the following four-byte BL02EC09DA. Initializer02EC0AA2 enters with
LR02EC09DF and pushes another8bytes, observed at02EC0AA4/SP03157548.

Original setup then enters group barrier03B5D382 with selector4002/argument0,
LR02EC0AD3 and SP03157548. Its original B6A0B4 call reaches indefinite wait
03B7FCB8 with r1FFFFFFFF/LR03B5D3CF/SP03157530. Each of these eight stages is
observed once with exact original-byte/state/previous-instruction guards.
The wait belongs to the group barrier, not the later receive loop. There is
no barrier/initializer return, status12 store, receive1B838 or lower-fill
candidate. The4002 entry/barrier-wait component passes; full initialization,
receive, wakeup and application role remain unproved. The existing strict HLE
caller guard has not yet been reached at ED1C4C.

There are43 distinct initialized new TCBs and55 runnable-state publications
including readmissions,84 ready-list entries(one head/83 tail),42 creator
returns and27 selectors. All51 switch/current-publication/ARM save-restore
paths pass. Twenty-eight distinct first saved entries and their next
instructions execute, matching all28 trampolines/loaded targets. Twenty-three
noninitial saved-frame resumes and next instructions occur across17 started
contexts, at original scheduler return03B80F26. These are not additional task
starts or IRQ-caused wakeups. The first creator remains unfinished. Natural
pending-list publication and IRQ entries/causes remain absent, as does generated
RAM entry. C000 readiness/group/context returns and wait remain unobserved.

All1,242 detailed events fit below2,048 without truncation or observer errors;
12,697 NOR-source candidates are a separate counter-only census. The023
observer fast filter changes host dispatch overhead, not guest state or time.
The archived script SHA-256 is
`409d940930e67e84fb6f8a10e07e2fc08e3e75a155294c59de2627096d9063ba`.
Its delayed-IRQ phase deduplication remains unvalidated by a natural IRQ because
the run has none. Earlier022's blocked-before-entry evidence remains unchanged.

Whole023 is **FAIL**, exit1, at halfword write06000800=0200,
`PC=0x03BB93A0`, `LR=0x03B45FE9`, `SP=0x0314C1E0`, Thumb SVC
`CPSR=0x33`. The bounded cold-power endpoint rejects this different original
context; it is not a native OFF or completed startup. The terminal128-byte
frame has unknown complete ABI. The new terminal timer snapshot records
stored configuration9000=83,9100=8,9108=FFFF,9110=1,9114=0,9200=83,
9208=FFFF,9210/9214=0, requested clock mask800/counter751168. Stored model
registers do not prove a timer has armed, expired or raised an IRQ.

Work is23,474 returned quanta /23,474,000 requested instructions /8,957,085
pre-instruction entries; completed instructions remain unmeasured. Memory
imports total17,233 calls/418,809 bytes. Fresh writable NOR has0 completed
operations, no pending operation or delta; protected-view repair/retry is
empty. The native128×160 logo retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Ignored artifacts remain under `m3-context-observation-023/`. The ordinary
manifest's generic no-task-dispatch-pass limitation is retained; this passive
observer establishes the named native entry/continuation/wait scope only.
M3 natural IRQ/wakeup, Home/game/settings, full regressions and current
packaging acceptance remain unpassed.

## Original-reset observation 025

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER, WITH ONE ERROR:** unchanged
fingerprint `ad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa`
uses the v5 original protected-tail execute view. Eight8001 stages are accepted:
entry02EFA6FC/PUSHretired02EFA6FE/fullframe02EFA700/listinit02EFAE06/
self-links02EFAE1E/listreturn02EFA704/heapreturn02EFA710/barrierB5D382.
They execute original instructions without task/return/ready replacement.

The following B7FCB8 wait observation fails its passive expected-SP guard.
ActualSP03158A58=entry03158A90-38, from worker20+barrierPUSH18; predicted
entry-40 was wrong. Binary review confirms actual behavior. Preserve025's
error and do not call the whole wait route PASS. Archived observer SHA-256:
`23b86e2a6d797585d1d1568f899b845d982918f9bb4812fcd01122f77b14274f`.
Guest summary/run manifest/observer document report **BUDGET_EXHAUSTED exit2**;
observer CLI also returns2. Outer tool exit1 is independently reproduced
PowerShell status propagation, not a result of the observer error. No strict
hardware-stop diagnosis follows. TerminalPC16122/LR16123/SP03157D78/CPSR33 is after
memory HLE, last copy031609A0←03048DC8/count5C. Advancing source offsets
support ongoing initialization, not a proven terminal wait or completed boot.

There are43 initializedTCBs,67 runnable publications,84 queue entries(one
head/83tail),42 creator returns,39 selectors,87 switch/restore paths and40
loaded/actually-executed first entries plus next instructions.47 noninitial
resumes plus next occur across31 started contexts, without IRQ wakeup proof.
All1,648 detailed events fit below4,096; the one observer error is retained.
NaturalIRQ/causes are0; generated-RAM entry and C000 readiness/wait remain
unobserved. M3 stays PARTIAL/BUDGET_EXHAUSTED.

Work is29,992 returned quanta/30,000,000 requested instructions/10,303,240
entries; imports22,878 calls/934,598 bytes. Fresh writable NOR has0 completed
operations/no pending/delta, repair/retry is empty and the native128×160 logo
is unchanged. Artifacts remain ignored under `m3-context-observation-025/`.
The351 focused checks pass on the same tree; full regressions are deferred and
current packaging/Home/game/settings remain unpassed. No source/test change or
rerun of025 repairs the archived observer evidence.

## Original-reset observation 026

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged fingerprint
`ad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa`
continues original reset with fresh writable NOR/source16/contact/32virtualticks
and60,000 requested quanta. The351 focused checks are prior unchanged-code
evidence, not rerun. Nine8001 stages now include the corrected entry-38 wait
boundary; no barrier return is observed.025 and its error remain unchanged.
Archived026 observer17f9fc764a03de1a866e77c94e0bab93f45ee989a57be1c734bb9b67b4133184
adds only bounded8002 progress counters/addresses, without filenames.

Six8002 slot selectors0..5 each return1.5,898 record-copy candidates/helper
returns,120 resolver entries,42 sampled known outer returns and77 preceding
returns not sampled establish bounded native progress. Final`active_resolver`
may already have returned through an unsampled caller; it is not a live lease
or proof of120 completed calls. Captured bound77/maxindex76/maxrewrites0
are observations, not a complete filesystem/resource catalogue.

Whole026 is **FAILexit1** at originalSTRH0600D018=1, PC03B5E38E,
LR03B5E389/SP03157F78/CPSR33/currentTCB23FC8002. Separate programmer/store
candidates see counter976416; finalcounter976448/gatedepth1/IRQcauses0.
This is the first observed timer-control transaction, not proof of meaning,
arming, expiry or native wakeup.40 actualfirstentry+next and47 noninitial
resumes+next remain; no IRQ/generated-RAM execution is observed.

All1,665 events fit below4,096 with zero observer errors. Work30,514returnedQ/
30,522,000requested/10,377,903entries;imports23,366calls/978,336bytes.
Fresh writable NOR has0completed/no pending/delta,logo unchanged. Artifacts
remain ignored under`m3-context-observation-026/`. M3 is partial at this strict
endpoint; full regressions remain deferred/current packaging NOT_RUN and no
Home/game/settings pass follows. A timer endpoint is a future implementation,
not part of these unchanged-code results.

## Original-reset observation 027

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** fingerprint
`ab2b76c9df512f767acf751e5c99cb67753a215bab96b49983405067afaa9f42`
adds the separately guarded [free-counter alarm](free-counter-alarm.md).
The225 selected changed-unit/risk checks pass with zero skips in168.68s.
The original reset run uses fresh writable NOR/source16/contact/32virtualticks,
with60,000 requested quanta; earlier025/026 artifacts remain unchanged.

All seven alarm retirement stages pass: first control store, low/middle/high
parts, commit control store, native6026=1 store and original programmer POP
returnB5E432. These observe original instructions, separately from model
acceptance. Virtual generation1 is armed with target0116E3C8,
parts[0000,71E4,008B], programmedcounter976416/deadline598911221760;
staging/handler/ACK are empty at the finalcounter976960. No expiry, natural
IRQ/ACK or task-wakeup causality is observed. Worker8002's initializer returns
and enters its group barrier. Source7 IRQ/ACK coverage remains a controlled
synthetic-task/no-work fixture, not this reset-to-milestone run.

There are43 initialized newTCBs,68 runnable-state publications including
readmissions,84 queue entries(one head/83 tail),42 creator returns and40
selectors. All90 switch/current-publication/ARM save-restore paths pass;
41 first saved entries plus next instructions execute;49 noninitial resumes
plus next execute across32 contexts. The41st first entry is TCB1DFC at
03B6EFBC. They are separate counts, not90 tasks or IRQ-caused wakeups.
IRQ entries/causes are0; transformed-overlay RAM entry remains unobserved. All1,706
detailed events fit below4,096 with zero observer errors. Archived observer
SHA-256 is890f81792d1c29bb549a26cb99e80520812ce797013ae68801987add75b203e2.

Whole027 is **FAILexit1** at the existing ARM7 odd-halfword boundary:
ThumbLDRH opcode8800, PC0003C57A/address0314DD9D/width2,
LR03B70347/SP0314DCD8/CPSR33. No scoped policy accepts that load, and it
does not complete. Static/trace correspondence identifies the copied
NOR-program role as STRONG INFERENCE; full runtime copy identity was not
captured here. This is a later diagnostic, not a completed startup or a
timer expiry. Work is30,530 returned quanta/30,539,000 requested instructions/
10,392,648 pre-instruction entries; imports23,370 calls/978,409 bytes.
Completed instructions and physical seconds remain unmeasured. Fresh writable
NOR has0 completed/no pending operation/no delta, and the native128×160 logo
is unchanged. Ignored artifacts remain under`m3-context-observation-027/`.
M3 stays partial/blocked at this strict access; Home/game/settings, current
packaging and full regressions remain unpassed/deferred.

## Original-reset observation 028

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged fingerprint
`1a519c409ea36cb1bdea6e9bdcd1f41509be49fab82497b53fd69ba9f4d68f81`
adds the [one-byte NOR-tail boundary](nor-byte-tail.md);196 selected checks
pass with zero skips in106.57s. Fresh writable NOR/source16/contact/32virtual
ticks and60,000 requested quanta are the same diagnostic choices.027 remains
the historical strict-stop proof at3C57A, without its full runtime-copy hash.

All seven028 events pass separately: candidate, virtual result0/PC+2 effect,
original merge, count/source stores,40 command, program data and original POP
return. ActualF7 payload, full copied[3C418,3C964)/raw[7FF844,7FFD90)
SHA-256`dade76be69ddd41bcd87549bcb2a494f1e668cfa67d63b2468f109d4caeff2d7`,
0x55C allocation header, self pointer, successor backlink and all four published function pointers agree.
The assist does not read the odd operand's padding or execute the LDRH.

Subsequent original instructions mergeFFF7 and issue halfword40/data1417 to
02E30DBC. A pending program3rawticks completes under existing virtual NOR
timing, native polling restores ARRAY/status80 and original POP returns0 at
03B70346. One operation completes, no operation remains pending and a delta
file is present. An ignored byte audit finds only02E30DBC changed1F→17 in
sector49; the delta SHA-256 is
`4ff3440a7a42212b51c580bf81cf884b784e8c74804dc11d6ec16d05e4f2be4b`.
A separate host process reopens only the delta read-only, with no CPU or
save-state, and confirms halfword1F14→1714/neighbor14 while the file remains
unchanged. This durable boot-metadata primitive is not a user settings change.
Native reply/queue retirement and native NOR-only cold restart remain unproved;
M7 does not pass. No host program/data/status/native return is supplied.

Whole028 is **FAILexit1** at a different ThumbLDRH0003C54A/opcode8BC9,
effective address0300608F/width2, LR03B70347/SP0314DCD8/CPSR20000033.
The shared strict ARM7 policy rejects that unscoped load before execution.
There are43 initialized newTCBs/68 runnable publications/84 queue entries
(one head/83 tail)/42 creator returns/40 selectors/90 switch-restore paths.
41 first entries plus next remain unchanged;49 noninitial resumes plus next
execute across32 contexts. IRQ entries/causes are0; transformed-overlay RAM execution
remains unobserved. Far alarm generation1 remains armed at finalticks977024.

All1,713 events fit below4,096 with zero observer errors; archived observer
SHA-256 is`e6813a7724639570a0ca0cd3fb71b420fddac8c167e8d7b23e8dc0e7dda92dc5`.
Work30,532 returned quanta/30,541,000 requested instructions/10,393,873
pre-instruction entries; imports23,370calls/978,409bytes. Logo is unchanged.
Artifacts remain ignored under`m3-context-observation-028/`; M3/Home/game/
settings/current packaging/full regression acceptance remains unpassed/deferred.

## Original-reset observation 029

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged final
fingerprint`ec42463c36d7a6017df190d922fcafc0c387018cde749d33e8f1bd8b44cec02c`
uses [v2 owned NOR byte lanes](nor-byte-tail.md#v2-discarded-prefix-versus-consumed-payload-byte).
The53 affected cases pass/0SKIP/19.32s on that tree;118 unchanged risk cases
pass on the prior tree. Initial171=167PASS/4FAIL/0SKIP111.56s remains
preserved; only a wrong expected prefix-merge CPSR/comment changed, with no
production change. This is not one final171-pass or full-regression run.

Passive captures establish the full0x224-byte native frame, actual handle
H030058E8/head node0300265C→A03006078, Q03006080, B03006090,
count0A/operation2/original target02E30DC7. Request capacity0x28/class4
and node capacity0x10/class0 match live allocated-bit/shared-next-header tags,
descriptors, class-owner pointers and pool bounds. Q+E/F padding is not read;
snapshot fields are bounded ownership data rather than a payload dump.

One prefix and five payload candidates each yield a separate virtual CPU
effect, followed by one prefix/five payload merges, one last-byte mask, six
count/source updates, six native program-command/data pairs and original POP
return0 at03B70346. Including the earlier count1 write, the native NOR completes
seven operations, no operation remains pending and a delta is present. The
host supplies no program/status/return or request retirement. Boot metadata
durability primitives do not establish a native settings change or M7. Native
reply/queue retirement and native NOR-only cold restart remain unproved;
028's host-only reopen belongs to its separate earlier delta.

Whole029 is **FAILexit1** on a new marker candidate at3C57A, CPSR33,
LR03B70347/SP0314DCD8. Count1/mode1/source0314DD9C/odd operand0314DD9D/
target02E30DBC match earlier geometry, but current byteF1 and saved ancestor
return03B6DF55 atSP+64 differ from the retained7F/F7/B6DEC3 contract. The
frame guard stops before the original LDRH or another assist. There are two
tail candidates and only one completed tail effect; total effects remain
seven(one tail/one prefix/five payload). The terminal snapshot captures the
new consumed fields without authorizing another marker path.

Counts remain43 initializedTCBs/68 runnable publications/84 ready entries
(one head/83 tail)/42 creator returns/40 selectors/90 switch-restore paths.
41 first entries plus next execute;49 noninitial resumes plus next occur across
32 contexts. Natural IRQ entries/causes stay0; the far alarm remains armed
generation1/finalcounter977408 and transformed-overlay RAM entry is unobserved.
All1,752 events fit below4,096 with zero observer errors. Archived observer
SHA-256 is`48fe98b909c224babbb8255756c1ebab66cffd221c1631b95a14e44231c3bdf1`.
Work30,544returnedQ/30,553,000requested/10,400,485 pre-instruction entries;
imports23,370calls/978,409bytes. Logo is unchanged. Artifacts remain ignored
under`m3-context-observation-029/`. M3 stays partial/blocked, with Home/game/
settings/current packaging/full regression acceptance unpassed/deferred.

## Original-reset observation 030

**CONFIRMED — HISTORICAL NATIVE RUN WITH HLE / PASSIVE OBSERVER:**030
executes pre-Q-coherence-repair fingerprint
`7fb08a8d087ef932d2f7708b76c60cb2162ae753a83d7998e8b617fb9d1fb115`.
Its35 new/135 disjoint retained checks pass on that historical tree. Current
repaired95daf194… has99 affected checks PASS/0SKIP/48.01s and its native-reset
route is NOT_RUN; matching captured Q fields do not execute that new guard.

Three count1 tail effects are F7/DEC3, F1/new-indexDF55 and0F/normal-oldDF81.
Together with one prefix/five consumed-payload effects they lead through nine
original NOR programs, no pending operation and a written delta. Four outer
returns match, then the first Q03006080/H030058E8 enters native free, decrements
outstanding11→10 and returns0; all recorded path matches are true. These are
separate observed instructions, not a host callback or manufactured retirement.
Optional reply is not observed; decrement/return do not prove natural IRQ or
task wakeup. Native cold restart/Home/settings/M7 remain unproved.

Whole030 is **FAILexit1** at next ThumbLDRH3C54A/opcode8BC9,
CPSR20000033/LR03B70347/SP0314DCD8. The next Q03005884/id2D has count1,
initial source03005894 and DEC3 stack-localF7 marker0314DD9C. Odd original
target02AA989D/currenthalfword02AA989C selects the unsupported prefix path;
no further effect executes. That historical evidence alone did not authorize
a generic count/parity or odd-target marker policy.

Counts remain43 initializedTCBs/68 publications/84 queue entries/42 creator
returns/40 selectors/90 switch-restore paths.41 first entries plus next execute;
49 noninitial resumes plus next occur across32 contexts. IRQ entries/causes0,
far alarm generation1 armed/finalcounter978016 and logo unchanged. All1,773
events fit below4,096 with zero observer errors. Archived observer SHA-256 is
`e23da7d995d19e60bd4900bfd5d668a8018579f20600800a3b35df6233a27693`.
Work30,563returnedQ/30,572,000requested/10,415,617entries;imports23,373calls/
978,415bytes. Artifacts and pre-repair snapshots remain ignored. The later
Q+4/Q+8/Q+C/Q+D guard repair and99 affected results are detailed in
[the contract](nor-byte-tail.md#historical-native030-and-current-coherence-repair);
historical170/native030 are not final-tree coverage or a full suite.

## Original-reset observation 031

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** original reset with
fresh writable NOR, source16/startup contact and32 virtual counter ticks uses
unchanged fingerprint
`571c74f68fd614cb892e3e042de760441efd5acfeca3a3be8b840dd4ec9dee22`.
Its203 focused and20 disjoint lifecycle checks pass in separate batches,
98.45s and34.51s respectively; no full regression is claimed.

The typed journal records19 effects: six discarded count1 upper lanes,
six discarded prefixes and seven consumed lower bytes. All four supported
queued source families(initial marker/payload/new marker/normal old marker)
and the narrower legacy proof occur, under both original target parities in
aggregate. Full-Q initial-marker admission is odd-target only; the even-target
initial marker uses the legacy proof.
No consumed-upper-byte57A/R>1 effect occurs; its coverage remains a controlled
routine fixture. The three queued payloads have counts0A/01/04 at
Q03006080/03005884/030058A8. Markers separately own count1 calls, rather than
inheriting those payload lengths.

Original instructions complete19 NOR programs; no operation remains pending
and a delta is written. Twelve outer returns and three native queue-free,
outstanding-count and return paths match. Count falls11→10→9→8; each free
returns0. All21 request-boundary observations match. Optional replies, a lock
waiter wake and native cold restart are unobserved; this is not settings/M7.
Native queue unlock or count changes alone do not prove IRQ/wakeup causality.

Whole031 is **FAILexit1** before oddLDRH3C57A/8800,
ThumbSVC/CPSR33/LR03B70347/SP0314DCD8. The source-family saved return is
03B6E031, an excluded relocation caller. Current source0314DDBA contains7F,
remaining count1, r0=0314DDBB and NOR halfword target02E202B6; backing
Q030058CC has count8. This candidate receives no effect, and its fields must
not be interpreted under the regular DDCC source schema. Its raw ancestor
snapshot contains uninterpreted bytes, without the admitted four-family
no-padding guarantee.

Counts remain43 initializedTCBs/68 runnable publications/84 ready entries
(one head/83 tail)/42 creator returns/40 selectors/90 switches.41 first
entries plus next and49 noninitial resumes plus next across32 contexts execute.
IRQ entries/causes0, far alarm generation1 armed/finalcounter980480;
transformed-overlay RAM entry remains unobserved and the logo is unchanged.
All1,856 detailed events fit below4,096 with zero observer errors; lane candidate
caps are not reached. Work30,640returnedQ/30,649,000requested/
10,478,963pre-instruction entries; imports23,381calls/978,437bytes.
Archived observer SHA-256 is
`86e15fbc666e84d1700f576bfc44f991dea28a4d06a13a4a7e9dd206ebf91e9c`.
Artifacts remain ignored under`m3-context-observation-031/`. M3 natural
IRQ/wakeup, Home, games, native settings/cold restart, current packaging and
full regression acceptance remain unpassed/deferred.

## Original-reset observation 032

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** fresh writable
original reset uses unchanged fingerprint
`74e315d758987d50a601de8ece0b34a04b8aa51f81a75ec41a8bf48c070e864e`.
New50 selected checks pass24.81s; retained223 pass133.56s in a disjoint batch,
all0SKIP. These273 cases are not a full regression.

Nine of ten direct DDCC caller families execute; E277 remains unobserved.
The initial E0317F/call1, E073 header8 and E08FFE/call1 have distinct native
source objects although their queued request count is8. Later E0F1/E12D/
E17B/E193/E1D7/E219 also occur, with live Q/pool/code guards. There are58
separate effects:20 discarded tails,20 prefixes,14 actual lower bytes and
four actual upper bytes in the header8 path. The24 tail-observer effects include
those four uppers; native discarded-tail count is20. The journal retains the
final32 entries, while all58 effects are captured as detailed events.

Original instructions complete62 NOR operations, including aligned paths with
no assist; no pending operation remains and a delta is written.35 outer returns
and nine native request-free/count/return sequences match. Outstanding count
falls11→10→9→8→7→6→5→4→3→2, all free returns are0 and all62
request-boundary matches are true. The relocation Q has three outer returns;
the other eight have four each. Nine software-unlock calls/entries/lock clears/
returns add36 passive events with matching predecessors, but no waiter removal,
ready admission or event8 route occurs. Neither unlock nor retirement alone
proves recipient wakeup, optional reply, native settings or cold restart.

Whole032 is **FAILexit1** at ThumbLDRH3C57A/8800,
CPSR33/LR03B70347/SP0314DD38. The task/profile/full-frame ownership guard
rejects this different SP: a0x224-byte(548-byte) extent would end0x0314DF5C
past the profile's0x0314DF20 end. Current source0314DDC6 contains7F, r0=0314DDC7,
remaining1 and NOR target02E202BE. Passive saved-return fieldS+64 is
03B6ED0B, outside the ten direct callers. No new effect is supplied. Raw
diagnostic bytes do not prove an initialized layout for this rejected context.

Counts remain43 initializedTCBs/68 publications/84 ready entries(one head/
83 tail)/42 creator returns/40 selectors/90 switches;41 first entries plus next
and49 resumes plus next across32 contexts. IRQ entries/causes0, far alarm
generation1 armed/finalcounter987168; no transformed-overlay RAM entry and
the startup logo is unchanged. All2,199 detailed events fit below4,096 with
zero observer errors; lane caps are not reached. Work30,849returnedQ/
30,858,000requested/10,632,499entries; imports23,409calls/978,487bytes.
Archived observer SHA-256 is
`18fde4001e486d66d4988800d821a2e5e475b60ae71b82129010a188577f6ed9`.
Its software-unlock observer uses9 of32 route slots, no pending route, and
does not assert an automatic wake or Home pass. Artifacts stay ignored under
`m3-context-observation-032/`; M3/IRQ-wakeup/Home/settings/M7/full regression/
current packaging acceptance remain unpassed/deferred.

## Original-reset observation 033

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** fresh writable
original reset uses unchanged fingerprint
`ba1006d1f6deba33313f6a52508ce81a42a701c93aaaeec6ab8d6ff1b97f850a`.
New58 selected checks pass27.43s; retained273 pass160.50s in a disjoint
batch, all0SKIP.331 selected passes do not establish a full regression.

Seven of nine EC40 caller families execute(ED0B/ED49/ED65/EDD5/EE21/
EE83/EE9B); EE5D zero-word/op8 and EEF3 remain controlled-fixture-only.
The distinct0x1C8-byte(456-byte) frame fits the actual100A stack, without
shrinking old DDCC ownership. Each of the two EC40 payload requests has count
0x34, independently of its marker call1/header8. There are128 CPU effects:
30 discarded tails/20 discarded prefixes/14 actual lower bytes/64 actual upper
bytes. Original instructions complete144 NOR operations, including aligned
paths with no assist. No operation remains pending and a delta is written.

All11 requests pass native free/count/return, outstanding11→...→0, with41
outer returns and all74 request-boundary matches true. The software-unlock
observer records11 call/entry/lock-clear/return paths(44 matching predecessor
events), but no waiter removal/admission or event8 route. Neither an empty
queue nor unlock alone proves a recipient wakeup, settings or cold restart.

The tail candidate cap64 is reached, omitting30 later candidates. Detailed
pre/post CPU pairs cover only the first98 effects(64 tail-site,20 prefix,
14 lower-site); the endpoint journal retains the final32. Separately, all128
scalar policy events remain in `trace.jsonl`. Those scalars do not provide
missing full CPU-transition captures. All2,514 observer events fit below4,096
with zero observer errors. No whole uncapped execution-trace claim is made.

The startup-barrier observer captures two actual old wait frames at the
original ARM save boundary. TCB1BBC's GUI event614/list618 chain and
TCB1F7C's1007 semaphore033C9B5C chain both match every static return word and
typed predecessor; a third event records one filesystem-unlock snapshot.
Its identity proof therefore succeeds after native scatter, rather than being
cached false before copied code exists. Terminal group0 counters are11/12,
group1 counters12/13; event614/624 flags0 and waiters remain. No coordinator
release, keypad-installer or GUI wait-return boundary is observed.

All43 observer-recorded created contexts have original first-entry-plus-next
witnesses, with43 initialized/69 runnable publications/84 ready entries(one
head/83 tail)/42 creator returns/42 selectors/94 switches. There are51
noninitial resumes plus next across33 contexts. This is not43 completed task
initializers or IRQ wakeup proof. IRQ entries/causes0, far alarm generation1
armed/finalcounter993632, no transformed-overlay RAM entry and unchanged logo.

Whole033 is **FAILexit1** on halfword MMIO read06004008 at original
LDRH r2,[r1,#8], opcode0A89, PC03B726C6/LR03B726B9/
SP0314F558/CPSR40000033. r1=06004000; the write-only interrupt-setup
component supplies no unsupported readback/status value. Work31,051returnedQ/
31,059,000requested/10,770,012entries;imports23,411calls/978,497bytes.
Archived observer SHA-256 is
`a9f53473d3411e2f8166d8ee06f96c5cd3373afd1f4dcbc5e52ba960aebed7e6`.
Artifacts stay ignored under`m3-context-observation-033/`; native M3 IRQ/wakeup,
Home, settings/NOR-only cold restart/M7, current packaging and full regression
acceptance remain unpassed/deferred.

## Original-reset observation 034 (stopped)

Observation034 used the mailbox-v2 tree but was interrupted by the host during
earlier EC40 NOR work. Its interruption manifest records **STOPPED**, unknown
final guest exit status, no final CPU context/report and zero mailbox
observations.348 flushed scalar trace rows remain; they do not establish a
completed boot or mailbox proof. Interrupted034 storage is not used as the next
run's seed. Historical033's strict read failure remains unchanged.

## Original-reset observation 035

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** independent035 begins
with a new CPU/RAM reset session on unchanged fingerprint
`df7d861d9ca161b17b7b63cc22a5c73fe51e5152bd7b35d0053efae9e11424ce`.
Only completed033 NOR deltas are loaded, SHA-256
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`;
there is no CPU/RAM save-state restoration. The seed's source run completed144
NOR operations with no pending operation and retired all11 requests. The
changed storage baseline is explicit.54 new selected checks pass29.82s and73
retained pass111.71s, disjoint/0SKIP; these127 passes are not a full regression.

All nine [mailbox-control](mailbox-control.md) stages are observed, with eight
applicable predecessor matches true and one deliberately unspecified. Native
TCB1FFC/profile1002 reaches read06004008 at03B726C6 with SP0314F558,
LR03B726B9/CPSR40000033. Its command/ring halfwords are012B; metadata words
are `(03166B32,03166B30,03166B32,03166E28)`, with queued/pending bytes1/0.
This captures the live ring values omitted by033, independently of the fixture.

Original LDRH returns the setup's stored1. Original MOVS/MVNS/ANDS and STRH
publish stored0; native OR4 changes software byte03166B22 from0 to4; native
gate release returns0. Original POP reaches03CD671E with SP0314F580/r0=0.
The following original B7D944 call receives10/unit1, then returns to the task's
03CD6736 flag wait. The nine-stage component is a scoped native PASS under
the virtual stored-configuration policy. The host does not manufacture the
command, ring, software flag, timer record, callback result or guest return.

Whole035 is **BUDGET_EXHAUSTED exit2**, terminal PC03CD6736,
LR03B5D635/SP0314F580/CPSR60000033, currentTCB1FFC. The last native
LDR/CMP/BEQ iterations read zero at03162BE0; no callback delivery or flag-poll
exit is observed. This is a work-budget endpoint, not a new strict MMIO failure
or completed startup. No source1 cause/handler is implemented on this tree.

The seeded process completes154 native NOR operations, no pending operation,
deltaSHA256`4227ddf2f39e2fbec9d5ef024063533efd25358f281c0703d0ea83887e242b8c`.
Eleven requests retire; this does not identify a native settings change.
All43 recorded created contexts enter plus a next instruction, with43 frame
initializations/69 runnable publications/84 ready entries(one head,83 tail)/
42 creator returns/42 selectors/94 switches.51 noninitial resumes plus next
span33 contexts. These are entry/resume witnesses, not43 completed initializers.

All2,760 detailed events fit below4,096 with zero observer errors. The raised
tail cap128 does not truncate this run's109 candidates; the scalar lane
journal still retains only32 of136 effects. IRQ entries/causes0, far alarm
generation1 remains armed/finalcounter1023744. Startup-barrier counters remain
group0ready11/expected12, group1ready12/expected13, event614/624flags0;
no coordinator/global release, keypad installer or GUI wait return is observed.
The logo is unchanged and no transformed-overlay RAM entry is observed.

Work31,992 returned quanta/32,000,000 requested/11,695,400 instruction entries;
imports23,423calls/978,538bytes. Archived observer SHA-256 is
`4625090aea4cb7fba61c4a0945f8c6ba10ec192e2032a6d77de89c2dc5e56e71`.
Artifacts stay ignored under`m3-context-observation-035/`. Native mailbox
consumption, IRQ wakeup, full M3/startup release/Home, settings verification after
cold restart/M7, current packaging and full regression remain unpassed/deferred.

## Original-reset observation 036

This separate fresh-NOR reset run enables experimental`virtual_periodic_clock`
explicitly, with counter32/max22,000 quanta. Source/test fingerprint remains
`5de61fa1cceb7d05b9c012414e2ff96c9adc161e7ebff30b0fdf1fa12b1257e4`;
81 clock checks and190 disjoint retained checks pass after the preserved
76PASS/5FAIL saved-count repair. The period1024 and status/ACK protocol are
virtual policy, not recovered physical frequency or board arming.

Six passive observations follow vector0x18→handler16E34→first LDRH16E3A→
retired-load16E3C→retired-shadow16E40→periodic-helper-call16E52. All five
applicable predecessors and source identities match. Original instructions
load status1 and publish native shadow03166B1E=1. TCB1ABC owns ordinary
stack`[0x0314DF20,0x0314E308)` and interrupted frame0314E24C; shared handler
SP3C2E8/savedreturn214 matches. The bootstrap base-zero exception is unused.

Trace arms at624544/epoch19517 and asserts source1 at625568/19549. Native IRQ
entry/read occurs at625600/19550. Whole036 **FAILS exit1** at strict halfword
read06006004, PC03B72062/LR03B7887B/SP3C2D8/CPSR60000033 (Thumb/SVC).
The machine's existing positive epoch after the CPU trap reaches625632/19551,
clears the owned cause and exposes ack-ready. No poll16E5A occurs: serviced0,
poll samples0/historyempty. This establishes native vector/status-load/shadow
progress under a virtual cause, not native ACK, complete handler return, timer
consumption or task wake. A later periodic-helper call is entry only.

All329 detailed events fit below4096 with zero observer errors.15 created/
initialized/runnable contexts, two first-entry+next witnesses and two switches
are earlier progress than the separate default035 route, not a failed full
task-start comparison. Work19,551returnedQ/19,559,000requested/6,505,464entries;
imports15,362calls/282,687bytes. One IRQ entry, finalcauses0, no NOR completed/
pending/delta, logo unchanged. Archived observer SHA-256
`81f347d05f947ac0a89b025d8c03fa85cb6c01d3e4e6092dbd9df199ecc06234`.
Full timer apertures, startup-barrier release/Home/settings/M7, current
packaging and full regressions remain unproved/deferred.

## Original-reset observation 037

Fresh writable-NOR original reset explicitly enables the same periodic-clock
profile as036 (counter32/max22,000). Executable/test fingerprint remains
`e70efc3539c3f3e6cda15ab83be6d88efabf1db9954514be0a504a2e5cbe68d3`.
The new34 checks pass23.48s plus101 disjoint retained checks90.78s; initial
31PASS/3FAIL is preserved with its fixture-only in-service-mask correction.

All13 passive source1 observations match source identity, with12 applicable
predecessors true. Seven new timestamp points join HIGH candidateB72062,
retired HIGHB72064, retired LOWB72066, leaf returnB7887A, cache-store followup
B7887E, flag-clear followupB78882 and original wrapper return16ED2. At625600/
epoch19550, virtual FN1 loads high0/low1; original combine returns1, cache
03167EA8 changes0→1 and flag03167EA4 changes2→0. POP reaches16ED2 with
SP3C2E0/r4=06004000. The owned packet completes once/pendingNone with matching
sample time/generation1/currentTCB1ABC. This is scoped native snapshot/cache/
flag/wrapper-return proof, not an entire source1 handler.

Bounded raw18-byte bookkeeping shows headFF/count0, cache1/pendingAC1/AD0,
no selected record. It does not prove a timer-list allocation or readiness.
Whole037 **FAILS exit1** at unimplemented halfword write06006014=0,
PC176BE/LR1765F/SP3C2C8/CPSR33 (Thumb/SVC). No18-bit store is accepted;
25-bit updater, final status poll and handler return are unreached. Existing
post-trap time reaches625632/19551, making the clock ack-ready/cause0 while
serviced0/historyempty/poll samples0. That is not native ACK or task wake.

All336 detailed events fit below4096 with zero observer errors. Work19,551
returnedQ/19,559,000requested/6,505,523entries; imports15,362calls/282,687bytes.
IRQentries1, no NOR completed/pending/delta, logo unchanged. Archived observer
SHA-256`d2a492abeec2d7878b0fbde6f2caf51d2eb29834b7f30d2608bfe183a9874eeb`.
Full M3/startup release/Home/settings/M7, physical timing, current packaging
and full regressions remain unproved/deferred.

## Original-reset observation 038

Fresh writable-NOR reset explicitly opts into the unchanged P1024/ticks32/
quantum1000 policy, with max40,000 requested quanta. Source/test fingerprint is
`9642de663ff6f8f45d2459ba18920b9bf5948bdc3b3a26cbb54b7f8b67c9c127`;
66 focused plus135 disjoint retained checks pass. Both independent disabled
components now have natural reset-route evidence, distinct from their controlled
native fragments and from earlier037's unaccepted first18-bit store.

Generation1 executes native18 low0/high8000, gate release and POP16EE2; native25
low0/high8000, sentinel publication and POP16EE6. Generation2 executes known25
low0/high8000 readback, original mask/cache0 store and POP. Those bounded joins
match predecessors/source identities. Final18 writes1 and25 writes1/reads383
have no pending packet. Source1 status retires384 times across385 generations;
two detailed native POP16E60→214 returns are observed. This proves handler
return under the explicit virtual cause, not callback delivery or task wake.

Whole038 **FAILS exit1** before accepting active25 low601C=9 at1BD0E,
LR16EE7/SP3C2D0/CPSR33. Registers r0=58E8/r1=9/r2=06006020/r3=06006000/
r4=03169D40/r5=8000/r6=10/r8=3C2FC/r10=0314E948 match the stopped context.
Raw controller68B/headslot32B captures handle0100/callback03CD66CB; the audit
does not convert those bytes into allocation/list ownership, expiry or callback
proof. Existing disabled backing remains intact; no active fallback is supplied.

Source1 details hit64 events:57 predecessor matches, four later shortcut
mismatches and three vector predecessors unspecified; observer_errors is empty.
Repeating trace events stop at100 samples and scalar journals retain32, so the
384/383 totals are not complete detailed traces. All2,772 global detailed events
fit below4096. Work31,839returnedQ/31,847,000requested/11,181,763entries;
imports23,411calls/978,497bytes. IRQentries385/NORcompleted144/pendingNone/
deltaTRUE/logo unchanged. Archived observer SHA-256
`c807479e56b121747886373a6d8c534d4a3ef0401b1da419f2dca1d66d145707`.
M3 remains partial: no active source0 expiry/callback/causal wake, startup
release/Home/settings/M7, full regression or current packaging acceptance.

## Original-reset observation 039

This separate run resets the original CPU with only completed038 NOR deltas,
SHA-256`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`,
not CPU/RAM state. Opt-in P1024/ticks32/quantum1000/max40000 is unchanged.
Source/test fingerprint
`a75c1b9dda90a7a049f99afa750dcde1d2b66c7d3556fcb29a60148c34d9e107`
has70 focused plus320 retained OT756 checks and22 disjoint shared/existing-device
synthetic IRQ checks PASS. These412 selected cases do not establish old-device
firmware boots, a full regression or packaging.

Five detailed points observe low candidate1BD0E, retired low1BD10, high
candidate1BD16, retired high1BD18 and updater return16EE6. Identities all match;
both applicable store predecessors are true. Original low9/high0 stores and
POP1BD18→16EE6 change SP3C2D0→3C2E0. Live head58E8/handle0100 and native
controller ownership pass the active guard. The retained program has prior10,
loaded9, inclusive duration10, commit frame387/ticks1021088 and due frame397/
ticks1031296. Final ticks1021120 precede due; no due event is expected yet.

Whole039 **FAILS exit1** at unsupported halfword write06000800=0080,
PC03B429EE/LR16EEB/SP3C2D8/CPSR33 (Thumb/SVC). Source0 remains idle/
generation0/serviced0; its five observer points are programming only. No source0
handler/header/status8 event occurs and the source19 timer-join route isNone/
events0. Source1 generation387 becomes ack-ready in the existing post-trap
epoch, while serviced386 remains unchanged: its final native poll/POP is absent.
This is native active-program evidence, not timer expiry, callback or wake.

All43 created-context keys exactly equal the43 started TCBs, with entry plus
next instructions. There are51 noninitial resumes plus next across33 contexts,
94 switches/69 runnable publications/84 queue links (one head/83 tail)/42
creator returns/42 selectors. These resumes are not attributed to a timer.
Source1 has387 IRQ entries; full bank/FIQ-mask preservation remains separately
covered by controlled current fixtures, rather than full bank capture for every
reset-run IRQ. Source1 detailed samples reach64 (57 predecessor matches/four
later shortcut mismatches/three unspecified), with zero observer errors. Only
two detailed source1 handler POP→214 samples exist;386 serviced statuses are
not386 detailed return proofs. Generic passive trace copies cap at100; the
2,829 detailed JSON events fit below4096 and govern later causal joins.

Work31,910returnedQ/31,918,000requested/11,234,145entries; imports23,423calls/
978,538bytes. NOR154 completed/noPending/delta and11 request retirements are
boot-metadata scope; the seed contained144 completed operations. Final NV
SHA-256`4227ddf2f39e2fbec9d5ef024063533efd25358f281c0703d0ea83887e242b8c`.
The logo remains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Startup group counts remain11/12 and12/13, with event614/624flags0. Archived
observer SHA-256
`16077be2de000dd99633866289c9c49a7f227f19d7873d7acdc0cc628a6d3f54`.
Native source0 expiry, source19 timer work, causal task resumption, startup
release/Home/settings/M7 and complete M3 remain unproved. Full regressions
are deferred; the next four commits require milestones, so no endpoint-only
commit follows this result.

## Observation 040: instrumentation failure

The new command80 component has42 focused and85 disjoint selected retained
checks PASS on fingerprint
`cbb5e0c236359fa2f6e4626cd558dcafe24960f3530264d50d381d3a284159ae`.
Observation040 starts from original CPU reset with the same completed038 NOR
seed only, without CPU/RAM state, opted-in P1024/ticks32/max40000.

The process stops with an uncaught passive observer`TypeError`: its power
helper supplied`current_tcb` while the real emitter also adds that field.
This is **STOPPED / INSTRUMENTATION_FAILURE**, not a firmware failure or a
completed native scenario. No final summary/observer report exists; actual
guest CPU context and guest exit status are UNKNOWN. In particular, no new
command80 store/delay/POP, source0 handler or M3 acceptance is established.
The earlier039 result remains unchanged. The preserved interruption manifest
pins the remaining file hashes and host traceback; last progress is not final
guest state. The validated127 checks are not renamed as040
boot evidence. Full regressions and milestone-only commit limits remain.

## Original-reset observation 041

After an observer-only reserved-field repair,041 starts separately at original
CPU reset using only the same completed038 NOR seed/profile as040. The tested
executable fingerprint remains cbb5e0c2…/127 selected passes; no pytest rerun is
claimed for the observer-only change. Archived observer SHA-256
`dfa8547b1a08db0b1828a1b47009858b7f4d381194da03ae9ba18d838dd6a562`.
The ordinary CLI result is **FAIL exit1**, distinct from the scoped command
and timer-worker chain observed before that stop. Eleven command80-route points
observe native flag0x14→0x04, acquisition to gate1, accepted STRH80 at03B429EE,
original BB9BEE delay(0x40,0), gate0 and POP16EEA/SP3C2E0. One receipt belongs
to source1 generation387/TCB1FFC. All eleven identities/applicable predecessors
match; a separate four-point no-flag shortcut returns without a command.

Queued program2 retains node58E8/handle0100, prior10/loaded9/duration10,
commit frame387/ticks1021088 and due frame397/ticks1031296. Source0 enters
16BD4 through original dispatcher210/4 with the same interrupted TCB1FFC.
Status8 retires at16BDA, original instructions assemble the coherent header
and call the native producer; final8000 retires at16BF0 and original POP
16BF4→214 completes. Source0 cause0 clears while queued source19 remains
pending. These sources may share the common ARM IRQ dispatch window; an extra
vector entry per handler is not required.

The detailed route id11545200/generation2 binds record031667CC, kind2,
event03169D70/mask1 to1003's wait node/TCB1DBC. Its blocked bit2 clears and
native admission publishes that exact owner as a pending node. The pending
dispatcher selects it directly; no intervening ready-queue insertion for this
worker is observed or required. Switch11545710 restores its saved words,
original BX reaches03B80F26 at11545729 and the next original instruction is
observed at11545730. The wait returns at03B7E26C/11545908 on the same worker
without an intervening different-task switch. Relative work follows at11545920,
head delta becomes0, and native callback CD66CB stores flag1 at11546059.
The one-shot free store retires at11546081;1002 exits its flag poll at11546595.
This is a **scoped native timer→source19→waiter resume→callback/free/poll chain**.

Two passive predecessor predictions are wrong and remain preserved: the
wait-owner-loaded point B7F986 returns from ARM035C/4 rather than the preceding
BL B7F982/4; the relative-work-call point B7E27C returns from C0096C/2 rather
than BL B7E278/4. Their identities, exact owner snapshots and later native
effects remain available, but no all-predecessors-match claim is made.
The28 route events fit below64; global detail contains2,928 events below4096,
with zero observer_errors. Generic passive trace copies cap at100; late joins
use the detailed JSON. This observer does not capture the complete architectural
IRQ return/banked CPU state. Complete M3 awaits production scenario checking
and current supporting masked-pending/ACK/gate/FIQ-mask contracts.

All43 created-context keys exactly equal the43 started TCBs, each with entry
plus next. There are53 noninitial resumes plus next across35 contexts,
96 switches,69 direct runnable publications plus one pending publication,
84 queue links (one head/83 tail),42 creator returns and42 selectors.
Final source1 is armed/frames397/generation397/serviced397; source0 is
idle/generation2/serviced1 and queued generation2 is acknowledged/dueNone.
The final counter is1031456. Work32,233returnedQ/32,241,000requested/
11,546,902instruction entries; imports23,424calls/978,550bytes.
NOR154completed/noPending/delta and11 request retirements remain boot metadata.
The unchanged logo SHA-256 is
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

The later strict stop is a halfword read06006004 at03B72062,
LR03B5CFB5/SP0314F538/CPSR40000033, currentTCB1FFC. This caller is outside
the implemented source1-origin frame-snapshot contract. It does not undo the
earlier observed callback chain or establish Home/settings/full boot.
Observation040 remains a distinct instrumentation failure. M3 stays partial;
the next four commits remain milestone-only and full regressions stay deferred.

## Production native-M3 observation 042

This run uses the ordinary production scenario, original CPU reset and fresh
writable NOR, not the completed038 seed. Explicit profile SHA-256
`9a06ca23c90cfb5e9478281932776158f962b7e17decc170e82519afb586c35d`
opts into P1024/ticks32/quantum1000/max40000. Fingerprint
`31e56b38aced8051920c22f192475d6f8bffa8b9b96df05c166b82baf43683fe`
has93 synthetic host/tool plus20 disjoint supporting contracts PASS.

Whole run, scenario status and join_status are **FAIL exit1**. The first
active-program return at record1334 follows1BD18/2 correctly. Later getter
returns1335..1344 follow1BD30/2, but the collector wrongly assigns the program
return label/expected1BD18/2. The strict checker reports the first contradiction
at1335; `stop` remainsNone. All ten false assertions stay in the original
journal. Empty observer_errors does not mean all assertions passed.

The28 owned timer-route records bind generation2/node58E8/handle0100 and
record031667CC/event03169D70/mask1 to workerTCB1DBC. Program frame385/
ticks1018816/duration10 gives dueframe395/ticks1029024. Source0 status8,
native notification/final8000/POP, source19 record/dispatch, exact waiter
admission/pending selection, native restore/resume/next, CD66CB flag1/free and
1002 poll exit are recorded. Unlike041, architectural IRQ-return candidate1402,
entered1403 and next1404 retain the actual saved0x34-byte frame, generation2
vector window and matching visible CPU state. This bounded evidence does not
override the scenario failure or supply a fresh successful validator result.
The dedicated head-delta-zero record is missing because the collector checks
r4 instead of the retired store's r0/node. That observer coverage gap also
prevents a complete join; the original journal is never filtered into a PASS.

All1,405 detailed records fit below4096 with zero observer_errors and124
background omissions. All43 created-context keys equal the43 retained task
entry owners, with next instructions. Counts report53 resumes, but only46
resume records across35 contexts remain in the bounded detail;96 switches,
69 direct/one pending publication and84 queue links are scalar totals.
Source1 serviced395/generation395; source0 serviced1/generation2 and queued
generation2 acknowledged. Work32,162returnedQ/32,170,000requested/
11,494,542entries; imports23,412calls/978,509bytes; finalticks1029184.
NOR144completed/noPending/delta remains boot-metadata scope. Final NV digest
equals the earlier seed digest, but the manifest proves no seed was loaded.

The later strict snapshot read is06006004 at03B72062/LR03B5CFB5/
SP0314F538/CPSR40000033. Ordinary run and guest statuses remain1; this is not
a diagnostic host success stop. Fresh043 validation after the collector-only
repair is pending. M3 remains partial; no Home/settings/physical timing/full
regression/current packaging or endpoint-only milestone commit is claimed.

## Production native-M3 observation043 and composite acceptance

Fresh writable NOR/original CPU reset, no seed or saved CPU/RAM state, uses
the same explicit profile SHA-256
`9a06ca23c90cfb5e9478281932776158f962b7e17decc170e82519afb586c35d`
and P1024/ticks32/quantum1000/max40000. Executable/test fingerprint
`f75f6da54961f7c943d97230f3c98ec306eb21d9f722f4eef2961f54d37f6112`
is unchanged before/after. Run UUID is
`e5ec77cd4193477d86f63c77e6863ead`.

The production scenario, join and all eight native criteria **PASS exit0**,
result`native_m3_observed`. The ordinary manifest records STOPPED/exit0 for
the pre-instruction host diagnostic boundary; guest result and guest exit
status are unset. This is successful scoped validation, not guest completion
or Home. Original042 remains FAIL with its ten mislabels and missing witness.

The owned program is generation2/node58E8/handle0100: commit frame385/
ticks1018816/epoch31838, loaded9/duration10, dueframe395/ticks1029024.
Source0 status8/notification/final8000/POP leads to the original type2/source19
record031667CC, event03169D70/mask1 and exact1003 waiterTCB1DBC. Pending
publication1364, native pending selection1367/switch1368 and frame restore1374
lead to actual resume1375/next1376. Native wait return1377, relative work1379,
head-delta0 witness1380, callback1381/flag-store1382 and one-shot free1383
belong to that same route. No ready-queue hop is required for this selection.
The callback sets1002's flag;1002 subsequently exits its busy poll at1396.
It is1003's blocked waiter, not1002, whose native admission/resume is joined.

Architectural IRQ-return entered1394/next1395 retains the actual0x34-byte
saved frame, expected visible CPU and generation/vector window. A common
IRQ dispatch window can service multiple sources; this evidence does not
require a separate vector entry for each handler. Distinct FIQ/banked-state
contracts are separate controlled supporting evidence.

Final record1396 binds a diagnostic stop before03CD673C executes,
LR03B5D635/SP0314F580/CPSR20000033. The receipt's CPU before/after equals
the ordinary summary CPU. Stop sampling is ticks1029152/epoch32161; the same
ordinary run opportunity advances once to1029184/32162. No observer writes
CPU/RAM/milestones, calls a guest handler/scheduler or adds elapsed time.

All1,396 detailed records fit below4096, with zero observer errors,124
background omissions, no critical omission and no false predecessor assertion.
All43 created-context keys equal the43 started TCBs, each with entry plus next.
There are53 scalar noninitial resumes versus46 retained detail records across
35 contexts,96 switches,69 direct/one pending runnable publication,84 queue
links,42 creator returns and42 selectors. Work32,162returnedQ/
32,170,000requested/11,494,236instruction entries; imports23,412calls/
978,509bytes. Source1 serviced395, source0 serviced1/generation2, queued
generation2 acknowledged/dueNone. Fresh NOR completes144 boot-metadata
operations/noPending. Its final digest equals the old seed digest, but no
seed was loaded; this is not settings persistence or a new Home image.

Composite **M3 PASS under the named virtual policies** joins this live native
PASS to20 earlier IRQ/timer supporting contracts at31e56b38… . Their recorded
hardware/test closure is unchanged: only the passive collector and its host
tool test differ among101 recorded paths. The99 current synthetic host/tool
checks pass on f75f6da5… . These are distinct evidence kinds/fingerprints,
not119 cases executed on the current tree. The native scenario deliberately
keeps`complete_m3=false` because it does not itself execute supporting tests.
Full G1 regression is deferred by the user; physical timing, Home/M4, settings
and current packaging remain unproved. Historical040/041/042 are preserved.
