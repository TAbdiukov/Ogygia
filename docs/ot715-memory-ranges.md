# OT-715 four-range configuration bank

`MemoryRangeControl` retains the original configuration writes to the exact
halfwords at `06004800..06004844`. Its physical accelerator function remains
**unknown**. The model produces no comparison result, data transfer,
completion bit or interrupt.

Raw `03CEFADC` copies four compiled pointer arrays from `03CF12F8..03CF1334`.
For selected range `i=0..3`, it writes:

| Register | Native value |
| --- | --- |
| `06004824 + 4*i` | Low half of start address |
| `06004834 + 4*i` | High half of start address |
| `06004804 + 4*i` | Low half of end address |
| `06004814 + 4*i` | High half of end address |

It then reads halfword `06004844`, sets bit `i`, and writes the modified mask
back. This is configuration read/modify/write, not readiness polling.
Selector bit 2 separately packs the three configuration bytes at descriptor
offsets 34..36 into `06004800`, masked to `007F`. Whether range endpoints are
inclusive and what activity the selected ranges control remain unknown.

The actual original initializer `03C1E0AE` registers range
`03FEA000..03FF8FB8` through `03C1A048`, with one-based identifier 1. The
observed setup supplies `06004800=8`; native range programming sets mask 1.

The strict model starts with unknown configuration. The factory fallback,
enabled by default for OT-715, selects a **tentative** cold mask reset of zero at `06004844`
only. Other registers require preceding guest writes. Setting a range mask
bit requires all four corresponding address halves to have been written.
Unobserved configuration bits, mask bits outside the four ranges, register
holes and non-halfword accesses stop with diagnostics. Retained configuration
does not imply that any accelerator operation completed.
`--no-factory-resource-fallback` selects strict mode.

`tests/test_ot715_memory_ranges.py` passed eight tests with external
`OT715_FIRMWARE`. They cover strict reset behavior, partial configuration,
mask preservation, native programming of all four pairs, and the original
registration function's ready/not-ready branch. A real-reset integration test
reaches the return instruction at `03C1E0F4` with range 0, configuration 8 and
mask 1, and verifies unchanged physical NOR, committed flash and executable
alias bytes. Without firmware, three model tests pass and five native tests
skip.
