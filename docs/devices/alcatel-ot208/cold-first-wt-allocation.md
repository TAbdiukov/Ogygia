# First WT stop after persisted cold boot

## Confirmed allocation and request

The genuine cold-Home Star route reaches the first stop producer at080E90CE
with R4=12700. The native registry at6B624 also points to12700; the earlier
12748 allocation is zero. Treating12748 as an intrinsic synth address was
disproved by runtime behavior.

The external pre-store archive is
`runs/persistent-cold-star-prestore-20261104-075600/pre-stop.ppst`, SHA-256
`05a91309c9d9de03d0c273e428ef6fbd16f6382ff5558b08c6bdd836e6de6e32`,
CPU85621705/device146942246. It contains the actual released keypad state and
no native key callback. It was saved before the original STRB; it contains no
reconstructed stop request or additional DSP input.

The registered handle retains the original callbacks, player1C54C and
parameters1C9EC. Those parameters select startup asset0828AFE4, length3A6
(934 bytes), kind1. The AM queue is still1/1. MED frame, first-start reply and
all existing output predecessors match the original first-stop contract.

Raw08187EA8..08187EFC allocates34 bytes through08001588, sets the state-bit
and list fields, then inserts the returned pointer into6B624. Supplied original
C `sub_18839C`,420198–420225, supports this allocation/list relationship;
its undefined-variable warning prevents treating that C as executable proof.
The matching family `l1audio/dspsyn.c`,686–707, names the operation
`DSPSYN_ObtainSmfHandle` and uses `get_ctrl_buffer`. The raw binary and actual
registered pointer establish the current addresses.

## Narrow compatibility behavior

`wt_stop_object.py` derives the first candidate from the native registry and
checks the actual R4 operand through the existing caller guard. Once the native
pre-store is observed, every later phase uses that captured pre-store R4;
the request address must remain that value+1. Current registry changes cannot
rebase an already recorded request.

The cold allocation additionally requires the single registered startup SMF,
unchanged callbacks/player/parameters, null native channel pointers, the unused
legacy allocation and exact allocation code. The legacy first-stop shape and
later owners retain their earlier contracts. No serialized field, policy
budget or history is reset. The ordinary store hook covers both actual stop
bytes,12701 and12749, including overlapping accesses; the owner checks the exact
one-byte native store at080E90CE.

The input policy remains the existing bounded seven notifications and42 ordered
H16 test words. These are deliberate virtual conventions. Native CIRQ/HISR,
task, buffer and AM operations execute normally; physical DSP sound, timing and
engine completion are not established by this adaptation.

## Actual next boundary

The immutable run
`runs/persistent-cold-first-wt-next-boundary-20261104-083000` executes all seven
notifications, all42 H16 inputs and the native control3 output without a WT
guard failure. Source changes are empty. It stops at a separate receive guard,
PC0818365E, CPU85631297/device146988595, before supplying that read.

Actual receive flags are current2/previous1002. AM remains10/0/2/1, with queued
shutdown callback080D97F5(arg0). The shutdown queue has not been drained:
VBI839 and native player-state2 have not yet occurred. No first-tone reply or
visible Star transition is established by this finite continuation.

The coherent pre-read archive is
`runs/persistent-cold-first-wt-pre-rf-20261104-083400/pre-receive.ppst`, SHA-256
`fea3c67cf3141b9bcf57395e5b6c0da8d15ac2da4c52aaa60061cf4577832266`,
CPU85631296/device146988594. A read-only native boundary stops before the
unaccepted receive read, preserving the actual seven-event history.

Validation:29 new external-fixture cases and56 original component cases
passed with zero skips; four original native ISR/HISR/task cases and24 separate
second-stop cases also passed with zero skips. The new native STRB tests
preserve all ordinary bytes except the actual stop flag and retain every
previous input/output history. Installed archive tests honor the native
deadline-reschedule boundary instead of disarming a pending transition; both
the first published notification and full seven-event pre-receive state
restore through the normal loader with complete graph equality.
