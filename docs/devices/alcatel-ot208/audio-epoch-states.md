# Retained audio epochs and native queue wrap

## Confirmed request boundary — 2026-11-03

The real image reaches its fifth playing-stop path after the fourth native
keytone completes. External capture
`fifth-stop-hash-20261103-233159/before-stop.ppst` is coherent at080E90C4,
CPU202240057. The native table jump reaches080E90CE;080E90CC is table data.
The fifth stop is selected by actual native playback/request state, not by a
host key label or screen identifier.

**CONFIRMED:** the consumed AM queue has producer/consumer9/9. Its next wrapped
slot,45BC4, still contains the original native shutdown callback080D97F5 and
argument0. Raw080D976A..080D977C computes the slot, loads callback/argument,
increments the consumer and calls the callback. It does not clear those two
words. Requiring zero bytes at a wrapped unused slot was a disproved emulator
hypothesis.

`VirtualWTStopCycle` retains the actual80-byte AM baseline already present in
its state. Before the first wrap the zero-slot guard remains. After wrapping,
only the supported native start/shutdown callback pairs are accepted as stale
contents of an unused, drained slot. The original three enqueue stores must
still be continuously observed in order. Each store checks the slot against
the captured baseline plus earlier accepted stores; even an identical callback
value cannot substitute for a missing fresh store. No guest slot is cleared or
patched, and no new state field is needed.

The regression executes the real fifth pre/store/commit with virtual inputs
disabled. The original three enqueue instructions are separately exercised in
an explicitly synthetic pending-enqueue component fixture. That latter test
does not claim a real seven-event fifth stop or hardware completion.

## Manager and complete states

`AudioRuntimeEpochManager` retains independent rows from serial4 onward. Each
contains its own stop, opaque clear, analog shutdown, programming, start and
queued-power actors. Earlier budgets and request evidence are never reset.
Only the next real native pre-store instruction can add a runtime row, after
the preceding start reply and original WT provenance guards are satisfied.
Failed tentative guards leave the existing phone and its histories untouched.

Archive loading checks the exact manager/row/actor reference graph, contiguous
serials, separate resource identities, a128-row bound and the six active root
aliases. A private replacement receives only unissued constructor scaffolds
before normal decoding. Every saved actor field remains mandatory. After
decoding, callback ownership, complete predecessor lifecycles, notification
budgets, native request/wait joins and authority ledger slices are checked for
every row. Active aliases must already identify the final saved row; they are
not repaired after decoding.

Exact older identities may add only a manager wrapper around their genuinely
decoded existing serial4 actors. This does not reconstruct a missing request,
reply, timer, enqueue or input history. Current archives cannot omit the manager
or any later actor. SIM-policy compatibility remains independently guarded.

**CONFIRMED:** a normal two-row save/load at the actual fifth080E90CE
pre-store boundary preserves the complete graph, CPU, clocks, memory and old
budgets, with zero fifth-stop notifications supplied. Saving at an armed
deadline transition remains unsupported; the regression stops at the earlier
coherent boundary rather than clearing scheduler guards.

Validation is in `test_ot208_audio_runtime_epochs.py`,
`test_ot208_audio_epoch_states.py` and `test_ot208_wt_stop_wrapped_slot.py`.
Malformed lists, aliases, serials, missing actor histories and future rows
without an actual pre-store are rejected. All firmware and captures remain
external. This slice makes no physical DSP, sound or new UI acceptance claim.

## Later native Hash and IMEI regression

**CONFIRMED:** the integrated fifth stop completes its own seven notifications
and42 ordered reads, CPU cleanup, programming6 and start5. It reaches native
Hash handler return0801F1B8 at CPU202366549. The clean capture is
`native-star-hash-clean-20261103-234400/boundary.ppst`, with an empty source-change
list. Its complete serialized graph, CPU, memory blobs and diagnostics equal
the earlier `native-star-hash-current-20261103-234100` capture; only archive
creation time differs. The earlier manifest truthfully retains its concurrent,
uninvolved SIM-source change and is not rewritten.

The accepted-write observer order is part of the regression: all fixed earlier
start observers receive the authoritative SHERIF write before the managed
current request validates their cursor. No request guard is relaxed.

**CONFIRMED:** subsequent explicitly internal0/6/Hash contacts execute the
native `*#06#` handler0804395C and IMEI response08069020. The actual response
return archive `native-imei-20261103-234128/hash-final.ppst` is at080690AA,
CPU203979993/device465100744. Native frame47 displays the firmware's
`IMEI:135790246811222` and `SVN:010 01` text. Five separate managed rows4..8 and
all older budgets survive a complete save/load comparison. Original native
DSP commands remain pending; unknown masks remain partial. The V27 archive
explicitly preserves the older BPI output's unknown `None` rather than
reconstructing a lost value.

These cases are covered by `test_ot208_native_hash_epochs.py` and
`test_ot208_native_imei_epochs.py`. The contact probes are headless development
inputs; they establish native firmware UI execution, not physical keyboard
acceptance or network registration.
