# Post-shutdown persisted reboot

## Confirmed cold storage and deferred caller, 2026-11-04

The native virtual-off capture in
`runs/native-virtual-power-off-20261104-061500` produced the external
`native-storage.json` container, SHA-256
`09e60d602323f9bd0fa5d46d7209a4bd0b7457d1ed9efd0ede63184c4bf70006`.
It contains the actual post-shutdown NOR volume and the associated virtual
record registry. Each reboot experiment uses a separate copied container;
the accepted original remains unchanged. This is distinct from changed-setting
durability, which has not been established by these experiments.

The fresh normal-Trace boot in
`runs/post-shutdown-pre-deferred-traced-20261104-070500` restores at CPU/device
clocks0. Its reconstructed container exactly matches the accepted container,
including nine sectors, four registry records and two native file paths.
The firmware executes two native decryptions and two native encryptions of
ST33A000/ST33B000 before the first deferred receive callback. The registry
remains unchanged; subsequent NOR metadata writes are native firmware behavior.
There are no manually injected contacts, guest patches or reconstructed request
histories. The normal configured boot Power6 press/release remains visible.

The genuine pre-read archive is `pre-deferred.ppst`, SHA-256
`4ca5ca61142309dc9fddbde3f3302ed4453520c5ac1952908bfac05e60cf7865`,
PC0818365E, CPU47025943/device94348660. All nine initial test words and eight
pending MCU commands are retained; no deferred word has been supplied.
The immutable source manifest records the checked Trace structured-counter
fix. An earlier normal-Trace attempt exposed that host diagnostic bug; the
separate trace-disabled attempt is not evidence of normal CLI completion.

## Narrow additional caller proof

The earlier persisted cold capture interrupted DRVHISR for this callback.
This post-shutdown volume instead interrupts native IDLE29798. Requiring only
DRVHISR1FB48 was therefore disproved by runtime behavior. The old DRVHISR
branch remains unchanged.

`receive_idle_deferred_context.py` admits only the already sealed persisted
first-pass IDLE source. It independently verifies the current native TASK/IDLE
registration, entry40000E75, stack400079E0+1F8, retained frame40007BD4 and a
bounded current saved18-word frame. Current callback R8/R9/R11 must match saved
R5/R6/R11 and the IRQ scratch words. It also requires the original first-pass
sealed inherited values. This proves the current frame; the earlier receipt
did not save its task stack and does not establish historical stack identity.

The raw copied IRQ save at40000984 loads interrupted R4/R5/R6 into R7/R8/R9;
the native IDLE path calls ARM mask-restore40000E28 and is interrupted before
its POP at40000E40. Both code windows, the IDLE body and callback dispatcher
are checked against the external image. The deferred helper itself uses
R0..R7/SP/LR, with no high-register argument consumption.

The enclosing provider still checks the actual first nine inputs, all eight
pending commands, original deferred slot, subsequent arg6/marker/NULL FIFO,
channel/gain, prior native filter/results and fresh third DTIRQ pair. Supplied
original C `sub_EBB94` (254368–254379) corroborates the ring enqueue;
`sub_27DF0C` (599603–599633) corroborates consumer increment before callback.
The raw binary establishes register inheritance where decompiler output is
insufficient. This change supplies no new value, request credit, event, IRQ,
physical RF measurement or DSP completion.

Validation:36 new external-fixture cases passed with zero skips, including
unchanged native three-read publication, atomic source/caller/width negatives
and full normal archive restoration. The24 historical persisted DRVHISR
cases also passed with zero skips.

At this intermediate boundary native Home had not been reached; neither the
storage restore nor this finite callback test alone establishes that milestone.

## Original tail remains with its original owner

The continued normal-Trace boot supplies the proved IDLE deferred triplet,
executes the original job cancellation and captures four replacement commands.
It then reaches the original job's final deferred result at0818365E. The
replacement owner was routing this shared PC into its own consumer before its
first nine words had issued. **DISPROVED:** capture of replacement commands
alone identifies the owner of every later deferred read.

