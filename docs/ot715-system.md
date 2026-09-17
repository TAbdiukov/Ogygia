# OT-715 system/reset and clock-control registers

## Reset cause

The first original OS bootstrap stopped at Thumb PC `0x03C1C6E6`, an `LDRH`
from `0x06000818`. This register is read once, then retained in R5; no status
poll or preceding transaction requests completion. The only direct C reference
is `sub_321C6E0`, where the decompiler obscures some conditional paths.

Raw canonical instructions `0x0321C720..728` test bit 0 of the captured value.
When set, they zero the retained boot magic through R1 and set a local flag.
The flag then skips restoration of saved state at `0x0321C760..7AA`. The entire
captured halfword is recorded at `0x0321C7AC`. This supports a reset-cause latch,
with bit 0 indicating that retained boot state must be discarded (**STRONG
INFERENCE**). The underlying physical power-on reset encoding remains
**UNKNOWN**.

`SystemControl(reset_cause=1)` supplies bit 0 for a new cold machine
(**TENTATIVE**, explicit and configurable). Choosing zero would select the
retained/warm path, not an unconditionally successful status response. The model
does not clear the latch on read, invent other reset bits, patch retained guest
state, or emulate unrelated GPIO registers. Unsupported writes stop; no write
acknowledgement protocol has been observed. All writes invalidating retained
state are still performed by the original firmware.

`tests/test_ot715_system.py` validates the latch scope and, when
`OT715_FIRMWARE` is set, executes the original literal load, halfword read and
conditional branch for both bit-0 settings. These focused tests use independent
test RAM; they do not claim complete boot or a verified physical POR value.

## Clock control and original calibration

With the optional factory-resource data and bounded serial FIFO, native boot
next reads halfword `06000000` at `03C1C182`. This register participates in
clock selection/configuration (**STRONG INFERENCE**); its reset value and
physical frequency effects are **UNKNOWN**. `SystemControl` accepts only
halfword reads/writes at this exact address and preserves written bits. The
`clock_control_reset` constructor/profile value defaults to zero as an explicit
**TENTATIVE** board setting. It is validated as a halfword and does not create
PLL-lock, ready or successful-calibration status bits.

Original `03C1C174`, called with argument one during bootstrap, performs:

1. Clear clock-control bit `8000`, then bits `0070`, using native read/modify/write.
2. Wait ten timebase ticks through the original delay routine.
3. Set timer1 control to `(previous & FF30) | 0080`, mask interrupt source 5,
   and wait one timebase tick.
4. Call original `03C41650`, which switches ARM/Thumb state and branches to
   low-RAM code `60C8`.
5. Clear timer1 enable bit `0080`, unmask source 5, and store the measured
   halfword at `030808E4`.

The low-RAM bytes at `60C8` match raw file offset `50D250`. This original code
reads timer1 counter `0600910C`, executes 500 iterations of a seven-instruction
loop, reads the counter again, and returns the unsigned halfword difference.
The existing timer's enabled downcount supplies both readings; no HLE function
return or synthetic calibration result is installed.

Mode one stores the measured baseline and returns zero in the original code.
A later mode-zero call compares six times its new measurement against that
stored baseline with tolerance eight. The decompiler's apparent fixed `FFFF`
reference is a propagated data artifact: raw instructions load the actual
stored halfword. The sixfold relationship suggests a clock-rate change, but
its selector encoding and timing are unresolved. The current abstract tick
model does not implement that ratio and must not claim later calibration
validation succeeds.

`tests/test_ot715_system.py` covers exact register widths, configurable reset,
native RMW preservation and rejection of unrelated accesses. Its external
firmware test starts at the real reset vector, observes the original low-RAM
counter reads, and stops at entry to `03C023D4`, after calibration has returned.
It asserts that `030808E4` equals the observed counter difference and that the
original routine has disabled timer1 again. This checks the native measurement
and storage relationship without assuming a physical clock frequency.

The integrated run at quantum 1000 stores a baseline of three abstract ticks,
then completes native clock initialization `03C023D4` using the optional,
[baseline-only tag `19` data](ot715-clock-resources.md). Requested and current
selection tuples are zero, so `03C02604` executes its original unchanged-state
return without programming a new clock mode. Later boot progress and resource
boundaries are recorded in [OT715_STATUS.md](../OT715_STATUS.md).

The measured baseline depends on the execution quantum; the clock-resource
document records values from seven down to zero across supported quantum
choices. The C representation's fixed `3C7BCxx` table addresses are initial-pointer
artifacts; actual native table pointers come from resource lookup. Nonzero
clock selections and the later sixfold frequency relationship remain unsupported.


## Auxiliary and I/O configuration

Two additional halfwords are retained configuration in the observed auxiliary
port initialization. Their bitfields' electrical meanings and power-on values
remain **UNKNOWN**. Local shadow/readback behavior is a **STRONG INFERENCE**
from the original write/read sequences; the factory profile's reset zeros are
explicit **TENTATIVE** settings.

| Address | API and native evidence |
| --- | --- |
| `06000008` | `aux_control_reset`; `03CF084C` reads and discards the value, `03CF086E` writes the complete halfword `8000`, and `03CF0900` reads it into cache `0300066C`. |
| `0600081C` | `io_control_reset`; `03CF08B6..C2` performs `(old & FFF7) + 8`. Native `03C0A440` sets/clears bit three or five, and `03C0A464` reads back bit three. |

`03CF096E..72` later clears bits zero/one of `06000008`; `03C23D68..78`
conditionally sets its bit fifteen. Neither established path polls this
register for a ready transition. The decompiler collapses `03CF081C` to a
constant return and omits almost the entire initializer. Raw instructions prove
the discarded initial read, full configuration write and subsequent readback.

`SystemControl(aux_control_reset=None, io_control_reset=None)` leaves both
unwritten values unknown. Only the explicit OT factory compatibility profile
supplies zero. A real halfword write establishes subsequent retained readback
even without a reset assumption. Other widths, unaligned accesses and unrelated
registers remain unsupported. These words do not generate IRQs, peripheral
completion, PLL-lock signals or hidden modifications of auxiliary device state.

`tests/test_ot715_system_config.py` checks default-unknown behavior, optional
halfword values, width rejection and preservation across reads/writes. With
external firmware it executes the original I/O setter for both bits and both
values, followed by the original getter. Another native instruction checkpoint
executes the discarded-read/full-write portion of the auxiliary initializer and
verifies `8000` in both the register and firmware's own cache. Test RAM models
only the adjacent auxiliary write destinations; the focused test does not claim
that the whole port has initialized or that its physical electrical protocol is
known.
