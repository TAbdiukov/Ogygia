# Resource99 final analog and AFE cleanup

2026-11-04. This follows the actual [Feeling_Off low2 clear](shutdown-analog-low2.md).
It completes another native audio-cleanup leaf, not the handset power-off
milestone. Firmware and all archives below remain external.

**CONFIRMED CPU output:** from
`native-shutdown-low2-20261104-035500/pre-boundary.ppst`, the original image
writes H16 `80500208=0` at `080D8EAA`. The actual register queue advances
24/24→25/25, AM is26/26, and the resource99 stop13 has consumed its seven
notifications through native state2. `AnalogShutdownFinalZero` records that
separate output and its exact frame, source histories and accepted store.
All ten older low2 records, eighteen Wood queued outputs, earlier delayed zero
and resource99 FF remain unchanged. Documented R/W low5 become known0;
reserved upper11 remain unknown. A CPU zero is not a full physical zero read.

The next native H16 read at `080D8EE8` compares the whole word with zero.
Known low5=0 cannot establish that result. The separate profile option
`shutdown_final_policy="virtual-resource99-final-off"` therefore supplies
exactly one **explicit virtual test0**, after this actual final output and
completed stop/cleanup. This is selected under the user's virtual-shutdown
authorization and delegated Recommended decisions. Intrinsic and shipped
profile defaults remain strict. The earlier independent commanded-off input
remains spent once; its budget is neither reused nor reset. No IRQ, DSP result,
physical completion or full-word authority is granted by the new input.

The unchanged zero branch writes H16 `80000318=1000` at `080D8EF2` through the
existing documented W1S power-gate model. Its preflight binds the exact input,
native registers and unchanged power configuration; the observer records the
accepted CPU transition. It supplies no peripheral-ready effect.

**CONFIRMED native AFE confinement:** `OpaqueAFEFinalShutdownClear` then
represents only the previously authored operation bit0 at `80400020`, read
H16 at `080D8EF8`. The native same-port clear at `080D8EFE` leaves bit0 known0
and upper15 unknown. Board acceptance and the global native store are both
required, followed by the actual byte `45B78=0` store and exact register/NZCV
clobber path to `080D978A`. All32,768 compatible odd source halfwords converge
to identical registers and flags there in an isolated native-code proof.
Those mathematical fixture words are not live hardware responses.

The original C235633–235640 and416157–416168 support the clear/queue order;
the raw unlocked instructions determine the actual addresses, widths and
frames. Primary MT6223 Rev2.10 printed249 documents the operation R/W bit;
printed311 documents the analog R/W low5. Neither establishes reserved-bit
read values or physical completion.

Older owners retain their immutable input-time sources. Detached historical
1C/FF/zero and operation1 views are available only through these separate,
fully checked later output receipts. The final AFE receipt seals its original
source tuple and avoids recursive calls through the old programming owner.
It does not change any recorded source, actual bus word or functional read.
Later essential whole-word reads remain diagnostic.

## Actual runtime evidence

All paths are beneath the external OT208 `runs` directory. Each execution
copied consistent source before import and recorded `runtime_source_changes=[]`;
no contacts, guest patches, history reconstruction or desktop actions occurred.

| Capture | Actual boundary | CPU/device clocks |
| --- | --- | --- |
| `native-shutdown-final-zero-20261104-042000/pre-boundary.ppst` | Final CPUzero accepted; strict before `080D8EE8` | 217028203 / 541389035 |
| `native-final-off-before-afe-20261104-043100/pre-boundary.ppst` | New single test0 and CPU W1S accepted; before AFE read | 217028211 / 541389043 |
| `native-final-afe-clobber-20261104-044000/pre-boundary.ppst` | Native AFE store/flag/clobber complete at `080D978A` | 217028221 / 541389053 |

The last archive SHA256 is
`95cbdd5bc04aa4be27c7f00334d5fe2871640065f0d86fff06dfaff32d8579aa`.
The policy was selected prospectively in a normal archive before the read;
selection changed no CPU, RAM, clock or input history. Normal save/load after
the actual clear preserves the complete graph and fresh callback identities.

A subsequent unchanged continuation,
`native-final-cleanup-next-boundary-20261104-044100`, reaches a new H16 SIM
control read at `0817EE8A`, CPU221963902/device546324734. The previous finite
startup retry/zero-probe policy is spent and stops diagnostically there.
No `0808069C` final-shutdown entry, NVRAM/disk/FS return or RTC final power
command has yet been observed in this continuation. No storage flush or board
off event is claimed.

**Disproved implementation assumption:** the completed programming snapshot
also exposes its continuously maintained accepted-SHERIF-write cursor. Later
unrelated native outputs legitimately advance that scalar80482→81164; it is
not immutable request content. An initial attempt to save the later SIM
boundary therefore rejected the old full-snapshot comparison. The corrected
qualification accepts only a typed monotonic change to this single passive
cursor and compares every other field unchanged. It derives the original
captured cursor without rewriting any stored source or hash. Rollback,
boolean counters and semantic request changes still reject.

The corrected immutable41 continuation is
`native-shutdown-sim-retained-pre-read-20261104-045400/pre-boundary.ppst`, at
the same native read before execution, CPU221963901/device546324733.
It now saves and restores normally with all sources and partial masks intact.
Its explicit source-copy overlay provenance and unchanged-source runtime
manifest are external; the failed earlier captures remain preserved.

V41 adds three separate roots and one optional authority record. Exact V40
and earlier configurations may add only fresh unissued additions under the
strict new policy. Exact V40 still requires its FM IRQ spill/source/taint
history and V39 low2 receipt; BPI/cold-receive histories are retained. Current
archives require every new source, frame, authority and callback join.

Configured checks:39 component/native/actual-capture cases, zero skips,
including the exhaustive AFE proof, wrong-context/replay and rewritten-history
negatives, actual completed-capture load, full graph roundtrip and subsequent
functional-read refusal, plus the actual later SIM-boundary full-state
roundtrip after passive cursor progression. Eleven separate installed Machine/archive checks
also pass with the external pre-store fixture, zero skips. These groups do
not establish final handset power-off or physical keyboard acceptance.
