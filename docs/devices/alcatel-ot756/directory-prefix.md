# Empty native directory-list prefix

Policy `ot756-memory-imports-owned-directory-prefix-v8` adds one guarded
zero-byte copy at original caller `0x15D26`. Native enumeration has found no
prefix records at this point; allocation, filtering, concatenation, source
freeing and pointer/count publication remain original instructions.
Validation status: **272 focused cases PASS, zero skipped**,111.64s, including
42 new directory-prefix cases. Original-reset021 separately completes two
owned no-ops, native temporary frees and publication/returns. Its whole run
remains **FAIL** at another protected fetch; native020 stays preserved as the
original strict import stop.

## Binary contract and native020 boundary

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All intervals are half-open, with no container offset. The copied ranges below
use the independently verified native scatter; they authorize no global
C-to-runtime alias.

| Raw file interval | C/decompiler address | Runtime interval | State/backing/lifetime |
| --- | --- | --- | --- |
| `[0xFD50FC,0xFD5398)` | `sub_30FD50FC` | `[0x15BA0,0x15E3C)` | Original Thumb body in copied executable RAM; native copy/remap lifetime |
| `[0xFD5398,0xFD53A8)` | Same routine's trailing pool | `[0x15E3C,0x15E4C)` | Copied data words, not instruction evidence |
| `[0xB2D6B0,0xB2DCC8)` | Not established separately | `[0x03B2D6B0,0x03B2DCC8)` | Original upper-ROM caller/code and literal pools; fixed image lifetime |
| `[0xB6B0EC,0xB6B0FC)` | Not established separately | `[0x03B6B0EC,0x03B6B0FC)` | Original Thumb4/ARM8/data4 bridge to odd `0x15BA1`; fixed image lifetime |
| `[0xFD5282,0xFD5286)` | Within `sub_30FD50FC` | `[0x15D26,0x15D2A)` | Original copied Thumb BL to `0x10E8C`; native copy/remap lifetime |

**CONFIRMED — BINARY; C navigation:** `sub_30FD50FC`, supplied-C lines
1451807–1452002, obtains a `0x3E80`-byte temporary buffer, filters native
directory records into80-byte entries and counts the prefix in `r7`. It then
allocates `80 * (u16[0x031609BA] + r7)` bytes and copies `80*r7` prefix bytes.
After this copy it frees the temporary buffer, appends the existing native
entries and publishes the resulting list/count. This empty-prefix case is
separate from the existing pair-table and hash-finalizer zero-tail contracts.

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** native020 reaches
`PC=0x10E8E`, `LR=0x15D2B`, `SP=0x03158CE8`, `CPSR=0x33` (Thumb SVC),
with destination `0x0300E4B4`, source `0x0304F4A0`, count0,
`r4=r7=0`, `r5=destination` and `r6=0x0315FB50`. The BL is at `0x15D26`;
`0x15D2A` is the return instruction. It loads the old temporary pointer into
`r0` before native free, so the imported return value is unused here.

The captured128-byte frame confirms destination/source at `S+0x50/+0x54`,
`S+0x6C=0x0315FBC0` and the output pointers at `S+0x74/+0x78`. The full
native frame is `0x90` bytes. Its final `0x10` bytes, including saved outer
`r7` at `S+0x88` and LR at `S+0x8C`, are **not captured in020**. No live
allocation header/trailer, descriptor, class-owner pointer or consumed global
record is captured in that run. Pointer geometry alone does not prove an
allocated buffer. Whole020 remains FAIL, as recorded in [status](OT756_STATUS.md).

**STRONG INFERENCE — BINARY:** the original upper caller's BL at
`0x03B2D8B8` uses the bridge above and predicts saved LR `0x03B2D8BD`.
Its saved outer record binds `S+0x74=outer+0x14` and
`S+0x78=outer+0x2C`. Native020's two output pointers imply outer `0x030072E8`,
but the saved word itself is outside that capture. V8 requires the live full
frame to agree. Native021 independently captures and confirms those previously
inferred relationships, as recorded below; it does not enlarge the020 capture.

## Bounded virtual no-op policy

