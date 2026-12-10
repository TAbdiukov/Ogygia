# Post-shutdown cold Home

## Confirmed cold-reset lineage

The actual post-virtual-off storage container reaches the original no-SIM
Home through a genuine cold-reset lineage and normal complete-state
continuations. The native128x128 frame reads **Plaats SIM / Opties / SOS**.
All17 stock `NoSIMReadyCheckpoint` guards pass at0801C642,
CPU85199092/device146931997. There are no native key callbacks and only the
configured released boot Power6 edges.

The accepted source container is
`runs/native-virtual-power-off-20261104-061500/native-storage.json`, SHA-256
`09e60d602323f9bd0fa5d46d7209a4bd0b7457d1ed9efd0ede63184c4bf70006`.
It remains unchanged. Its separate copy is restored before the first CPU
instruction: clocks0/0, remap0, nine native NOR sectors and four coupled
virtual-codec records. The reconstructed container exactly matches that
accepted source. The [initial reset and IDLE proof](post-shutdown-persisted-reboot.md)
records this prefix.

This acceptance joins source-stable native continuations. Host compatibility
code changed between complete checkpoints as the observed guards were
implemented. No diagnostic RAM/JSON, warm CPU state at the initial reset,
missing request receipt or reconstructed age is imported. This initial
acceptance is distinct from the subsequent single final-source clocks0-to-Home
run confirmed below.
The recorded captures are under `%LOCALAPPDATA%/w5200emu/ot208/runs`.

| Genuine complete checkpoint | CPU/device | Evidence |
| --- | --- | --- |
| `post-shutdown-pre-deferred-traced-20261104-070500/pre-deferred.ppst` |47025943/94348660|Fresh post-off volume; initial nine words, before first deferred read|
| `post-shutdown-original-tail-routed-20261104-080400/pre-own-input.ppst` |51345143/100748884|Original164 drained under its original owner; replacement0 words/four commands|
| `post-shutdown-job2-predeferred-20261104-082000/pre-deferred.ppst` |51504845/100908586|Own9/eight pending commands; real old-job software end/free|
| `post-shutdown-job2-pre-own5-20261104-083300/pre-own5.ppst` |51505123/100908864|Own12; original and first-nine receipts retained|
| `post-shutdown-persisted-cold-home-20261104-084500/checkpoint_own548.ppst` |73168740/122668555|Own1641/548 commands; first empty read still unissued|
| `post-shutdown-first-credit-return-20261104-095500/actual-credit-return.ppst` |73491225/122991040|Native548 increment/store/return observed; own1644/548 pending|
| `post-shutdown-cold-home-after-credit-20261104-100500/cold-home-ready.ppst` |85199092/146931997|Exact native no-SIM Home; own3369/1128 pending|

Each execution manifest records unchanged copied source. The original
storage, all164 original pending DSP commands,480 original continuation words,
replacement first-four/first-nine/first-deferred receipts and completed native
credit receipts remain intact. The firmware does not need to finish its
background receive job before rendering Home.

## First empty callback retains its real source

The final immediate own547 receipt has epoch765/766/179 and FIFO1124/1121.
The following empty callback has frame/validation766/767 and FIFO1125/1124.
DTIRQ remains disabled, with exactly179 asserted/withdrawn requests. The
already retained prior-frame request pair is required; an empty interval
does not create another timing token.

`receive_job_epoch_first_empty_context.py` captures the actually completed547
progress before admitting the first empty word. Its primitive
`exhausted_interval_source` row retains the latest input, triplet, batch and
job metadata. Historical validation joins the own547 command/commit, first
deferred receipt, gain, normal flags, three-row callback FIFO and actual prior
epoch. The native empty callback then advances that FIFO by one producer and
three consumer entries. Its code, caller, saved channel/gain, empty queues,
disabled timing and consumed/fresh marker guards remain required.

The established legacy context630/578/575 keeps its existing receipt shape
and fixed historical lane. A different consumed context requires its captured
source row; its current clock, ordinary limit or missing receipt cannot
recreate one. There are no new serialized owner fields. The existing bounded
trace projection excludes this historical row.

The three supplied zero halfwords remain deliberately virtual test inputs of
the already selected finite job2 policy. They are not physical measurements,
no-signal values, recovered companion meanings, DSP status or completion.
The helper creates no IRQ, timing event or ordinary-memory credit store.

## Native credit arithmetic and complete archives

The real caller supplies increment548 with old limit548 and target2740.
Original CPU instructions compute1096. The coherent pre-store still has
ordinary limit548 even though R2 already holds1096. The native store, next-PC
commit, leaf exit and caller return are observed at device ticks122991034,
122991035,122991038 and122991039. There is no clamp. The owner admits later
credit only after that actual return; a computed register or stored ordinary
word alone is insufficient.

