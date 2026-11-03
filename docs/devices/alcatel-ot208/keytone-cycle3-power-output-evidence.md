# Third-keytone queued power outputs

`KeytonePowerOutputCycle` records one native zero followed by one native FF
for the third Wood_mid keytone descriptor. These are CPU-authored outputs,
not new hardware inputs. The low5 control fields are known; upper11 remain
unknown. No full-word power readback, ready state, physical stabilization,
sound, DSP result, interrupt or playback reply is supplied by this owner.

## Source classification

**CONFIRMED, raw binary/runtime:** the native audio manager has consumed
AM7/7. Its original queued writer at `080D8EAA` performs H16 stores to
`80500208`, first0 from wrapped queue5/5 and thenFF from queue6/6. Both
occur before the actual first Sleep2 return. The FF path has actually
authored gain44 at `80500200`.

**STRONG INFERENCE, matching-family source:** external
`N65/N65_V1/l1audio/afe2.c:2243–2245` dequeues a `DelayCmd` and performs
`*dc.addr = dc.val`. Lines2121–2124 enqueue the amplifier-control output
after native setup; line573 defines `AAPDN_ALL_ON` asFF. These support the
software role. The supplied reference C is not compiled or treated as an
exact physical hardware specification.

**UNKNOWN:** the full-word zero comparison in family `afe2.c:2261` is a
different consumer. Neither an authored zero nor the native queue becoming
empty establishes that physical readback. This provider rejects that read.
The current representative is0 after zero and1F after FF, with known mask1F
and unknown mask`FFE0` in both cases. Requested FF reserved lanes are not
promoted to known readback.

## Genuine boundaries

The image SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Both archives below are coherent `next-boundary.ppst` files beneath the
external OT-208 `runs` directory. The corresponding captures reported
`source_changes=[]`. Diagnostic RAM exported after an attempted store is
not a substitute for these pre-instruction archives.

| Run | Genuine boundary | Archive SHA-256 |
| --- | --- | --- |
| `keytone-cycle3-20261103-200401` | PreZero, CPU199062027/device366189068 | `644d7e4e288f2b3c31625210db4d3c322beba4a6839ac897a00ddced4f433cc2` |
| `keytone-cycle3-zero-to-ff-20261103-201043` | PreFF, CPU199066268/device366349061 | `04d536929a130cfb25f08b6865d315ce2bb843a6f15ff65d40ef0623171b492d` |

The first archive preserves actual idle0, native request55699 at
`08188108`, its pre/store/commit records, initial authored1 poll and
Sleep2 call at `08188136` in kernel1895. The frame hash is
`e6d4b05bf59aaf3f669a4ee0148976234745b83098a54cff463ef4977e6cab02`.
The return and reply are still absent. The current task is29798; MED's
timer is active1/remaining2, linked to itself, with this cycle's actual
entry`2F548`. The older second-keytone entry`2F5DC` is not accepted here.

The original zero is accepted at device366189069, still kernel1895 and
continuous MCU write cursor55699. The source is the retained analogue
ledger3 value1C, including all earlier FF/FF/second1C/zero/FF and shutdown3
records. Queue5/5 contains wrapped zero/FF/zero/FF; native flags are
`0001000000000000`.

The second genuine archive contains that actual zero publication and its
complete proof. It is before the new FF, with kernel1896, still-pending
MED timer`2F548`, cleared flags and queue6/6. The continuous keytone and
programming cursors are55726. Those27 intervening accepted writes stay in
their live histories. The original request ordinal55699 and original
sleep call remain unchanged.

Both boundaries use the same native queued helper frame at `40005C14`:
address/value at+10, AMbase45BAC/flag1/shared580002A4/caller080D9785 at+18,
and copied-frame return40003255 at+44. Native code windows, all operands,
the active Wood_mid MED frame and the preceding programming4 proof are
checked before either publication.

## Finite output and history contract

The intrinsic default is disabled. The integrated CPU-output owner is
descriptor3 only. It declares both output and all source-history fields
from construction, so the second store requires no archive schema repair.
Its `zero_snapshot()` and `ff_snapshot()` are separate historical views:
each exposes only its own captured request and pending count.

Zero requires the actual fresh pre/store/commit/request/authored1/Sleep2
chain, with only idle0 spent. FF requires that exact preceding zero, the
same request/sleep hashes and ordinal, the actual gain44, next kernel
epoch and the original still-pending timer. No held counter, same-value
write, replaced sleep record, missing store or later return grants credit.

The analogue authority appends a detached full request/proof to
`captured_keytone_cycle_outputs`; all earlier records remain unchanged.
It records the actual authored bus0/FF and known-low5 representative0/1F.
Each proof binds the request, sleep call, programming4, shutdown3, third
stop, immediate pre-output analogue source, actual live cursor and native
device/kernel clocks. FF additionally binds the preceding zero-request
hash and gain44.

The predecessor tuple order is `(keytone, programming, shutdown, stop,
AFE)` for zero and `(zero_snapshot, keytone, programming, shutdown, stop,
AFE)` for FF. Detached hash-comparison views can use an output's explicitly
captured cursor to verify that earlier tuple. They never replace a live
counter, reconstruct a missing event or assign a new request age.

## Validation and limits

`tests/test_ot208_keytone_power_output_cycle.py`: **111 passed, 0 skipped**
with the exact external image and both genuine archives. Coverage includes
strict construction/defaults, original native zero and FF STRH execution,
exact native queue/frame/code/timer guards, wrong-width and wrong-order
outputs, changed or missing request/wait/zero/source proofs, gain and
unknown-mask checks, and preservation of old records and input budgets.

Normal-machine tests load the genuine archive, execute exactly the actual
one store, then save and restore the whole CPU/memory/device/history state.
Both roundtrips compare equal. The sleep return remains absent and the
kernel remains1895 for zero or1896 for FF. These tests do not create a
sleep return or supply the separate start2 input.

Later output cycles, another zero/FF pair and full-word power reads remain
diagnostic. The input owner must independently verify the real first
Sleep2 return before any separately selected reply. This CPU-output owner
does not establish Home, key acceptance, physical audio or DSP execution.

The subsequent integrated run `native-home-return-20261103-202222`
separately confirms both outputs, actual first Sleep2 return at
device366350833/kernel1897, the finite iteration1 reply consumer at
device366350840, and native End17/down callback5 at CPU199070417. The firmware
then draws and finishes its no-SIM Home setup. Its early and stable archives,
pixels and one-million-admission continuation are documented in
[native End return](native-end-home-return.md). All earlier budgets and the
two-output ledger remain spent and intact; physical DSP/audio claims remain
unknown.

Firmware, reference C, runtime archives and captures remain external; all
changes remain uncommitted under the user's commit pause.