The genuine original-tail pre-read is
`runs/post-shutdown-original-final-pre-read-20261104-071600/pre-original-final.ppst`,
SHA-256 `b15b7f33006d57eface73550671ccec76ba4ce5cadc185da527a4783370a10ce`,
CPU51344845/device100748586. The original provider has477 continuation words;
the replacement has zero. The replacement dispatcher now delegates this PC
until its own first nine words exist. The original provider must still pass
every native request, width, caller, cancellation, FIFO and marker guard.
No word, limit, history or status is transferred to the replacement owner.

The unchanged298-instruction continuation consumes the original triplet and
reaches the replacement's first input at081835CE:
`runs/post-shutdown-original-tail-routed-20261104-080400/pre-own-input.ppst`,
SHA-256 `481f73db7f539cc4039af7e9409478f6dda33d9542630203829d01773f60c7d1`,
CPU51345143/device100748884. The old provider now has480 words/all164 pending
commands; the replacement has four pending commands and zero supplied words.
The copied source manifest remains unchanged. All33 routing regressions pass
without skips, including native reads/publication, original budget retention,
complete archive roundtrip, width rejection and pre/post-nine dispatch.

The first replacement consumer has a different genuine native timing/FIFO
position from the earlier persisted seed. That is a separate validation gate;
no replacement input is supplied by this routing fix. At that boundary full
post-shutdown Home and changed-setting durability remained open.

## Replacement inputs retain their actual native context

The replacement's first read already passes every live code, caller, job,
command/commit, gain, callback-FIFO, fresh DTIRQ and marker guard. Its actual
first timing frame and FIFO cursors differ from the earlier cold volume.
The historical validator had fixed those metadata values to that earlier
capture. **DISPROVED:** one absolute frame or FIFO cursor identifies this
fresh consumer across persisted boots.

The validator now retains the first read's existing receipt: its original
device tick determines the TDMA frame and validation epoch; its typed FIFO
producer/consumer retain the proved three-row span. The live consumer still
checks the actual immediate/marker/NULL/deferred rows, original480-word
receipt, cancellation, four distinct committed commands, fresh43rd DTIRQ pair
and consumed42nd marker before recording anything. No missing receipt is
constructed from RAM, no clock/request is rebased, and no input is issued by
archive validation.

| Native metadata | Earlier cold volume | Post-shutdown volume |
| --- | --- | --- |
| First immediate frame/validation |630/631|629/630|
| First immediate FIFO producer/consumer |578/575|580/577|
| Following deferred frame/validation |631/632|630/631|
| Following deferred FIFO producer/consumer |581/578|583/580|

The deferred consumer joins the retained first context by the next actual
timing frame and three consumed/enqueued callback rows. Its live raw-code,
callback-row, saved older channel/gain, own request4, current requests5..8,
native old-job cleanup,44th DTIRQ pair and43rd marker checks remain required.
These joins also validate its later retained receipt; they do not substitute
the current live band or a later request's metadata for the first nine words.
The existing FIFO code evidence above establishes the producer/consumer
semantics; both rows of the table are independently observed native captures.

Normal execution supplies the nine separately labelled virtual zero words,
performs native conversion/filter/result publication, records four further
CPU commands and executes the old164 software end/free callback. It stops
before the replacement's first deferred read in
`runs/post-shutdown-job2-predeferred-20261104-082000/pre-deferred.ppst`,
SHA-256 `72019514adc108c07a0408033a38fad8d793134bd15b31045637977f3aeb1a39`,
CPU51504845/device100908586. The new owner has9 words/eight pending commands;
the original480-word receipt and all164 original DSP requests remain intact.
The native software callback does not mark a DSP request complete.

The following genuine continuation executes all three native deferred reads,
conversion/filter/publication and reaches the next immediate consumer:
`runs/post-shutdown-job2-pre-own5-20261104-083300/pre-own5.ppst`, SHA-256
`d780e5f0809f8cdb735242ab012fe6016e46b4faea9e52068e729c4c228cb7ad`,
CPU51505123/device100908864. It has12 new words, still eight pending commands,
and unchanged original/first-four/first-nine/end histories. Source manifests
remain unchanged; there are no new contacts, guest patches or imported
diagnostic histories.