`directory_prefix.py` validates this caller under the existing exact image,
copied import/code, Thumb SVC, stack, original BL/return and pending-handoff
contracts. It rejects a foreign unfinished bus transaction before ownership
reads. The active guard requires count0, `r4=r7=0`, `r5=destination`,
`r6=0x0315FB50`, a bounded `0x90`-byte frame and a bounded dynamic `0x30`-byte
outer output record. Consumed frame pointers and saved LR must match the
original caller. Unconsumed path data, a freed scan-buffer local and other
saved/local residue are not ownership conditions.

The original owner is `[0x0315FB50,0x0315FBE0)`; its consumed heap-profile
pointer at `+8` must be `0x03B83F1C`. The directory record is
`[0x031609A0,0x031609FC)`, with the existing-entry count at `+0x1A`.
The existing native pool validator derives each buffer's class and slot from
the image profile and verifies the live allocated header, shared trailer,
descriptor and owner. Required capacity is at least `0x3E80` for the source
and `0x50*u16[0x031609BA]` for the destination. Neither the observed pointer
nor a fitting allocator class is an ABI constant. The020 addresses fit
capacity280/class12 slot3 and capacity30720/class23 slot0 in the immutable
profile; their live allocation status remains unverified in020.

The two complete payload capacities must not overlap. Each allocation including
its header/trailer must also avoid the current frame, dynamic output record,
owner, directory record and every native copied range. Frame/output records
cannot overlap those global/copy ranges. These checks authorize only the no-op
memory primitive, not new allocator metadata or a rewritten directory.

**Virtual policy:** the zero-copy completion performs no payload read/write,
empty memory API call, NOR transaction or translation-cache operation. It
returns the existing status0 ABI and accounts one import with zero written
bytes, preserving other registers, banked state and condition flags. Status0
is unused by this original caller; the absent `0x0400E768` body and its physical
clobbers remain UNKNOWN. No digest, resource, output pointer, count, free or
function return from an original routine is manufactured.

Prepare and apply revalidate ownership. After completion, typed scalar history
checks the exact caller/return, distinct aligned pool addresses and zero
count/size/status; it never rereads freed allocations or retired stack/global
records. V8 changes state compatibility and rejects older-policy archives.
Other zero callers and every positive-copy contract retain their own guards.

## Focused validation

On unchanged fingerprint
`ee0fc0643c1611c0f59031b7e4ca7792787d06507b03d338a232688205035e84`,
base revision `c43a32969cc4c167a2c3ffef46370f3ef7e63479`, the following
selection passes **272 cases, zero failures, zero skips**,111.64 pytest seconds
(112.54 host seconds). It comprises42 new directory-prefix,197 existing imports,
20 lifecycle, six selected hash-tail and seven selected copied-data cases.
`OT756_FIRMWARE` is configured to the exact external supported image.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler `
  tests/test_ot756_directory_prefix.py `
  tests/test_ot756_rom_library.py `
  tests/test_ot756_startup_lifecycle.py `
  tests/test_ot756_hash_tail.py::test_exact_four_native_records_and_relocated_frame_return_zero_without_payload_or_cache_work `
  tests/test_ot756_hash_tail.py::test_zero_tail_history_restores_before_and_after_return_without_owning_reused_frames `
  tests/test_ot756_copied_data.py::test_owned_two_byte_copy_changes_mutated_data_only_and_preserves_cpu_nor_and_neighbors `
  tests/test_ot756_copied_data.py::test_mutable_copied_data_and_retired_history_restore_without_expired_resource_or_frame_reads `
  --junitxml=artifacts/shared/ot756-port/directory-prefix-v8-focused-001.xml `
  -q
```

The controlled original fragment starts at15D1A, executes the original BL15D26
and stops at return15D2A **before native free**. Its seeded allocator metadata
is synthetic; it does not prove a native allocation, free, full enumeration or
reset-to-copy path. Alternate fitting classes/slots establish capacity-derived
validation rather than a fixed class12/class23 rule. Zero effects, malformed
ownership, revalidation, retired history, live state and prior-policy rejection
are covered. The original native020 strict failure remains unchanged. Native021 results
below establish separate reset-run ownership/free/publication evidence.
Reports remain ignored under `directory-prefix-v8-focused-001.{json,xml,log}`.
No full-regression or packaging acceptance follows from this selection.

