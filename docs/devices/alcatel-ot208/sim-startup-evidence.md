# SIM interrupt-disable startup configuration

**CONFIRMED actual native arrival:** controlled unlocked continuation64491
reaches `080F6EB4`, writing halfword0 to `80140010`, after84,397,233 CPU
admissions. The run has126,650 native NOR halfword programs, one startup logo
and zero UI key events. This checkpoint is an unsupported write captured before
the new component's acceptance; later runtime acceptance is separate.

Addresses and offsets are hexadecimal; counts are decimal.

## Primary and executable evidence

The selected MT6223 Rev2.10 manufacturer manual's memory map, printed page37,
identifies `80140000` as the16-bit SIM interface base. Section3.9.1, printed
page97, defines `SIM+0010` as `SIM_IRQEN`. Its11 named fields, bits0..10,
are R/W and reset0: writing0 disables each corresponding interrupt. Their
combined field mask is07FF. The source is the supplied/cached
[manufacturer manual](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=97),
whose SHA256 is
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.

The actual unlocked instructions are:

| PC | Native operation |
| --- | --- |
| `080F6EB2` | MOVS R1,0 |
| `080F6EB4` | STRH R1,[R5,+10], with R5=`80140000` |
| `080F6EB6/6EB8` | Load ordinary state and call `08187C40` |
| `080F6EBC/6EBE` | Pass0 to `0817F6A4` |
| `080F6EC2/6EC4` | Pass2710 to `0822C07C` |

The store belongs to native function `080F6DE8`. Original supporting C
`sub_F6B54`, lines266890–266941, records `MEMORY[0x80140010]=0` at266918.
It then calls the corresponding helpers and enters further SIM initialization.
The raw H16 store, rather than an assumed C integer width, defines the bus
contract. Raw span `080F6EAA+1E` has SHA256
`3356ec41007c175b515fdb44df1dedd60f3d320f52555e36d710926b74e3ebd5`.

