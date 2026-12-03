# First post-cleanup SIM parameter reconfiguration

**CONFIRMED actual arrival:** the controlled unlocked continuation reaches H16
RETRY write`0101` to`80140020` at`0817EE1C`, CPU86,276,339/device97,801,421.
The immutable external `retry-limit-write-checkpoint/diagnostic.json` has
SHA256`932c8fa4dcc64924b6d72988447f15f45a0a6874d578681e641efa5dc58d840f`.
Its actual SP is`246D4`, LR is`0817F239` and CPSR is`33`. Native registers
R0/R1/R2/R3 are`80140020/43/700/101`, with R4/R5=`67CAC/67B7C`, R6=1
and R7=`67D2C`. The preceding documented retained-register read has already
occurred: RETRY has3 reads,2 writes and a fresh read token`0101`.

The separately approved initial virtual failure and first shutdown have both
been consumed. Native COUNT1 cleanup and the real CMP-result3 branch complete
before the shutdown adapter retires. Its controller-producer count remains3,
current IRQ mask40, FIFO flush count3/last writerEEFC, and complete status/FIFO
readback remains unknown. Four old diagnostic stack bytes remain guarded.
Neither the new component nor its configuration API learns or releases them.

## Binary and primary evidence

Raw worker`0817F342..F392` uses actual selector bytes`67CB2..67CB4=01/04/04`
after the first failure, writes selector2 and loops back to`0817F21E`. The
native activation helper`0817EDE0` maps that selector2 to CONF bit6, yielding
the new MCU-authored word43 with ACK bits3. Its RETRY parameter was already
0101, so its unchanged limit RMWs write0101 twice rather than reseeding0303.
Supporting original C is`sub_17F3BC`, lines410238–410254; raw unlocked code
and the actual write boundary determine widths and retained values.

The manufacturer defines RETRY's RX/TX limit fields as R/W, mask0707, and TIDE
threshold parameters as R/W, mask0F0F. CONF.SIMSEL bit6 requests its SIMSEL
pin LOW/HIGH; exact handset voltage mapping is UNKNOWN. The new word43 is
a retained software pin/configuration request, not a measured voltage, card
response or calibration result. See
[MT6223 register definitions, section3.9.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=96).

The bounded next sequence is:

| Native PC | H16 access | Supported effect |
|---|---|---|
| `0817EE1C` | RETRY0101 store | Retain actual first rewrite, after fresh read3 |
| `0817EE1E` | RETRY read | Return actual retained0101, cumulative read4 |
| `0817EE26` | RETRY0101 store | Retain actual second rewrite, cumulative write4 |
| `0817EE3C` | CONF43 store | Retain native ACK/SIMSEL-high request, cumulative configuration write4 |
| `0817EE3E` | COUNT1 store | Actual documented FIFO flush, cumulative flush4 |
| `081A9B8A/94` | TIDE read/store1 | Native argument2-minus1 threshold encoding, cumulative read/write2 |
| `0817EE4A` | IRQEN0122 store | Retain actual current mask; generate no IRQ |

This does not establish execution of the hardware retry protocol, a timeout
counter, receive occupancy, card presence or an activation result. CONT and
STS still stop diagnostically without their separate exact owners.

## Guard and cumulative ownership

`SIMPassiveStartup.configure_post_cleanup_retry` explicitly selects a bound
`SIMRetryConfiguration` using the external image, ordinary functional reader,
native registers and the completed first-shutdown snapshot. Default behavior
is unchanged. The selection supplies no input and alters no earlier register,
read token, counter, guest state or diagnostic-taint state. Its separate
`retry_configuration_snapshot()` is deterministic metadata and does not poll
the shutdown callback. The original base snapshot schema remains unchanged.

The new owner delegates the entire original startup while shutdown is not
retired. It starts only at the actual first0101 rewrite after the complete
native cleanup proof. It checks the exact image, unchanged helper/caller code,
current SIM TASK, saved F239/F6EE1/F6B1D returns, actual selector01/04/02,
cold flag0 and local native retry count1. It never reads the four unknown
diagnostic bytes to obtain semantic values or patches a selector/counter.

Every subsequent store requires the exact native PC, halfword width, value,
register/caller frame and prior register history. Fresh RETRY and TIDE read
tokens are consumed, and all cumulative stores remain in the authoritative
owner. Original first timeout-enable/disable, first handshake and initial
IRQ-mask request counters retain their historical meanings; the new ledger
separately records2 limit stores,1 configuration,1 flush,1 TIDE and1 mask
request. No old counter is reset to make the initial guards pass again.

At the following unknown STS boundary, the metadata-only
`record_retry_status_read_strobe(pc=0817EE4C)` is available only to a separate
verified native ADDS clobber atEE50. It increments the real strobe epoch2→3
and separate ledger count0→1, with no new known status lanes, receive input,
pending-bit assumption or IRQ. This callback itself supplies no read value.

## Validation and scope

The21 new configured checks in`tests/test_ot208_sim_retry_configuration.py`
pass, including an unchanged external native fragment executing all six
ordered MMIO stores through the real base owner and stopping before STS.
They verify cumulative history, defined readback, selector/caller/code and
typed-producer rejection, missing fresh reads, wrong widths/order, default-off
behavior, deterministic snapshot, exact metadata-strobe delta and continued
strict CONT/status/data/further-request boundaries. ROM is unchanged.

The new group plus existing retry, TIDE, initial-mask, cleanup and handoff
groups passes150 checks in7.04s, with no skips. An offline copy preflight
matches the actual initial owner snapshot exactly and accepts only the first
0101 metadata update against the immutable real capture. It does not supply
any value or write to the live stopped guest. The external report is
`research/sim-retry-configuration-preflight.json`.

These tests and preflight are not a new reset-to-runtime acceptance claim.
Controlled continuation now completes all six stores and both new retained
reads, stopping at actual unknown STS`80140014` read`0817EE4C`, CPU86,276,364/
device97,801,446. SP is`246D4`, LR is`0817EE47`, CPSR is`33` and the separate
ledger is`irq-mask-retained`, with counts2/1/1/1/1 and no new strobe yet. The
immutable external `retry-status-checkpoint/diagnostic.json` SHA256 is
`ae45f75b4fd293cc89bf40917185d271b61f02b864f5610e4faacfc9c3b75460`.
Four old unknown diagnostic bytes remain protected. No new activation, card
reply or IRQ has been supplied. This is controlled metadata/class bring-up,
not a clean-reset acceptance of the new source.

The ledger reports immutable generation`epoch_id=1` after its first verified
entry, distinguishing this request from later unimplemented parameter epochs.
No old generation, counter or byte is reset. Further continuation and the
separate exact status-clobber acceptance are recorded in runtime discoveries.
The user subsequently approved the separate bounded virtual20/40 extension
for exactly three remaining initial attempts. Its finite passive ledger keeps
cumulative counts and immutable cleanup records, enabled only by explicit
selection; it supplies no event by itself. See
[the retry policy](virtual-sim-initial-retries-candidate.md). [The native TEST SIM standby run](sim-native-standby.md) records the broader verified UI outcome.
