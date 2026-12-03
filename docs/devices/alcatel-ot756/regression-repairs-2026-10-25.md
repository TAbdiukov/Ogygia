# OT-756 regression fixture corrections

The earlier full-suite failures included incomplete host and hardware doubles,
outdated archive expectations, and invalid fixture interrupt conditions.
The corrected cases use the production contracts described here.
[Original scope](validation-2026-10-24.md) · [Complete firmware regression](validation.md)

## Repair checks

- Host and CLI fixtures declare iterable serial actions, live channels,
  settings and board observers that the real window uses.
- Archive fixtures require recognized complete identities, reject hybrid
  schemas, and preserve CPU, graph and backing equality across adoption.
- The restored image cache may prime its verified identity during validation.
  A run with a known live owner must retain the correct attachment.
- Native IRQ fixtures mask only the unrelated uninstalled interrupt and
  preserve its pending cause. The consumed mailbox body and source words
  remain separately guarded.

## Later targeted feature checks

Clock, UART, shared-RAM and optional helper tests cover their final source
contracts in the owner documents. [Virtual timing](virtual-time.md) · [Native serial transport](uart.md) · [Performance and cache comparisons](performance.md) · [Package checks](validation-2026-10-25.md)
