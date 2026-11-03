# Second operation echo before analog cleanup

## Actual source-cold scheduling difference

**CONFIRMED runtime:** external capture `source-cold-native-star-20261103`
stops at the second native FIR store080D97C4, CPU195371858. Diagnostic SHA256:
`d96ba874c2ca83bb66a9b65c2f2542aab6af709d12f9c1aa4a133d24bc4c96da`.
All16 CPU registers and CPSR match the earlier controlled second-copy entry.
The Wood_mid request127D8, playing handle3/stop0, AM0/0/2/2, spent seven
stop notifications and native state2 history also remain established.

The fresh schedule has only the original analog FF request, queue1/1 and
flags0001000101000000 at45B74. The nonzero read and low2-clear owners are
unissued; no partial1C or queued zero exists. The earlier captured order had
already run intervening L1AUDIO work, producing1C and queue2/1. That cleanup
order is not a prerequisite for the unchanged MED coefficient/configuration
routine. No host clear, queue update or completed hardware state is inferred.

The second-copy owner records this distinct branch as the immutable conditional
`pending_analog_ff_before_cleanup` proof. It includes the first queue/flags,
authored FF, documented low5 mask1F/unknownFFE0, and hashes of the original
analog and unissued low2 snapshots. The four-access MED configuration owner
propagates that same proof without changing its earlier cleanup branch.

## Narrow operation echo branch

**CONFIRMED raw; live B callback was unvisited at preparation:** native08184590
clears flag45B78 before0818459C reads AFE operation20. Therefore this branch
expects exact flags0001000100000000, queue1/1 with its sole FF and empty next
slot, the third consumed AM packet3/3 and the same Wood_mid/caller frame.
Flag77 remains pending; it is not silently cleared.

The OP owner requires canonical equality of the FIR and MED phase proofs,
the unchanged original FF snapshot hash and no partial/zero/third-output
metadata. Shared analog backing must still beFF. The original pending AFE
request, exact second16 stores, four configuration accesses, native control3,
839 output, genuine seven-event history and later native-open invalidation
retain their existing guards.

Only the existing documented R/W bit0 is represented as1; upper15 remain
unknown. The native same-port OR1 store, known900 configuration clobber and
reassert, both Board/global store observations, exact instruction path and
R2/NZCV disposal through08184B36 are unchanged. No new DSP readiness, engine
completion, sample, IRQ or virtual input is supplied.

The selected phase and predecessor digest are pinned at admission. An admitted
operation cannot switch between FF and1C or rebase its history. Only this new
branch adds a copied phase-proof field to its snapshot; old branch snapshots
and digest formulas remain unchanged. The [second VBI capture](pending-ff-second-vbi-evidence.md)
requires that same proof across the complete output prefix.

## Retained native B continuation confirmed

**CONFIRMED runtime:** the retained development run now reaches the actual
operation read0818459C at CPU195374938 with flags0001000100000000, queue1/1,
original analog FF and both analog opaque owners still unissued. Complete
capture `source-cold-native-star-retained-20261103/pending-ff-med-complete-to-operation-checkpoint`
has diagnostic SHA256
`a5392fcb6bc61821358e2b5428e3403d15786aed986ed4fd17f5a86549758586`.

The unchanged native echo/configuration tail then completes and publishes the
same phase proof. The subsequent VBI output also executes. The complete
`pending-ff-operation-vbi-next-boundary-checkpoint` under that same run has
diagnostic SHA256
`e3e8c213cd51267cebd109a3dc3f7b35353c66779f7ef463afcaab293482ede0`.
It stops at the real keytone precondition081880E6, CPU195376814. All four
FIR/MED/OP/VBI proofs are identical; FF, queue1/1 and the unissued analog
cleanup owners remain intact. No new keytone idle/start input has been issued
at this boundary. Thus the prepared B callback shape is now observed, rather
than merely inferred.

This was a retained native run with future model guards upgraded. One initial
proof rejection came from a held instance's stale bound MED snapshot method;
rebinding that unissued observer to the updated owner fixed the reference.
No guest state, input history or counters were reconstructed or reset. Fresh
constructors already bind the current methods. This evidence does not claim
a complete restart with every new source change loaded from reset.

## Validation and limits

95 OP checks pass with zero skips:66 existing checks and29 focused pending-FF
checks. The existing exhaustive32768-value proof still establishes convergence
of every unknown upper15 assignment. New native fragment tests cover both
Board/global observation orders and preserve ordinary RAM, backing and all
prior input histories. Missing/mismatched/malformed proofs, boolean/integer
substitutions, mixed cleanup states, changed queues/flags and missing store
observations are diagnostic.

The original new OP contexts are explicitly constructed from the actual source-cold
FIR/MED prefix and the earlier real OP callback capture, applying the raw AM
dequeue/flag78-clear shape. They are not a captured live B operation arrival.
Two additional checks now replay both store-observation orders directly from
the complete actual B operation capture above, with no constructed callback
fields or guest-byte changes. Both pass with zero skips. Their unchanged
native path preserves analog FF and old input histories through08184B36.
They use `OT208_PENDING_FF_OPERATION_CHECKPOINT` and the external image.

The later E6 input context still requires its own guard evidence; this output
slice creates no new input credit. No live firmware advance, new hardware
input, desktop control or Git mutation was performed for these regressions.
