# Original free-counter delay busy cycles

The corrected `instruction-budget` execution policy can close an ordinary
device epoch after a complete original busy cycle in `03B5E6A8..03B5E6E6`.
This avoids executing thousands of identical polls while the free counter is
constant within that epoch. The `legacy-yields` policy retains the original
amount of native work.

This is a host execution optimization, not a new timer or delay completion.
The original function reads `0600D000`, computes its halfword deadline, chooses
the normal or wrap path, tests expiry and returns through its original POP.
Only a whole-cycle remainder is omitted. Native registers, CPSR, stack, RAM,
return address and the counter remain untouched; the existing positive board
epoch then advances all devices in their existing order. Pending IRQ arbitration
still precedes this check. No pending operation, saved field or artificial
completed-instruction count is added.

Each admission proves one complete native cycle retired in the **current**
CPU run, its exact rotated instruction history and phase predecessor, both
loaded counter halfwords, start/deadline bounds and phase-specific NZCV. It
supports the eight-instruction normal loop, six-instruction low wrap loop and
eight-instruction high wrap loop. It requires the current authoritative counter,
original Board/Timers read methods, quiescent instruction-gated SIM/external
work, the live original function and counter literal, and executable mapping.
Code and literal bytes are read afresh; only the existing immutable external
image ownership proof is reused. Partial cycles, stale reads, foreign flags,
changed code, callbacks or pending instruction fences retain native execution.

The external image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The complete 64-byte original function has SHA-256
`8705f9852ae952d1bd089deb7ff1aca84ec056d59aa087bf0211ca8e76e97bf9`;
the original word at `03B5E720` is `0600D000`.

Validation on 2026-10-27 configured the external firmware: **60 focused tests
passed, zero skipped**. They execute all 22 native loop phases, compare complete
CPU/CP15, ordinary mapped storage, Board state and NOR after equal work budgets,
round-trip busy checkpoints into independent replacements, and execute all three
original exit paths and POP. Negative cases cover stale counters, registers,
flags, predecessor/history, mutated code/literal, partial budgets, legacy policy,
changed read callbacks, SIM/external fences and IRQ-before-poll ordering.

A separate continuation starts from the genuine fresh-boot checkpoint
`fresh-clock-cycle-q16000-002/progress-q001000.ppst`, without editing its state,
and stops at the actual original caller `03B4B5E4`, SP `00002A0C`:

| Observation | Native polling | Busy-cycle yield |
| --- | ---: | ---: |
| Ordinary device epochs | 34 | 34 |
| Board counter ticks | 1088 | 1088 |
| Corrected guest seconds | 1088/32768 | 1088/32768 |
| Completed architectural instructions | 528011 | 275 |
| Host wall seconds | 12.1969 | 0.0682 |
| Host process seconds | 11.9219 | 0.0625 |

The optional WorkMeter is bound at construction before model hooks. It counts
actual completed native instructions, excluding replaced HLE function bodies.
All CPU banks/CP15, mapped storage, Board values, NOR and profile match at the
original caller. Only actual instruction diagnostics, bounded MMIO trace and the
quiescent SIM's actual-entry watermark are normalized, as for existing poll
optimizations. This timing overlapped independent work and establishes the local
delay optimization, not a clean whole-boot benchmark or physical clock rate.
The full regression and fresh lifecycle gates remain separate.

The local checks use base revision
`67cf14107960b0686c52bccc1461dd36db87af74` plus this counter helper/hook and
the provisional q16000 corrected runtime defaults. They precede the separate
factory-flash aperture repair and do not validate that change. Measured source
file SHA-256 pins are `fcd5fda8074b674a6d4a367d78556d2e7bbab8556338109548318c1a4673ad19`
for the helper and `8a5a0335e6c2203444b36c2e34ecbc62709b45d3f1bc8a9745d4a8f36f90ca7c`
for the machine hook. The ignored local checkpoint SHA-256 is
`29cf09cecbc0dbc9e0a9705edcc01304b4fd6a51cc503f5d80a4e83504eebe43`;
the complete A/B report is
`4da3a441d7168c35c7b7f40314b905c78eb9cc44c815d818f521319b454b3ec1`,
and the 60-case JUnit result is
`56ed98fef532cd5a808c162ad82bfe553739259aa5e1b2df8deb18cc57947d37`.
Firmware, archives and runtime captures remain outside commits.

Peer review also pins the actual `OT756Machine.device_read` dispatch method.
The board mapping resolves that method dynamically, so an independently
replaced callback must retain all native reads even if its first value happens
to equal the counter. The helper is imported only at its bounded code extent,
after the machine class exists, so its original method identity can be held
without an extra machine field or archive rule. The focused follow-up passes
all seven selected cases: this fallback, all five archive/native-budget pairs
and IRQ ordering, with zero skips.
