# Retired-SIM CTIRQ enable-bit correction

The local TEST SIM's pending Star path completed its native16-word FIR copy and
four AFE configuration accesses, then stopped at copied IRQ read `40000F7E`.
The guard incorrectly used the interrupt controller's hardware-line mask to
test TDMA `EVTENA0`. These registers have different bit numbering.

The supplied MT6223C manual, section7.1.1, printed page260, places DTIRQ in bit0,
CTIRQ1 in bit1 and CTIRQ2 in bit2 of `TDMA+0150`. The existing TDMA model already
uses those bits when generating its recorded pulses. Controller hardware lines
for CTIRQ1/2 remain0/1. The corrected proof therefore requires `1 << logical`
in EVTENA0 while retaining `1 << (logical-1)` for the actual controller mask.
Both live admission and saved-source validation use the corrected TDMA bit.

The actual sequence retained `EVTENA0=3007` at the earlier CTIRQ1 checkpoint.
Native `080EDE50` subsequently executes H16 `STRH R3,[R2]`, copying a programmed
halfword from `[R0+38]` to `80200150`; the accepted value is `3006`. The recorded
following read and write retain `3006`. This disables DTIRQ while leaving both
CTIRQ enables set. No register write, clock change or new interrupt is added by
the correction.

The genuine pre-read checkpoint is external:

- Run: `native-sim-dtirq-disabled-ctirq1-pre-20261104-153500`.
- Archive: `pre-read.ppst`, SHA-256
  `a20dc66382ec20ad8a7cb4eac436b904ae05740dc52c73a4842874f022cc90c2`.
- Before the read: CPU206899342, device335308230, PC`40000F7E`.
- Actual status/IDLE ordinals4/4, native sleep1746, CTIRQ1 pulse at device
  335308192 with its one-qbit withdrawal at335308224.
- CTIRQ1's own event count1703; actual controller hardware line0/mask1.
- All139 SIM payload/STOP/ACK histories retained, card idle, no new contact or
  policy selection, source changes empty.

The originating immutable continuation and its native programming trace are in
`native-sim-tone-padding-20261104-153000` and
`native-sim-recurring-wakes-20261104-151000`. The pre-read archive was captured
by normal replay from the former run's saved `med4.ppst`; no receipt was rebuilt
from the failing diagnostic.

The regression checks CTIRQ1=2, CTIRQ2=4, both-enabled values, DTIRQ-only and
adjacent-only refusals, typed metadata, original v1/v2 history preservation and
the unchanged native H16 read→`MOVS R0,3`→`40000F82` discard. It also saves and
normally reloads the complete machine graph. Historical v1/v2 dictionaries,
counters and bytes remain unchanged; no new state field or archive schema is
introduced. The initial test run had one test-only key-name error (`contacts`
instead of the keypad snapshot's `pressed`); its118 passing checks were not
reported as a fully passing run.

The corrected complete group passed120 checks with zero skips in76.81s:
25 focused enable-bit/native/archive checks,29 earlier cause checks and66
original CTIRQ2 checks. Compilation and whitespace checks also passed.

This is a proof correction for an existing opaque, discarded read. It supplies
no status, SIM byte, IRQ, DSP result, physical completion or visible-key claim.
The pending key remains firmware work beyond this boundary.