Related-family
[`sim_hw.h`, lines139–159](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/include/sim_hw.h#L139)
corroborates IRQEN+10, status+14, data+30 and FIFO count+34;
lines205–215 name the all-off value0. This supports register identity rather
than transferring that other build's card, board wiring or protocol state.

## Initial narrow contract

`SIMPassiveStartup` owns one passive configuration register:

| Access | Behavior |
| --- | --- |
| H16 write0 at `80140010` | Retain all interrupt-enable fields disabled; count the actual write |
| H16 read at `80140010` | Read the disabled enable latch0 |
| Nonzero enable, other width or any other SIM-page access | Diagnostic trap |
| Address outside `80140000..80140FFF` | Delegate to another owner |

Known IRQEN field reset/readback is distinct from card status. Reserved upper
lanes use an explicit zero representation; their physical values are not newly
claimed. Disabling an interrupt does not acknowledge it or clear a pending
status bit. The component has no card-presence input, status reset, ATR, FIFO
data, retry response, SIM clock-completion, timeout or interrupt generator.
It does not activate or deactivate a card or claim that either operation has
completed. Other native SIM accesses remain diagnostic until separately
supported by evidence.

The component has no firmware bytes or reference-C dependency. Its documented
passive contract needs no caller-PC guard; optional `pc` metadata records the
real writer without changing acceptance based on the caller. Root machine
routing/map changes remain separate from this component.

API:

```python
sim = SIMPassiveStartup()
sim.read_override(address, width)  # None outside this page.
sim.write_override(address, width, value, pc=native_pc)  # False outside page.
sim.snapshot()
```

## Optional native baud-rate configuration

The next predicted SIM write is H16 `05D1` at `80140008`, executed at
`0817F6C0` by helper `0817F6A4` with argument0. The raw path loads the
external literal at `0817F6FC`; no value is supplied from host firmware data.
The helper first follows an ordinary native zero-argument branch, and the
isolated native fixture stops immediately after the BRR store. Actual arrival
and enabling in a live continuation are separate from this prepared component.

Primary section3.9.1, printed page97, defines R/W `SIM_BRR`: the9-bit
ETU field occupies bits10..2 and the SIMCLK selector occupies bits1..0.
Thus `05D1 = (372 << 2) | 1`, with no reserved upper bits set. Selector1
denotes the documented divide-by4 clock configuration. This decodes the
MCU-authored configuration word; it does not assert that a physical output
clock exists, has started or has completed a transition.

The related-family
[`sim_hw.h`, lines183–198](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/include/sim_hw.h#L183)
corroborates selector1 and the applicable `(372<<2)` branch. Other chip branches
use different baud encodings; its selector3 name and abbreviated baud mask
are not imported over the selected primary register table. Only the observed
`05D1` configuration is supported here.

The optional API is `SIMPassiveStartup(retain_baud_rate=True)` or
`configure_baud_rate(enabled=True)` on an existing owner. Both default-off
construction and ordinary `SIMPassiveStartup()` keep BRR diagnostic. When
explicitly enabled, only H16 `05D1` after an actual IRQEN-disable write is
retained. Read-before-write remains diagnostic, even though the manual defines
field resets. Later reads return the exact written configuration; other values,
reserved bits, widths and all other SIM registers remain unsupported. The
configuration method initializes only empty held-object metadata and preserves
prior IRQ-disable counts; it never seeds a baud word or replays a native write.

`tests/test_ot208_sim_baud_rate.py` checks this optional digital contract and
executes the actual external native zero-mode helper, observing exactly one
H16 BRR write and no SIM read. With the original component and independent
Board/native-store integration cases,85 configured checks pass.

## Boundaries before card activation or timeout

The next actual H16 WTIME write arrived at `0822C09A`, after84,397,289
admissions, with value `09D4`. The optional waiting-time slice is now
`retain_wait_time=False` / `configure_wait_time(enabled=False)` by default.
When selected, it accepts only that word from the actual writer after the
native IRQ-disable/BRR/zero-CONF prefix at `080F6EB4`, `0817F6C0` and
`0822C08C`. Read-before-write is diagnostic; later reads return the exact
MCU-authored R/W parameter. No documented reset word is supplied implicitly.

Primary printed page99 defines WTIME as a16-bit R/W maximum interval measured
in4-ETU units. Retaining the computed `09D4` value does not start, clock or
complete a timeout. Snapshot `waiting_time` records the value, counts and
native writer separately. Before the separately described timeout-request
capture, `accepted_active_commands=0` establishes the model's quiet-command
history. The cumulative count increases when an active request is captured;
it is never a physical status or card-state observation.

The live continuation subsequently reached a H16 read of `SIM_CONF` at
`0822C086`, after84,397,278 admissions. Primary section3.9.1, printed
pages95–97, defines the11 R/W configuration fields as reset0. Optional
`retain_configuration=True` / `configure_configuration(enabled=True)` now
selects that documented all-disabled word with an explicit reserved-zero
representation. It accepts only H16 zero writes and retains counters/native
writer metadata. Nonzero values remain diagnostic except for the separate
one-shot timeout-request capture below; protocol enables100/200, flow
control400 and low-field changes remain unsupported.
This selection defaults off and supplies no card status or engine completion.

Actual helper `0822C07C` first reads CONF, clears80 and writes the resulting
zero at `0822C08C`. With current argument2710, it then computes
`(10000 >> 2)+16 = 09D4` and will write WTIME at `80140048`. The next raw
instruction at `0822C0A4` reads status at `80140014`; `0822C0A6` immediately
replaces that R3 value with a CONF reread. The status read is omitted from the
supporting original C `sub_22C060`, lines592731–592753; its unique raw-prefix
match is original file offset22C060. Native behavior wins over this omission.
The helper subsequently requests TOUT enable80 at `0822C0AA`. This is an
active request, distinct from passive parameter retention. Its optional output
capture below does not implement the counter operation.

The status table on printed page98 uses reset dashes, not documented zeros.
Bits10..2 are read-to-clear; bits1..0 are read-only. A discarded scalar does
not justify returning a physical zero status or ignoring its side effects.
WTIME parameter retention is separately selected as above. Status-read
treatment and timeout operation still need their own supported contracts;
neither is implicitly enabled by the CONF zero RMW or the WTIME word.

`tests/test_ot208_sim_configuration.py` includes a full-machine native fragment
executing the read/BIC/zero-store sequence. It checks that timeout/protocol/low
field changes and status/active registers remain diagnostic. The selected SIM
component, baud, configuration and independent integration group passes105
configured checks. These fixtures do not replace a real card session.

The waiting-time regression executes the unchanged native parameter
computation and H16 store and stops before the unknown status read. Its new
cases plus the existing SIM groups pass124 configured checks. They cover
default-off/read-before-write behavior, exact native prefix/value/width,
held-metadata upgrades and continued rejection of status/active operations.

Primary section3.9.2 states that physical insertion/removal detection belongs
to external-interrupt or GPIO inputs. IRQEN=0 and BRR configuration provide no
card-presence evidence. Section3.9.3 defines SIM_CONT bit0 as an activation or
deactivation request; bit1 controls clock-stop mode, and bit2 requests warm
reset. These are operations, not additional passive latches to accept silently.

SIM_CONF enables protocol and timeout engines; SIM_STS has interrupt/status
fields, including read-to-clear fields. SIM_COUNT reads FIFO occupancy and
flushes on a write. Its separately observed flush contract is described below.
SIM_INS initiates a T=0 transfer when written. These operations do not follow
implicitly from retaining the BRR word; no reset status or completion is supplied.

The manual's ATR timing requirements and SIM_ATIME/DTIME/WTIME definitions
describe active hardware/card sessions. They do not establish a response to an
unknown card or justify an immediate absent-card/ATR-timeout reply. Such a
model would require the actual native activation request, supported timing
and an explicit input policy. Physical presence, ATR bytes, SIM status,
activation completion and timeout events remain UNKNOWN and diagnostic.

## Initial timeout-enable request capture

The native CONF80 H16 store arrived at `0822C0AA`, after84,397,298
admissions, following the first guarded status discard and actual known CONF
reload. Primary SIM_CONF.TOUT is an R/W enable field. Recording the actual
MCU-authored80 therefore supports known configuration readback; it does not
establish counter clocking, start/gating rules, elapsed time or completion.

`configure_timeout_request(enabled=False, status_discard_snapshot=None)` is
default-off. Explicit enablement requires a lazy proof callback, evaluated
only at the actual request write. Admission requires the exact native
IRQ/BRR/CONF-zero/WTIME writer prefix, exactly two CONF reads, and the completed
first [status-discard guard](opaque-sim-status-evidence.md) with physical status
known-mask0. Only one H16CONF80 at `0822C0AA` is captured.

The resulting `timeout_request` snapshot marks
`pending_execution_unimplemented=True` and states that counter
start/gating/completion is UNIMPLEMENTED. This is an MCU control-output
capture, not passive success or a functioning timer. `accepted_active_commands`
increases cumulatively to1, permanently invalidating the earlier quiet-command
proof. Disabling capture does not reset that history. CONF reads may return
the exact written80 R/W control word; no status bit is supplied or learned.

Later CONF/BRR/WTIME changes during the unresolved request are diagnostic.
SIM_CONT, other nonzero IRQ masks beyond the separately bounded122 slice,
generic status, FIFO-data/ATR/card responses,
counter deadlines, timeout events and IRQ generation remain unsupported.
In particular, recording a native enable does not justify returning status8
or any other guessed completion. The next essential unknown behavior must
still stop diagnostically.

The new full-machine native fixture executes the status scalar discard,
actual CONF reload, ORR and STRH80 through the real guard/owner. It verifies
request count1, cumulative active history, unchanged physical status mask0,
known R/W80, strict later status/configuration, shared-gate cleanup and no
generated IRQ. The combined SIM/status group passes212 configured checks.

## Observed FIFO flush and bounded control knowledge

The next real access was H16 `1` at SIM_COUNT `80140034`, native PC
`0817F1D2`, after84,397,406 admissions. Raw helper `0817F1C8` loads the
base-plus20 literal, constructs1 and stores at offset14, establishing the
architectural halfword width. Its exact prefix uniquely matches original file
offset17F3BC. Supporting original C `sub_17F3BC`, lines410162–410175,
likewise writes1 to SIM_COUNT before subsequent SIM initialization.

Primary section3.9.1, printed page99, defines SIM_COUNT as FIFO occupancy when
read and a FIFO flush when written. Optional `retain_fifo_flush=False` /
`configure_fifo_flush(enabled=False)` remains default-off. When selected,
the first native H16COUNT1 writer after the guarded startup/timeout request
prefix is admitted. The documented write effect establishes the
modeled FIFO's empty count0. Before an actual flush, a count read remains
diagnostic: no blank/reset occupancy is inferred. The later second native
writer is separately ordered after the handshake configuration below;
configuration changes never replay a flush.

The `fifo` snapshot separates count, flush count, read count and native writer.
The flush does not alter the recorded, unimplemented timeout request or its
cumulative active-command history. It supplies no received character, card
presence, ATR, status bit, pending-IRQ change or timeout response. Data-register
reads remain diagnostic even with an empty count. Controller/protocol starts
are still rejected; any future supported receive/card activation must update
or invalidate FIFO knowledge before accepting later count reads.

`control_knowledge` separately records only the documented R/W SIM_CONT reset
fields: SIMON/CSTOP known-mask3, value0, accepted controller writes0. WRST bit2
is write-only and reserved read lanes remain UNKNOWN, giving unknown-maskFFFC.
This metadata is not a full physical CONT read0, card-presence input or clock
completion claim. Every generic full CONT read/write remains diagnostic.
The captured CONF.TOUT request does not count as a CONT write or change those
two R/W fields.

`tests/test_ot208_sim_fifo_flush.py` executes the actual native COUNT1 store
through Board/owner and checks the new count only after the write. Other
checks preserve pending timeout metadata, reject wrong prefix/value/width,
and keep status/data/CONT strict. The combined configured SIM/status group
passes231 checks. No SIM input, receiver or timeout engine is implemented.

## Observed retry-limit configuration

The actual next H16 read was `SIM_RETRY` at `80140020`, native PC
`0817EE14`, after84,397,575 admissions. Primary section3.9.1, printed
page98, defines RXRETRY bits2..0 and TXRETRY bits10..8 as R/W maximum retry
limits, each resetting3. They are not current retry counts, parity-error
status or a card response. The related-family
[`sim_hw.h` masks](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/drv/include/sim_hw.h#L244)
corroborate0007/0700.

The typed field-reset representation is0303, known-field mask0707 with
explicit reserved-zero representation. Raw native instructions perform:

| Operation | PC | Value |
| --- | --- | --- |
| Read configured limits | `0817EE14` |0303 |
| Clear RX limit bits, OR1, write | `0817EE1C` |0301 |
| Reread configured limits | `0817EE1E` |0301 |
| Clear TX limit bits, OR0100, write | `0817EE26` |0101 |

The second OR operand is constructed from `80140020 >>23 =0100` by the
actual instructions. Original C `sub_22B7B8`, lines592049–592084, supports
the same two RMW operations when the ordinary driver flag selects this path;
the raw prefix at `0817EE0C` uniquely matches original file offset22B7E4.
The other raw branch programs zero limits and is not enabled by this slice.

Optional `retain_retry_limits=False` / `configure_retry_limits(enabled=False)`
is default-off. Once selected, reads supply only the typed documented field
configuration. The two observed H16 writes require their exact native PCs,
order and a fresh known register read for each RMW, after the recorded
timeout-request/FIFO-flush prefix. Other values, reserved bits, writers,
widths and later writes remain diagnostic. This changes no pending timeout,
FIFO occupancy, controller knowledge, status or interrupt history.

The `retry_limits` snapshot names RX/TX maximum limits separately and records
native read/write counts and last writer. It does not implement retry/error
handling or communication. The native continuation's later CONF handshake
write, nonzero IRQ enables, status access and controller activation requests
remain separate unsupported contracts.

`tests/test_ot208_sim_retry_limits.py` executes the exact native two-read/
two-write RMW through Board/owner and verifies values, widths and preserved
pending history. The combined configured SIM/status group passes250 checks.

## Handshake configuration and timeout-disable request

After the native retry RMW completed, the live continuation reached H16CONF3
at `0817EE3C`, after84,397,589 admissions. The captured R1 value is3.
Primary SIM_CONF bits0/1 are RXACK/TXACK character-error-handshake enables;
writing3 also clears TOUT bit7. These are known MCU-authored control requests,
not received characters, parity errors, handshake success or a timeout reply.

Default-off `configure_handshake_configuration(enabled=False)` admits only
the one actual writer after the recorded initial timeout request, first FIFO
flush and complete native retry-limit pair. R/W configuration becomes3.
The model records timeout-disable request1 and the requested enable state
false, while retaining enable-request history1 and marking timeout execution,
gating and completion UNIMPLEMENTED. It supplies no stopped-counter
acknowledgement and never changes cumulative history back to quiet0.
`accepted_active_commands` becomes2 for the two captured control-output
requests. Controller-specific accepted writes remain0.

The next unconditional native instruction, `0817EE3E`, writes another H16
COUNT1. This same documented flush operation is supported only as the second
ordered slot, after CONF3/disable-request1 and the first `0817F1D2` flush.
It retains empty count0 and records flush count2 without restarting, completing
or erasing the pending unimplemented timeout history. Other FIFO writers,
out-of-order repeats and further configuration changes remain diagnostic.

Handshake execution, retry/error responses, other nonzero IRQ masks, generic SIM
status, ATR/data and controller activation remain unsupported. Neither the
new control word nor the second flush supplies physical card input or a
timeout/completion event.

The independent full-machine native fixture executes `0817EE38..0817EE3F`
and observes exactly CONF3 then COUNT1, with no device reads. It verifies
known control readback, two cumulative requests, timeout enable/disable
history, empty-count provenance and unchanged controller-write history.
The combined configured SIM/status group passes271 checks.

## Observed FIFO tide threshold

The actual next H16 read was `SIM_TIDE` at `80140024`, native PC
`081A9B8A`, after84,397,595 admissions. Primary printed page98 defines
RXTIDE bits3..0 and TXTIDE bits11..8 as R/W trigger-point parameters,
each resetting0. Related-family `sim_hw.h` lines248–249 corroborate masks
000F/0F00; other family branches use different widths and are not imported.
The selected known-field mask is0F0F, with explicit reserved-zero representation.
These fields configure thresholds and are not FIFO/tide status.

Raw helper `081A9B88` receives argument2, reads TIDE, preserves the upper
12 bits, subtracts1 from its argument and stores the OR result at
`081A9B94`. The actual encoded word is therefore1, not2. Supporting original
C `sub_1AA3E0`, lines456332–456333, explicitly computes `(a1-1)` with
the preserved upper bits. The raw prefix uniquely matches original file
offset1AA3E0. No physical comparator behavior is inferred from the encoding.

Default-off `retain_tide_configuration=False` /
`configure_tide_configuration(enabled=False)` selects only the typed reset
configuration and this one native H16 zero-to-one RMW. Its write requires a
fresh known read and the completed handshake, second-flush, retry and timeout
request history. Other words, writers, widths and repeats remain diagnostic.
The `tide_configuration` snapshot reports encoded parameters and read/write
metadata, without changing FIFO count, retry limits, controller knowledge or
the pending unimplemented timeout history.

No generic RX/TX tide comparator/status engine, parity/error response,
card/ATR byte, timeout completion or interrupt is produced. The separately
bounded IRQ subset below uses only the empty-FIFO predicate; other masks and
essential status/controller operations retain their strict boundary.
The external native regression executes argument2 through SUB1 and observes
exactly H16 read0 then H16 write1. The configured combined SIM/status group
passes293 checks.

## Initial interrupt mask and bounded eligible subset

The native H16 IRQEN0122 store arrived at `0817EE4A`, after84,397,605
admissions. Primary SIM_IRQEN/STS definitions identify the selected bits:
RXERR0100 and ATRERR0020 are read-to-clear status latches; RXTIDE0002
is read-only FIFO tide status. Original C `sub_22B7B8` records290 decimal at
line592073. The native MOV/ADD/STR constructs the same0122 word.

Default-off `configure_initial_interrupt_mask(enabled=False,
status_strobe_snapshot=None)` uses a lazy first-status-discard proof. Only
the actual0122 writer after the full native configuration sequence is accepted.
The IRQEN R/W control word becomes0122; cumulative accepted control-output
history becomes3. No interrupt is generated or acknowledged by this capture.

This is a bounded inactive **virtual-model** eligibility rule, not a physical
status reset or card-presence observation. The genuine first R/C read strobe
establishes a clearing boundary for the selected RXERR/ATRERR latches. No
controller activation or RX producer has been accepted. RX/ATR producer gating
in that inactive context is classified STRONG INFERENCE, not an electrical
measurement. The modeled FIFO is empty after two actual flushes and the RX
threshold encoding is1, so it cannot meet an above-threshold receive condition.
Only eligible subset0122/value0 is known under these conditions.

The remaining status maskFEDD remains UNKNOWN, including unrelated latches,
unselected read-only lanes, reserved bits and any unimplemented timeout state.
There is no full-status zero reply. Generic SIM_STS reads remain diagnostic.
In particular, no status8, ATR byte, physical pin value, card response or
timeout completion is invented.

Snapshot `interrupt_mask` records the actual mask request. `status_eligibility`
separates known-mask/value, unknown-mask, clear-strobe epoch, producer history
and classification. The first genuine strobe is imported as epoch1. Only the
exact separately guarded second read at `0817EE4C` can call
`record_status_read_strobe` to advance epoch2; this changes no unknown lane,
pending IRQ, FIFO or timeout state. The first-strobe historical proof remains
separate from the current epoch.

The eligibility rule requires exact typed configuration and producer history.
Any unmodeled controller/RX producer invalidates the subset and empty-FIFO
knowledge; subsequent mask/count reads or a new guarded strobe are diagnostic.
Future card/receiver adapters must notify/invalidate this owner before their
activation or data is accepted. They cannot retain the preactivation proof
alongside a new producer. Full CONT remains unsupported here.

The broader configured SIM/status group passed321 checks. A subsequent
focused owner/FIFO/second-status-guard group passed127 checks after adding
exact-type producer validation, including float/bool counter rejection. Coverage
includes actual native mask construction/store, default-off/lazy proof,
unknown-lane preservation, strobe epochs, wrong masks/widths and producer
invalidation. This rule does not implement a general SIM/card engine.

### Foreign controller-owner handoff

`record_external_control_write(pc=0817EE66, value=1)` is a metadata-only
observer for a separately admitted actual native CONT store. It requires the
complete typed preactivation prefix, IRQEN0122 and the genuine second strobe
at epoch2. The foreign owner must already have checked the actual store and
its post-store gate before calling this observer. Calling the observer does
not make this startup owner accept CONT, supply control readback, run an
activation/timeout engine or raise an IRQ.

Its only stored change is accepted controller-write history0→1. Existing
derived metadata consequently makes SIMON/CSTOP knowledge unknown, withdraws
the eligible status subset and makes FIFO occupancy unknown. All earlier
configuration, timeout-enable/disable requests and strobe history remain
identical. In particular, the startup owner's three accepted local control
outputs remain three; the foreign owner tracks its own admitted activation.
Further generic CONT/STS reads remain diagnostic, and neither the old subset
nor an empty-FIFO reply can leak through a mask/count read.

`tests/test_ot208_sim_control_handoff.py` checks exact before/after metadata,
typed wrong-site/value and producer rejection, duplicate observations, held
configuration refreshes, and the actual external native OR/store fragment.
The isolated native fixture confirms that history remains unchanged during
the H16 store and is invalidated only at its following instruction boundary.
It supplies no card/status input. The observer, initial-IRQ owner, disabled
virtual no-ATR review candidate and second-status guard passed189 configured
checks. This observer enables no candidate or live profile by itself.

## Validation

All46 configured cases in `tests/test_ot208_sim_startup.py` pass, including an
external-image regression executing the actual `080F6EB4` instruction. It
observes exactly one H16 zero store at IRQEN and no device reads, status or
card responses. The external image is loaded through the existing hash-checked
unlocked scatter loader; no instruction bytes are embedded in the test.

Other checks cover reset/readback, repeated disables, nonzero/reserved values,
widths/alignment, invalid diagnostic metadata, strict control/status/data/FIFO
registers and unrelated-page delegation. Rejected writes leave component
counts/state unchanged. Compile and whitespace checks pass. Firmware, supplied
reference inputs and runtime captures remain external; no staging or commits
are made under the user's visible-milestone hold.
