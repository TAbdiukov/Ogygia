# OT-715 disabled E2 comparator bank

The bounded `ComparatorBank` model covers the exact halfword accesses observed
in original initializer `03CEF51E`. It permits the firmware to initialize a
disabled bank and inspect empty status. Active matching and interrupt
acknowledgement remain unsupported; no completion or IRQ is generated.

## Raw evidence

- `03CEF51E` first writes zero to `0600E298` and `0600E29C`, then writes zero
  to sixteen halfwords at `0600E258..0600E294`, spaced four bytes apart. Its
  final instruction sequence reads halfword `0600E210` at `03CEF53C`.
- `03CEF4B8` programs eight split-u32 slots. For slot `i`, the low half is at
  `(i&1 ? 0600E278 : 0600E258) + 4*(i>>1)` and the high half is sixteen bytes
  later. The raw routine rejects slot indices eight and above.
- `03CEF4DA` programs four pairs of slots and updates packed three-bit fields
  in both controls. Their complete meaning and enable encodings are unknown.
- `03C017A8` reads `0600E210` once, stores the halfword at RAM `0307EABC`, and
  queues original deferred work through `03C3D2C0`. Initialization `03C017BC`
  installs that handler for interrupt mask `0800`.
- Downstream `03F3566C` updates per-slot counters and captures a byte, halfword
  or word from configured memory, temporarily writing zero to `0600E298`.
  This supports a debug/address-comparator interpretation as a **strong
  inference**. It does not prove a specific silicon peripheral identity.

Neither the single ISR read nor the initialization read proves that status is
cleared on read. No such side effect is implemented. Status bit assignments,
matching conditions, event timing and IRQ acknowledgement remain unknown.

## Bounded behavior

Configuration starts unknown. Only after all eighteen configuration halfwords
have been guest-written zero does the model expose status zero. This is the
explicit inference that a newly initialized, fully disabled bank has produced
no events. Repeated reads do not advance a transaction or manufacture a ready
transition. Reads before complete initialization stop with a diagnostic.

Subsequent nonzero slot values are retained, allowing the firmware to prepare
addresses while disabled. A nonzero write to either control stops before
mutating model state: active configurations need further evidence. Unwritten
configuration reads, register holes, other access widths and status writes
also stop explicitly. This model is local to OT-715 and changes no generic CPU
or LG behavior.

## Verification

`tests/test_ot715_comparators.py` passed 15 tests with external
`OT715_FIRMWARE`. Native tests execute the complete original clear loop and
all eight split-slot helper cases. Another executes the ISR's original status
copy and stops before its deferred-work queue call; it does not claim an IRQ
was generated or delivered. Tests also cover incomplete initialization,
retained inactive slots, rejected controls, register/width bounds and unchanged
firmware bytes. Without external firmware, five model tests pass and ten
native tests skip.
