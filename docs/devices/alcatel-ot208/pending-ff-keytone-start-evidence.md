# Pending-FF case for the bounded keytone policy

## Actual native ordering

The source-cold internal-contact probe demonstrated that native MED can start
the distinct Wood_mid request before the later analog idle/refresh cleanup.
The first FF output remains pending, the analog read and low2-clear owners are
unissued, and the register queue contains only its consumed first FF (`1/1`).
The earlier controlled path had already produced partial1C and queued zero
(`2/1`). These are different observed native schedules; cleanup is not a
prerequisite of the source-only FIR copy or known R/W configuration helper.

The complete retained development checkpoint is
`runs/source-cold-native-star-retained-20261103/pending-ff-operation-vbi-next-boundary-checkpoint`,
diagnostic SHA256
`e3e8c213cd51267cebd109a3dc3f7b35353c667779f7ef463afcaab293482ede0`.
At CPU195376814/device222031091, native PC is `081880E6`, the essential playback
idle precondition. Shared MCU control remains3; neither bounded keytone input
has been spent. This retained development capture does not establish a final
source-cold STAR transition.

**CONFIRMED runtime:** the real second16-word FIR, MED900→100→900 cycle,
opaque operation-bit echo and second838 output have completed. All four
preserve the same immutable `pending_analog_ff_before_cleanup` proof. Its
historical flags `0001000101000000` describe the second-copy phase. The
unchanged native clock helper clears45B78 at `08184590`; current flags at the
idle read are therefore exactly `0001000100000000`. Queue producer/consumer
remain1/1 with `(80500208,FF)` followed by an unused zeroed slot. AM is native
`10/0/3/3`, with the same consumed Wood_mid packet. No partial1C or queued-zero
history is created by the host.

Raw `081880E6` tests idle before its actual `STRH1@08188108`, initial poll at
`08188112` and `Sleep2@08188136`. Supplied reference C `sub_1883F0` corroborates
this order; raw instructions and actual runtime state determine the guard.
The [existing proposal](virtual-keytone-start-proposal.md) records the meaning,
finite scope and separate approval of the two deliberate virtual inputs.

## Exact compatibility extension

The existing policy remains intrinsically disabled. No constructor API or
profile selector changes. Before permitting this alternate case it requires
canonical equality of all four completed output-owner proofs, including the
proof retained inside the actual second838 request. Types, exact proof shape,
queue payload, documented/unknown masks and both historical hashes must match.
The ordinary current flags and exact1/1 queue must also match.

The selected proof is published in the keytone snapshot only after every
first-idle guard succeeds, then remains bound by the existing predecessor
digest. Old-path snapshots and digest construction retain their format.
Any captured later zero/thirdFF output, mismatched proof or changed queue is
diagnostic. In particular the pending-FF case cannot borrow the earlier
controlled `2/1`, `2/2` or `3/3` history, or invent an unexecuted cleanup.

The already approved input budget remains one virtual idle0 and one virtual
start2 after its continuously observed **new** MCU request1, retained authored
first poll1 and actual native Sleep2 call/return. The real device/kernel
chronology, runnable timer, first subsequent iteration, absolute write cursor,
rewrite invalidation and no-held-token-bootstrap guards are unchanged. Idle0
does not change authored3; only the MCU store creates1; test2 never overwrites1.
The initial startup reply and seven prior stop notifications stay spent.

**UNKNOWN:** the subsequent native wait's actual queue evolution in this
schedule, physical DSP readiness, samples and completion. A future second FF
or other native request must be captured and investigated; it is not covered
by the earlier controlled zero/thirdFF route. No extra virtual value, IRQ,
notification or successful audio engine is supplied.

## Validation

The configured component/native union passes98 checks with zero skips:65
existing checks and33 new pending-FF checks. The native regression restores
the matching external checkpoint and runs unchanged instructions through
idle0, the actual newSTRH1, retained first poll1 and the real Sleep2 call. It
stops before executing the sleep. Ordinary RAM/SRAM and all completed output
histories remain unchanged; no synthetic cleanup, callback call or guest patch
is used. Start2 remains unused and no sleep return is claimed.

Negative cases cover missing/mixed/canonically different proofs, current flags,
queue replay, later output records and unsupported future queue states.
Explicitly synthetic future-wait component cases check the unchanged finite
budget; they are not evidence of a live wait return. Compilation and whitespace
checks pass. Tests use `OT208_UNLOCKED_FIRMWARE` and
`OT208_KEYTONE_PENDING_FF_CHECKPOINT`; missing external evidence skips.