## Original-reset021: two owned prefixes and native retirement

**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER:** unchanged fingerprint
`ee0fc0643c1611c0f59031b7e4ca7792787d06507b03d338a232688205035e84`
continues original reset with fresh writable NOR, source16/startup contact and
32 explicit virtual ticks per returned opportunity. Each of two calls has five
separate observations: pre-import candidate, no-op completion, original free
entry, original free return and native enumeration/publication return.

| Native call | Destination | Temporary source | Dynamic outer record | Published count |
| --- | --- | --- | --- | --- |
| First | `0x0300E4B4` | `0x0304F4A0` | `0x030072E8` | 3 |
| Second | `0x0300F204` | `0x03056CA4` | `0x03007400` | 3 |

Both full0x90-byte frames use SP03158CE8, saved LR03B2D8BD and the live
outer/output relationships above. The previous020 final0x10-byte capture gap
is now resolved by separate021 snapshots. Both capture the original owner/
profile, directory count, pool bounds `[0x03002324,0x0312EEA8)`, class-owner
pointers, headers/trailers and20-byte descriptors before the production guard.
Each source is a live class23/capacity30720 slot; destinations are live
class12/capacity280 slots. These are actual observations, not newly fixed ABI
classes. The second source and destination differ from the first.

At `0x15D2A`, the guard observes only virtual status0/return and one additional
import with zero written bytes; the full frame and captured registers/CPSR match. Banked-state preservation
is covered separately by the architectural-state fixtures.
The intercepted `BX` does not execute or advance the instruction-entry count:
last executed instruction remains `0x10E8C`. Native instructions then load the
old temporary pointer, call free at `0x1B5A0`, clear its allocated-header bit
and decrement the actual descriptor used count from1 to0. Native free returns
to `0x15D30`. Subsequent original list construction publishes destination and
count3 and returns at `0x03B2D8BC` with `SP=S+0x90`. No free, list payload,
pointer/count or original function return is injected by the host.

Native scheduling reaches43 distinct initialized TCBs,48 runnable-state
publications (including readmissions),84 ready-queue entries (one head/83 tail
links),42 creator returns and20 selector entries. Thirty native switch/save/
restore paths include21 distinct initial entry/trampoline-plus-next pairs and
nine noninitial saved-frame resumes plus following instructions across eight
previously started TCBs. The resume target is original scheduler return
`0x03B80F26`; this is actual context continuation, not21+9 distinct task starts
or an IRQ wakeup claim. IRQ entries/causes remain0. C000 readiness/wait and
generated-RAM execution remain unobserved, so M3 stays partial.

All980 detailed events fit below1024 without truncation or observer errors;
the separate counter-only NOR-source census is12,697. Future IRQ investigation
must make the harness's pre-instruction phase transitions idempotent across
interruption/retry before relying on its phase observations. Current021 has
zero IRQ entries and zero observer errors, so that future harness limitation
does not invalidate its captured no-IRQ sequence.

Whole021 is **FAIL**, exit1, at protected fetch `0x02ED6D28`, raw `0x6D6D28`,
width2, Thumb SVC `CPSR=0x33`, `LR=0x03C4E8FD`, `SP=0x03150548`.
The next lower-NOR instruction has not executed; the terminal NOR mode and
its complete calling ABI are not captured. The128-byte terminal frame is a
bounded diagnostic snapshot, not permission to expand executable backing.
Work is23,352 returned quanta /23,353,000 requested instructions /
8,849,541 pre-instruction entries; imports17,215 calls/416,141 bytes. NOR has
no completed/pending operation or delta, and execute-view repair/retry is empty.
The native128×160 logo retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Ignored artifacts are under `m3-context-observation-021/`. Component PASS is
limited to the two owned empty-prefix imports and original free/publication/
return stages. The ordinary CLI manifest's generic no-task-dispatch-pass
limitation remains archived; the passive observer establishes only the scoped
entries/resumes above. Home, gameplay, native settings, natural IRQ wakeup,
full regression and current packaging acceptance remain unproved.
