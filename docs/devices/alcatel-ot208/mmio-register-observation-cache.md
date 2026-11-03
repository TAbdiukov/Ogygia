# Per-transaction register observations in Board dispatch

The full-reset trace contains2,280,708 MMIO accesses. TDMA-counter80200000
accounts for734,795 reads; retained EMI80010050 accounts for572,048 reads and
572,049 writes. These three groups are82.4% of the captured accesses.

Every access previously walked the complete owner chain with repeated native
CPU register queries for the same PC/SP/operands. A common read performed127
queries inside `read_value`; the same transaction now observes four distinct
registers once each. EMI writes use seven observations including the separate
unchanged access-log PC read, instead of110.

Only `OT208Board.read_value` and `write` change. Each call owns a small lazy
register map, discarded at return. Guest execution is stopped throughout the
host MMIO callback. Peripheral handlers update device/history state or future
gates; CPU exception entry occurs in the outer run loop. Separate transactions
always read fresh architectural state. Every owner, branch, order, width,
device value, poll check and timer/deadline operation remains in place.

An AST comparison removes the local cache declarations and replaces each local
`reg(n)` with its original CPU query; both resulting functions exactly match
the pre-change AST. Twelve new regressions cover complete owner order/operands,
strict and pending-opaque failures, EMI authority, polling and observer order,
lazy strict profiles and independent later accesses. The focused suite passes
454 cases with zero skips. The root separately passes36 firmware-backed Board
checks across keytone, copies, configuration, opaque operation and power outputs.

The external comparative artifact is
`research/board-register-cache-benchmark-20261103.json`. With real ctypes CPU
queries and nonowning routing delegates, median host routing speedups are
3.66× for TDMA reads,4.01× for EMI reads and3.26× for EMI writes. No guest
instructions execute in that benchmark. Full-reset speed and acceptance are
measured separately; these ratios are not boot-time estimates.

The native helper remains the previously loaded DLL with SHA256
`3d20f38fbc8c9ae44ba746c40cdcc46d9388f0ac0131c26d1e89dc764aad73ff`.
No CPU frequency, instruction-admission count, hardware time or input policy
changes. Full-reset validation continues with frozen source hashes. No commits
or desktop automation occur under the user hold.