The same explicit finite job2 policy supplies these deliberately virtual
zeros. The descriptor,2740 target, spent budgets and existing supported
prefix/CPU-credit boundaries are unchanged. Physical RF samples, companion
meanings, DSP results/status/ACK/IRQ/completion remain UNKNOWN. This is no
authorization or implementation of another receive job.

Validation: the first-context slice passes135 checks with zero skips
(16 new and119 historical input/output/end/deferred cases). The relative
deferred slice passes140 checks with zero skips (35 new context cases,
42 historical deferred and63 historical pipeline cases). Review additionally
found a missing lower timestamp bound in the retained first-nine validator;
the corrected check explicitly requires first-read tick <= last immediate
tick < native old-job entry. A retained earlier timestamp must fail even within
the same TDMA frame. Under that corrected source the combined run has140
passes and one new regression-fixture setup failure. The fixture must first
execute the actual deferred word before validating its later retained source;
the corrected negative then passes separately (one pass,19 deselected).
All141 distinct cases therefore pass, without claiming a single141-case run.
They include the
original native nine/three reads and result publication, normal complete
archive roundtrips, partial inputs,256 deterministic native steps, retained
history checks and changed/missing source/FIFO/timing negatives. New external
fixtures use `OT208_POST_SHUTDOWN_JOB2_FIRST_STATE` and
`OT208_POST_SHUTDOWN_JOB2_DEFERRED_STATE`, with the external unlocked image.
Full post-shutdown native Home and changed-setting durability remained
separate acceptance work at this boundary.

## Confirmed native Home after the post-off cold reset

The subsequent genuine cold-reset lineage now reaches native no-SIM Home:
`runs/post-shutdown-cold-home-after-credit-20261104-100500/cold-home-ready.ppst`,
SHA-256 `394f821c636659bc87691f052f4dfdd2580536e7bfd70e116ea7da8783460388`,
CPU85199092/device146931997 at0801C642. All17 stock readiness guards pass;
native frame8 visibly reads **Plaats SIM / Opties / SOS**. Its raw RGB565
SHA-256 is `b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
There are no native key callbacks and all contacts are released.

The lineage starts from clocks0 with the exact accepted09e60 post-off storage
container. It continues through genuine complete checkpoints as host guards
are implemented; it is not a single final-source uninterrupted reset run.
[The complete Home evidence](post-shutdown-cold-home.md) records each prefix,
the actual native548/1096/1644 credit path, unchanged source manifests,
native file operations and full-archive/pixel tests. All164 original and1128
new DSP requests remain pending, with3369 new virtual words consumed. No job
is skipped or marked physically complete. This lineage result is followed
by the independent single-source reset below. Changed-setting durability is
documented separately.

## Independent final-source clocks0-to-Home acceptance

The final checked first548 source also completes one fresh reset without any
warm-state input. The exact09e60 storage copy is restored at clocks0/remap0;
nine native NOR sectors and four codec records match the accepted container.
Read-only checkpoints remain within the same machine, with no archive load.
The source-copy and full execution hash checks both report no changes.

The resulting complete archive is
`runs/post-shutdown-continuous-cold-20261104-103500/cold-home-ready.ppst`,
SHA-256 `70d9c937b0f2a87b18f52eca89cfa0f21ef74063eec2147815f51572f51cb48d`.
It reaches0801C642 at CPU85199092/device146931997 after694.35seconds. All17
native readiness guards pass and frame8 shows **Plaats SIM / Opties / SOS**
with the same raw/RGB hashes above. Original storage stays unchanged;
all164 original and1128 new DSP requests remain pending,3369 new virtual
words are recorded, and there are zero native key callbacks.

[The complete cold Home evidence](post-shutdown-cold-home.md) records the
independent source/driver, full archives and three additional passing cases.
Cross-run inspection finds only the expected host run-batch counter difference
(26677 versus26731); every other graph node, alias, ordered history, CPU and
memory value matches. Normal roundtrip/256-step checks preserve that counter
and require exact full-state equality. Physical DSP/RF behavior and the chip
cipher remain UNKNOWN.