The return archive SHA-256 is
`7e3d80d76a598cab022a992cee8cb520f2c567bd648e28c52b16883870a87d7e`.
The pre-store archive SHA-256 is
`5e5e51153f0aa2d01f07c5c273fa1864a7accbb3d7ad48f7eac74d17b2ebe73c`.
The subsequent background scan executes the second native release to1644
through the already checked algorithm. Both complete receipts are retained
at Home. All1128 new DSP requests remain explicitly pending; native software
publication/cleanup does not establish physical DSP execution.

An earlier external driver selected a nonexecuted caller halfword and missed
the return checkpoint. That disposable diagnostic is preserved under094000.
The095500 run restarts the genuine pre548 archive and captures actual native
entry/store/return. No receipt or age from the failed driver is imported.

## Native pixels and storage checks

The complete Home archive SHA-256 is
`394f821c636659bc87691f052f4dfdd2580536e7bfd70e116ea7da8783460388`.
Native frame8 comes from59CE0. Its raw RGB565 SHA-256 is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`;
decoded RGB SHA-256 is
`723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290`.
Native RAM, recorded raw/RGB and decoded PNG agree byte-for-byte. The native
setup/code, screens36E5/36E5, handlers, Star conversion, released matrix,
empty key ring and IRQ registration are verified by the stock observer.

The firmware completes two native decryptions and two native encryptions of
ST33A000/ST33B000 through the labelled virtual codec. Four registered blocks
and15200 registry bytes remain recorded. Physical chip-cipher behavior stays
UNKNOWN. Changed-setting durability has its own separate language/storage
acceptance work.

## Confirmed single-source cold reset

The independent final111-source reset restores only the accepted09e60 storage
copy at CPU/device clocks0 and remap0. Its nine NOR sectors and four codec
records reconstruct the accepted container exactly. It uses no warm-state
loader. The copied storage is read-only and the accepted original remains
unchanged.

The complete archive is
`runs/post-shutdown-continuous-cold-20261104-103500/cold-home-ready.ppst`,
SHA-256 `70d9c937b0f2a87b18f52eca89cfa0f21ef74063eec2147815f51572f51cb48d`.
It reaches0801C642 at CPU85199092/device146931997. All17 stock guards pass;
native frame8 has the same **Plaats SIM / Opties / SOS** pixels and hashes
above. The run retains3369 virtual words,1128 pending new commands and164
pending original commands. There are zero native key callbacks and all
contacts remain released.

The entire reset completes in694.35seconds, including read-only checkpoints
in the same machine. No intermediate archive is loaded. Source-copy and
execution change lists are empty. The external driver SHA-256 is
`fd3df86bddd34316a9461b476e180747c8cb3977b01cd21d54b2372a7635c311`.
There is no request-age reconstruction, extra CPU/RAM patch, skipped job or
claim of physical DSP/RF completion.

The independent result matches the earlier lineage across all52599 graph
nodes, CPU, memory, NOR, model aliases and ordered histories except the
explicitly recorded `quanta` run-batch counter:26677 versus26731. That counter
increments per `cpu.run` call; the earlier lineage made54 additional batch or
single-step calls. The comparison preserves and reports that difference.
Normal archive roundtrips and256-instruction continuations still require
exact full-state equality, including that counter.

## Validation

The final legacy-preserving first548 source passes111 checks with zero skips
in492.80seconds:22 new source/native-credit cases and89 existing empty,
native-observer and following-output cases. The Home acceptance file passes
six checks with zero skips in173.10seconds. These cover the reset/storage
lineage, all17 native guards, RAM/RGB/PNG, native protected-file calls,
pending background jobs, complete archives,256 deterministic no-contact
instructions and exact dummy-SDL shared-window projection without guest
execution or contacts.

External fixture selectors are `OT208_UNLOCKED_FIRMWARE`,
`OT208_POST_SHUTDOWN_JOB2_FIRST_EMPTY_STATE`,
`OT208_POST_SHUTDOWN_JOB2_FIRST_CREDIT_RUN` and
`OT208_POST_SHUTDOWN_COLD_HOME_RUN`. The historical groups additionally use
their existing first-credit fixtures. Missing external fixtures skip; these
reported runs supplied every required fixture.

The continuous-reset acceptance adds three distinct passing cases with zero
skips. Its first invocation passes the zero-reset proof and complete-state
roundtrip/256-step checks. An additional full cross-run identity assertion
fails because the two runs have different batch counters; the corrected
assertion explicitly verifies that sole counter difference and matching
pixels (one pass, two deselected,72.32seconds). This is not a claim of a single
three-case invocation. The external selector is
`OT208_POST_SHUTDOWN_CONTINUOUS_COLD_RUN`.
