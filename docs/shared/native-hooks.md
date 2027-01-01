# Optional native CPU observers

Windows packages built with a local MSVC x64 toolchain or explicitly selected
Zig include a small DLL built from `src/w5200/native/hooks.c`. Builds without a
toolchain use the supported Python observer fallback; each release identifies
which backend it includes.
It reduces Python callback overhead without replacing guest instructions or
changing ARM7 load behavior:

- The memory-read filter enters Python only when `size > 1` and the guest address
  is not a multiple of that size. All unaligned decoding, rotation, scoped
  halfword validation, MMIO cancellation and traps remain in `phoneemu.cpu`.
- The block observer retains the last 32 `[address, size]` records in their
  original order. A snapshot is read on the emulation thread while the CPU is
  stopped. This removes the Python call for every translated block.

The native filter calls Unicorn's existing exception-guarded callback wrapper.
Callback exceptions still stop the CPU and propagate from `emu_start`. The DLL,
callback and ring storage stay alive until Unicorn removes the associated hook.
Neither observer reads or mutates guest registers, memory, firmware, or devices.

## OT-756 instruction observation

The OT-756 clock-history companion can record ordinary instruction admissions
and a bounded history in C. It reads live CPSR and ARM opcode bytes and publishes
the original model fields before Python observers, device callbacks and CPU
return. Special sites, IRQ handling and active assists retain their Python
hooks. `CoreMachine(callback_barriers=True)` installs observation boundaries
before model hooks; other cores keep their existing default ordering.
[OT-756 scope, equivalence checks and timings](../devices/alcatel-ot756/performance.md#native-instruction-and-rendering-follow-up-1-january-2027)

## Optional host audio arithmetic

The same ABI1 library may provide `phoneemu_audio_mix_segment` and
`phoneemu_audio_quantize`. `phoneemu.audio.additive` supplies bounded oscillator
records, recomputes phase/envelope origins every 2,048 samples and at each
transition, mixes in double precision, and saturates signed16 with ties-to-even
rounding. This is generic host computation: no device defaults, guest memory,
clock, IRQ or completion response enters the helper. The original observer
exports and ABI remain unchanged; an older/missing DLL uses the complete Python
renderer. Device-level instruments and resource authorization remain in OT-715 code.

All 24 original OT-715 SEQ scores are compared against their Python renderer within
one signed16 unit. Selected full scores are byte-identical. Short program8 and
startup rendering continue through their original implementation. Pure synthesis
benchmarks and whole-phone measurements are reported separately in
[OT-715 host audio evidence](../devices/alcatel-ot715/ot715-melody-host-output.md).

## Optional exact host PCM transport

`phoneemu.audio.pcm_stream` can use the optional ABI1
`phoneemu_audio_pcm_size/effect/append/pending/finish` exports for an already matching
mono signed16 mixer. Its owned, continuously looping silent Sound supplies
callback space; a per-channel effect copies final PCM from a bounded FIFO.
This leaves the independent SDL postmix callback available for capture.
Neither source decoding, existing host format conversion nor caller gain moves
into this effect. With `transition_ms=0`, it performs no gain/sample arithmetic,
filtering or resampling. An explicitly requested nonzero host transition alone
uses the existing ramp implementation.

The main thread is the only producer and SDL's thread the only consumer.
Aligned x64 interlocked cursor operations publish complete copied bytes before
making them readable and prevent reuse until consumption is published. Wraps,
capacity checks and complete multichannel frame extents are bounded; ordinary
PCM remains byte-identical across callback partitions. An unavailable suffix
receives silence, without changing playback speed or concealing producer
starvation. The sixty-second allocation matches the existing host backlog bound.

Startup alone waits for two actual SDL callback extents, measured by the effect
rather than inferred from the requested buffer. A timely twenty-millisecond
producer can otherwise exhaust its first chunk while SDL renders ahead of the
next arrival. This bounded host lead does not change sample values, rate, guest
time or guest completion. `finish` explicitly releases a shorter completed
stream below that threshold. After playback starts, a later underrun receives
silence immediately; it never resets the startup threshold or hides a sustained
producer deficit. With no artificial producer lead, native memcpy postmix
captures of twenty-five timely twenty-millisecond chunks at both 8,000/256 and
22,050/256 were byte-exact on dummy and WASAPI output. The 8 kHz case previously
inserted 32 zero samples; the 22.05 kHz dummy case inserted 142. This isolated
host transport result does not assert whole-emulator realtime capacity.

The adapter uses public `Mix_RegisterEffect`, `Mix_UnregisterEffect` and
`Mix_GetChunk` APIs. It respects reserved slots, checks current Sound/chunk
ownership and retains its native state and buffer until SDL confirms detachment.
Finishing drains accepted bytes; the main thread's stop serializes with the
callback which mixed the final partial block. Cancellation, replacement and
close never stop a foreign Sound which recycled the slot. Manager, FIFO,
callbacks and cursors are host resources excluded from save states. Missing
exports, unsupported platforms or a mismatched mixer keep the original
queued-Sound path and SDL format conversion.

This transport avoids pygame's per-Sound finish/promotion race. In pinned
[pygame-ce 2.5.8](https://github.com/pygame-community/pygame-ce/blob/2.5.8/src_c/mixer.c#L268-L291),
the finish callback chooses its queue branch before acquiring the GIL; the
[producer](https://github.com/pygame-community/pygame-ce/blob/2.5.8/src_c/mixer.c#L1075-L1099)
can publish a new queue against a still-owned Sound after that choice. One
native Cow capture retained all 126 submitted codec frames but lost one entire
441-sample host Sound, with only silence between its intact neighbors. The FIFO
removes those intermediate Sound completions. This does not itself establish
realtime producer capacity or sufficient startup buffering: those are checked
separately in the [VOX investigation](../devices/alcatel-ot715/ot715-vox-distortion.md).
`tests/test_audio_native_pcm_stream.py` covers native byte/frame boundaries,
wraps, overflow, concurrent publication, ownership, unsupported-helper/format
fallback and real SDL draining; device captures remain separate evidence.

## Building

From the project directory:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py
.\scripts\build.ps1 debug
```

The default build script discovers an existing MSVC x64 compiler and linker.
Alternatively, supply an already downloaded/extracted Zig executable explicitly.
The recorded portable build used Zig 0.14.1. The builder targets
`x86_64-windows-msvc` with `zig cc` and its `lld-link` subcommand:

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py --zig .\build\tools\zig-0.14.1\ziglang\zig.exe
.\scripts\build.ps1 debug
.\scripts\build.ps1 release
```

Download or extract the compiler separately; neither build script downloads or
installs a toolchain. The example path is an ignored local tool directory, not
a compiler bundled with the emulator. An invalid explicit `--zig` path is an
error even with `--optional`. Omitting `--zig` keeps MSVC discovery as the default;
the packaging script can reuse a verified DLL previously built with either compiler.

The packaging script's `-Zig` option selects the independent OT-715 VOX decoder
compiler. It does not pass that path to this observer builder; build the
observer DLL explicitly first when using Zig for it. The VOX codec has its own
library, ABI and source/output metadata; see [package builds](build-packages.md).

The DLL needs no C runtime, Python headers, Windows SDK headers/libraries or
Unicorn import library. Zig compilation explicitly disables standard include
and library paths; linking uses `/NOENTRY` and `/NODEFAULTLIB`.
`build/native/build.json` records compiler paths, selected target, exact
arguments, source/DLL hashes and the Zig version when selected. MSVC compilation
and both linkers use `/Brepro`. A matching ABI, source hash, DLL hash and DLL size
allow reuse of the existing build, including while another emulator process
has it loaded. Changed or incomplete artifacts are rebuilt. The packaged DLL resides under
`_internal/w5200/native/w5200_native.dll`.

Source runs find the generated helper in `build/native`. On other platforms or
when it is missing/incompatible, `native_hooks="auto"` preserves the complete
Python implementation. `native_hooks="python"` explicitly selects that path;
`native_hooks="native"` requires the DLL and reports an actionable failure when
it cannot be loaded. Runtime snapshots report the selected backend and any
fallback reason. Architectural CPU snapshots remain unchanged.

## Optional live CPSR predicate

`pending_cpsr_hook(uc, callback, mask=0x80, value=0)` creates an independently
armed instruction-boundary gate whose callback requires a matching live ARM
CPSR. It retains the ordinary `arm/disarm/close` interface. The optional native
predicate avoids entering Python while the mask does not match; it reads CPSR
through the same Unicorn C register transport used by the existing MMIO guards.
It changes no guest register, instruction, deadline or interrupt state. This
uses actual instruction boundaries, including native MSR and exception returns,
without relying on translation-block boundaries or predicting successor PCs.

The ordinary pending gate defaults and ABI1 structures remain unchanged.
Separate optional CPSR exports validate an extended state layout. Missing,
older or incompatible extensions retain the exact per-instruction Python
predicate; `gate.predicate_backend` reports `native` or `python`. A native
register-read error also enters the original guarded Python predicate rather
than suppressing an eligible boundary. The mask must be a nonzero32-bit integer;
the value must fit inside it, and only ARM engines are supported.

Grouped gates retain their original slot and live registration order before
later sparse observers/admission metering. The native entry reports whether it
actually entered Python, so later native consumers retain their conservative
earlier-observer check. Stops and errors continue through the original guarded
callback. No stopped successor is admitted. Ordinary native entries keep the
same layout; the formerly reserved per-entry word carries only this invocation's
Python-entry marker. Existing committed-poll Python fallbacks publish it too.

Validation:38 focused checks pass with four intentional skips for native-only
checks in Python configurations. They cover register/immediate MSR, MOVS/SUBS/
LDM exception returns, failed ARM conditions, earlier-consumer CPSR changes,
cached translation, lifetime/errors, legacy fallback, read failure, grouped
ordering and exact pre-meter stop. The related pending/group/sparse/committed-
poll/native scope passes132 checks with22 backend/input-dependent skips.
A masked200,000-instruction synthetic loop retains exactly200,000 admissions.
Three-run medians were0.852s for the prior armed Python mask check and0.00714s
for the native predicate. These isolate observer overhead; they do not measure
whole-firmware speed or change the emulated clock.

Fresh source runs must load the rebuilt optional helper. An existing process
keeps its loaded DLL and capabilities; do not replace a helper library inside
an already installed group. A loaded Windows DLL may prevent rebuilding its
path. Build to a separate ignored/external output for staged verification, or
close its owning process before rebuilding the standard `build/native` helper
with the documented builder. Keep generated binaries and metadata out of Git.

## Explicit pending-consumer groups

`CoreMachine(grouped_pending_hooks=True)` optionally installs one native
instruction observer before the memory bus and later code observers. Its
independently armed consumers run in registration order; each checks the live
mask, so an earlier consumer can arm or disarm a later consumer for the same
instruction. The default is separate observers. The OT-715 opts in; LG W5200
and bare cores retain their existing default. Older DLLs and the Python backend
use separate observers even when a group is requested.

This API has an explicit stop contract: **a consumer must call the live
`uc.emu_stop` supplied during its callback**. Cached pre-dispatch or class-level
methods, direct native stops, and a replacement method called before the
callback returns bypass the group marker. Universal stop equivalence to
separate hooks is not provided. The four OT-715 consumers satisfy this contract.
Callback errors suppress later consumers and retain Unicorn's original
exception propagation. Recursive `emu_start` and nested grouped dispatch are
rejected. Temporary method wrappers restore class or instance lookup exactly;
a persistent replacement installed by the consumer is retained afterward.

Groups permit 32 registrations for their lifetime. Closed slots are not reused,
and callback storage remains retained until the whole group is closed. Member
registration and whole-group close require execution to be paused. Native
handles, active flags and callback storage are transient; complete save-state
loading constructs fresh observers and rearms work from restored device state.
No instruction, peripheral deadline, IRQ, or guest clock is advanced by grouping.

## Explicit stable reads and request latches

Optional ABI1 extensions retain original aligned ARM/Thumb LDRH/STRH execution
while moving proved MMIO callbacks into C. Missing exports retain the ordinary
Python route. Scalar-read rules verify live instruction bytes, full CPSR, PC,
effective address and width on every hit. A device publishes current values,
revokes missing values and refreshes changed values before execution. Reusing
an identical published value does not cache a successful code check. Ordered
read/store records retain diagnostic repetitions and the bounded recent ring;
warning/blocker boundaries use the ordinary callback.

The committed-zero helper executes the original load and observes its real
successor before stopping. Its native pending member is adjacent to the original
Python fallback, with the same stop/exception/admission ordering. Unknown CPU or
code context uses that fallback. An opaque Python observation revokes future
zero reads and transfers an already accepted load to the original pending
member, including observations between the load and successor. It never creates
device time or accounts an unexecuted instruction as work.

The optional request latch shares requested/status/deadline fields with the
device. A proved original store changes them at the architectural write hook,
before later write observers; exact mapped fragments only finish the existing
transaction. It never completes a request. Clock advancement and completion
remain device operations. Duplicate requests, uncertain stores, ring capacity,
overflow and unsupported contexts retain original validation and traps.

Python callback barriers publish deferred events before observations. Opaque
callbacks revoke device/read authorizations. Implementation-owned callbacks may
explicitly declare `_phoneemu_callback_kind='board'`: they may change CPU or
compatibility RAM but must not change the published device clock/registers,
routing or authorization policy. They still publish history and preserve the
original pending-load fallback. `CoreMachine.map_device(board_callbacks=True)`
declares this contract for its canonical reader/writer/fragment callbacks;
the default is opaque. OT-715's LCD opt-in additionally checks callback identities
before use, so replacements receive conservative invalidation.

Mutable native latches require passive event delivery. The supplied `Trace`
declares `deferred_events=True` in its own class: it records diagnostics without
guest/device effects. Custom trace classes must explicitly declare their own
promise; it is not inherited implicitly. Immediate custom event callbacks retain
Python device writes. Host pointers, learned rules and callback barriers are
excluded from save states; original integer/boolean fields are synchronized and
rebound to fresh storage on load. See the [OT-715 throughput evidence](../devices/alcatel-ot715/ot715-vox-distortion.md)
for the device predicates and validation scope.

## Explicit exact-address dispatch

`CoreMachine(sparse_code_hooks=True)` optionally installs one native code
observer before later ordinary code observers. Exact `UC_HOOK_CODE` registrations
with equal integer `begin`/`end` addresses use a native address lookup,
preserving the original Python callbacks, user data and registration order at
each PC. Other ranges and hook types still use Unicorn. OT-715 and LG W5200
opt in. LG installs the dispatcher after its early boot and ABI observers and
uses separate one-shot Unicorn hooks to restore image bytes after flash stores.
Bare cores default to separate registrations. Both models accept
`sparse_code_hooks=False` in the constructor for comparisons.
The optional `phoneemu_sparse_code_hash_size/filter` extension keeps the
original sparse-state ABI1 prefix and sorted-table exports intact. New helpers
use 2,048 buckets for at most 1,024 full-width keys, with bounded linear collision
resolution. A non-null node head marks occupancy, so zero and every u64 address
remain distinct valid keys. Helpers with only the original sparse exports use
the sorted table; absent sparse exports or the Python backend retain separate
registrations. Neither lookup caches instruction results or changes execution.

This is an explicit ordering contract: matching exact-address callbacks run
before later ordinary code observers. It does not preserve arbitrary
interleaving with range hooks. Callbacks may delete their own or later exact
registrations and add a callback at the current PC; active flags and linked
nodes preserve those live changes. Returned tokens belong to the engine and
are deleted through its public `hook_del`, rather than passed to native FFI.
The adapter retains Unicorn's public `hook_add` argument validation.

Stops must use the live supplied `uc.emu_stop`, with the same bounded stop
contract described for pending groups above. Cached/class/direct-native stops,
or a replacement called before the callback returns, bypass the dispatcher
marker. Recursive `emu_start` and whole-dispatcher close during callbacks are
rejected. Exceptions suppress later matching callbacks and propagate through
Unicorn's existing guarded wrapper; persistent method replacements survive
temporary-wrapper cleanup. Registrations retain callback storage until close;
limits are 1,024 distinct addresses and 4,096 callbacks per dispatcher lifetime.
Complete states reconstruct fresh host hooks; no dispatcher state is serialized.
Live additions at another PC also become visible at its next dispatch. Both
lookups share the same active-node dispatch, stop and admission-meter code.
`tests/test_sparse_code_hash.py` compares collisions, zero/full-u64 keys, all
1,024 address slots, live insertion/deletion, recursive dispatch and the original
sorted-export fallback; the existing sparse/group tests retain their ordering,
exception and stop checks.

The optional instruction meter is disabled by default. It records admissions
after matching callbacks, plus the last seen PC/size and whether that instruction
was admitted. A pending-group stop before the sparse observer publishes a
non-admitted boundary. Admissions are still pre-instruction events: later MMIO
aborts and CPU compatibility corrections require separate reconciliation and
must not be reported blindly as committed instructions. Metering adds no
Python callback for ordinary instructions.

When a `CoreMachine` explicitly selects both grouped pending hooks and sparse
code hooks, the optional `phoneemu_pending_sparse_size/filter` extension can
carry both dispatchers in one Unicorn instruction callback. The original
pending-group prefix and existing standalone filters retain their ABI. The
pending consumers run first, including native committed-poll members; their
stop or exception prevents sparse lookup and admission. Otherwise the live
sorted/hash sparse tail runs with its original callbacks and meter policy.

Fusion requires an explicit one-shot reservation between consecutive
`enable_pending_code_group(chain_sparse=True)` and
`enable_sparse_code_hooks(chain_pending=True)` calls. The core constructor
makes these calls before any guest execution. An intervening public CODE-hook
registration, guest execution, or hook/start-method replacement rejects the
reservation; it never silently moves an observer across another. The temporary
execution guard is removed before ordinary core execution. Public helper calls
without these selections keep separate registrations. Helpers lacking an exact
chain-layout match also retain the existing separate native dispatchers.

The pending group and sparse table remain independent logical owners. Closing
either disables only its own dispatch; the physical hook stays installed until
both owners close. Live callback insertion, deletion, arming, stop handling and
meter admissions keep their original order. Host callback fusion does not merge
CPU intervals, omit instructions or change the guest's work/timing budget.
`tests/test_pending_sparse_chain.py` checks these ownership and ordering rules;
the existing grouped, sparse, committed-poll and work-meter suites also exercise
the fused core route.

The optional `WorkMeter` reconciles final aborted attempts and completed CPU
compatibility operations separately. A scoped Thumb BX PC completes without a
native admission; its completion-counter delta supplies that one retirement.
An admitted, software-completed unaligned LDR PC remains completed even when
it branches back to its own address. These counters are diagnostic only and
neither change CPU execution nor determine a phone's timing budget.

## Optional mapped-fragment transport

`CoreMachine.map_device(native_fragments=True)` can opt a selected mapped bus
into the optional `phoneemu_fragment_*` ABI1 extension. Architectural stores
still execute and call the original Python `bus_write`/`device_write` once with
their original width. Only subsequent matching Unicorn mapped fragments may
consume that already recorded transaction in C. No device-register semantics,
instruction completion, deadline or clock policy is supplied by this transport.

`CoreMachine.device_transaction` retains its public `None`/tuple property.
Native fragment consumption immediately updates shared device/next/end fields,
so later Python observers see the same pending transaction and may replace or
clear it. Malformed, unbounded or otherwise unrepresentable observer assignments
retain the original Python object and its original fallback behavior. Direct
host writes, mismatched device/address/width and pending deferred history also
use the ordinary mapped callback. Existing scalar, polling and latch
invalidation still runs before transport; an owed journal flush is never
discarded merely to suppress a callback.

The original cached-MMIO struct remains an unchanged ABI1 prefix. Older
helpers simply do not install the optional fragment callback. Shared storage
and retained device identities are created lazily for opted-in mappings, and
device adapters exclude these host fields from complete states. Save preparation
reads the live property and rejects unfinished transactions; loading reconstructs
fresh devices, shared storage and callback ownership.
`tests/test_native_mmio_fragments.py` covers original-width split stores,
observer transaction mutation, mismatches, direct writes and owed history;
`tests/test_ot715_native_mmio_fragments.py` checks external-firmware state
round-trips and native/Python mapped-bus behavior. Other handset buses retain
their existing default.

## Optional live scalar sources

The additive `phoneemu_live_scalar_*` read exports can load a caller-owned
`ctypes.c_uint32` source on every original halfword access, selecting its low or
high half. The owning board updates that scalar through its existing mutation
path; the helper supplies no interrupt, mailbox, clock or register semantics.
It retains the ordinary scalar instruction/CPSR/effective-address checks,
interval authorization, write revocation, warning/blocker thresholds and ordered
history. The journal records the value at the actual load, independently of a
later source change. Every relearn replaces the slot's old source/shift, and
source objects remain owned until detachment. Missing exports retain the
constant-scalar and ordinary callback paths. `tests/test_live_scalar_mmio.py`
checks live changes, operand guards, source lifetime and optional-helper fallback;
OT-715's IRQ pending and outgoing mailbox adapters separately establish device policy.

## Optional passive byte-store journal

`NativeHooks.map_passive_write_mmio` can opt a proved passive device sink into
the separate ABI1 `phoneemu_passive_write_size/filter` extension. The board
must establish a finite byte budget which cannot throw or affect guest
readback. The helper still executes every original STRB, checking its live
opcode, complete CPSR, effective-address and source registers, plus an owned
live shared 32-bit guard on every acceptance. Supported forms are immediate
Thumb STRB and unconditional pre-indexed ARM STRB without writeback. Unknown
forms, wider accesses, exhausted budgets and full 256-entry buffers use the
original architectural callback.

The fixed host journal holds a complete OT-715 LCD row, whose independently proved
GRAM bounds permit at most 200 byte stores. Increasing host record capacity
does not change that board-owned limit, instruction work or device timing.
The exported layout size must match exactly; a helper with the earlier 64-entry
allocation retains its other native capabilities and uses ordinary mapped
writes for this optional transport.

Each accepted store records address, byte, original width, PC, CPSR and the
board-supplied observation time, then publishes the same shared Core fragment
transaction before later observers. The existing mapped-fragment transport
consumes it; observer replacements of that transaction retain ordinary
fallback and error behavior. Revocation and drains preserve accepted history
and in-flight fragments. The board replays records before every Python
observation and CPU return, with the captured context rather than the later
drain context.

A paired counter journal must be empty before acceptance. Acceptance suspends
its native permission, forcing the next main-bus access through the publication
barrier and keeping both histories ordered. After replay, `resume_peer` restores
only the previous counter permission in that same device interval; it never
restores an old cached read. Guard storage, callbacks and shared transactions
remain owned until detachment. Missing optional exports retain the complete
original mapped device. No default device, hardware clock, command decoder or
framebuffer policy is part of this generic transport.
`tests/test_passive_write_journal.py` checks instruction/context guards, bounded
publication, live guest-RAM guards, cross-journal ordering, observer mutation,
original exceptions and old-helper fallback. Whole-device correctness and
realtime capacity require separate device captures.

## Optional passive RAM-write counter

The additive ABI1 `phoneemu_counted_memory_write_size/filter` exports transport
an observer proved to increment only a diagnostic counter. Every original guest
store still executes. Each accepted access checks the complete live ownership
byte proofs, the bounded write span and the count's unsigned 64-bit capacity;
the shared count changes at the original pre-write observation. This transport
does not cache a successful ownership comparison or supply display policy.

The owner retains the live buffers and revokes permission before callbacks
that can change its observer policy. Unproved accesses use the original
exception-guarded Python callback, preserving its stop and exception behavior.
Missing exports or an incompatible optional layout retain the ordinary Python
observer; existing helper layouts and other exports remain unchanged. The
counter changes no guest instruction, clock, deadline or audio samples.
`tests/test_memory_write_counter.py` checks original memory/register effects,
live proof changes, later observers, revocation, buffer lifetime, boundaries,
overflow, exceptions and old-helper fallback.

## Optional compiled LCD observation

The separate `ot715_lcd_observer.dll` replays only bytes already accepted by
the passive journal. Its ABI2 entry point uses Python's stable ABI3.11 and a
GIL-retaining `PyDLL`; it has no dependency on the generic observer DLL or on
the GSM-HR decoder. Older Python versions and absent or incompatible libraries
retain the complete Python controller observer.

This companion performs the same high/low-byte framing, masked GRAM updates,
coordinate packing, pixel coverage and dirty-row accounting as `LCDWriteBus`.
It preserves each byte's counters, bounded history, digest and sequential
trace calls, including the original partial state when a trace raises. It
neither executes guest code nor invents panel responses. Eligibility requires
the already established GRAM display, original callbacks, bounded canonical
state and an existing framebuffer milestone; all commands and uncertain states
retain ordinary observation. The return value is a plain `Py_ssize_t`, avoiding
Python-object ownership ambiguity across ctypes.

`scripts/build_ot715_lcd_observer.py` uses local Python headers/import libraries
and an existing MSVC or explicitly supplied Zig compiler. Its independent
`lcd-observer-build.json` records exact source/output hashes beside the DLL;
the loader verifies them and the ABI before loading. Source builds search
`build/ot715-lcd`; packages use `ot715/native`. An explicit
`OT715_LCD_OBSERVER_LIBRARY` selects one exact candidate for validation.
`tests/test_ot715_lcd_observer.py` compares stateful masked rows, hidden edges,
partial bytes, full histories and trace exceptions against ordinary Python
observation. Loader tests cover stale identities, incompatible ABI and fallback.

An optional ABI2 export also performs the canonical production tracer's filtered
LCD accounting without a Python call per byte. It preserves sequence, recent
events, counters and suppression; detailed or custom tracing retains the
original entry point. The [review and isolated comparison](../devices/alcatel-ot715/observer-performance-review.md)
record its boundaries without claiming realtime audio continuity.

## OT-715 scalar publication setup

The OT-715 adapter reuses derived scalar publications only while freshly read
clock/count inputs remain equal. Every CPU interval still checks the live bus
owners, canonical DSP/timer read methods, offline/replay/rollover guards and
current ready status. Native loads retain their original per-instruction
code, CPSR and effective-address checks. Real timer programming and snapshot
requests refresh or revoke their values immediately. A missing owner or
overridden read method discards learned consumers; restoration relearns the
current diagnostic repetition through ordinary reads.

The setup avoids rebuilding identical value dictionaries and scanning already
revoked ready-status rules after a request/release pair. In five alternating
20,000-interval host-only comparisons, median process time fell from 0.219 to
0.141 seconds for unchanged inputs, 0.344 to 0.266 for changing counters, and
1.297 to 0.938 for ready/request/release intervals. These measurements use the
same real scalar transport and fourteen retained consumers, without running
guest instructions. Their last saving corresponds to about 78 milliseconds
over 4,336 intervals; it does not establish whole-phone realtime capacity.
`tests/test_ot715_dsp_read_publication.py` checks input/owner changes, immediate
revocation and canonical-method overrides; its external-firmware cases compare
CPU/device state and full MMIO history after override and restoration.

## Restoring an admission meter

`SparseCodeHooks.restore_meter(snapshot)` restores the scalar fields emitted by
`meter_snapshot()` on a stopped engine. It validates the complete schema,
native integer bounds and admitted/last-seen consistency before any mutation.
Closed dispatchers and restoration during sparse or pending callbacks are
rejected. Callback tables, pointers, native gate ownership and dispatch control
remain attached to the newly constructed engine.

A model state adapter must restore the matching CPU, device clocks and request
histories as one coherent state before resuming. Restoring this counter alone
does not reconstruct provenance or establish committed CPU instructions.
The API adds no native ABI change or device input. Its sorted/hash continuation,
nonadmission, malformed-state and callback-boundary regressions pass42 checks
with zero skips. The earlier combined sparse/chain run passed85 checks and
skipped6 deliberately unsupported Python-backend cases; those skips are not
passes. The four later position-consistency cases are included in the42 count.

## Ordered passive write sinks

The optional ABI1 `phoneemu_ordered_passive_write_size` and
`phoneemu_ordered_passive_write_filter` exports add a sibling pointer after the
existing passive-write allocation. The original allocation and exports remain
unchanged. Python enables the extension only when its separate size matches.
An absent or incompatible extension preserves the original single-sink path.

`NativePassiveWriteJournal.order_with(other)` pairs distinct, paused and drained
journals owned by the same Unicorn engine. Accepting a store revokes the sibling;
a pending sibling forces the original callback and publication barrier. Thus at
most one journal can hold unpublished records. Closing either journal revokes
and unlinks its sibling without discarding its history. Owners must still drain
and replay accepted records and resume the MMIO peer before closing.

OT-715 uses this extension for LCD command/data ordering. Its
[Run Run Run investigation](../devices/alcatel-ot715/run-run-run-performance.md)
records the scope and the absence of a demonstrated whole-game speedup.

## Verification

The counts and timings below describe the initial observer implementation
checkpoint. They do not report a new test of the current checkout. Later OT-715
observer, polling, audio and work-meter checks are recorded with their
[device evidence](../devices/alcatel-ot715/README.md).

`tests/test_cpu.py` runs the existing 50 CPU regressions under each available
backend. Additional tests verify fallback, alignment filtering, exceptions,
callback lifetime, ring wrap order, 64-bit addresses, and equality with actual
Unicorn block callbacks. Together these checks passed 114 tests on this host.

The initial isolated 6-million-instruction ARM load/store loop took a median
2.088 seconds with the Python alignment filter and 0.313 seconds with the native
filter (6.68 times faster for that workload). This synthetic result measures the
alignment hook only; end-to-end phone performance also depends on RTOS observers,
MMIO and rendering. The prototype and its benchmark are retained under
`scripts/perf-native` for comparison.
