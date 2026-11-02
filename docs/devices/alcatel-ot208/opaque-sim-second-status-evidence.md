# Second discarded SIM status read and partial clear history

**CONFIRMED actual arrival:** controlled unlocked continuation64491 reaches
H16 read `80140014` at `0817EE4C`, after84,397,607 CPU admissions. The
actual state is R0=122, R1=0, R2=`80140020`, R3=1, R4=`80140000`,
R5=`67B7C`, R6=1, R7=`67D2C`, SP=`246D4`, LR=`0817EE47`, CPSR=33.
The capture is `runs/cold-unlocked-runtime-audio-20261102`.

Addresses/offsets are hexadecimal; counts are decimal.

## Native scalar and flag replacement

The raw helper performs:

| PC | Actual operation |
| --- | --- |
| `0817EE4A` | Store the MCU-authored IRQEN122 word |
| `0817EE4C` | LDRH R0,[R4,+14], with R4=`80140000` |
| `0817EE4E` | ADDS R0,R5,0, with R5=`67B7C` |
| `0817EE50` | Gate before the following address addition |

The middle instruction's opcode281C is a flag-setting ADDS, sometimes
described as a MOV alias. It unconditionally replaces the status scalar with
the known ordinary pointer67B7C and establishes N=Z=C=V=0. It is not a plain
MOV that preserves arbitrary incoming flags. The status value is never used
as an address, predicate, store or other output before this replacement.

The helper prefix uniquely matches original image offset22B7B8. Supporting
original C `sub_22B7B8`, lines592049–592085, records the retry/configuration,
FIFO flush, IRQEN290 and subsequent controller request, but omits the discarded
status read. The raw image governs the access width and exact dependency.
Adjacent functions do not establish a uniform original/unlocked relocation.

## Partial status eligibility and real strobe history

The [manufacturer SIM_STS table, section3.9.1 page98](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=98)
has reset dashes. Bits10..2 are R/C; FIFO tide bits1/0 are read-only. Neither
this second read nor its discarded result establishes a full physical zero
word. The [first-read evidence](opaque-sim-status-evidence.md) remains separate.

The owner admits only the selected preactivation IRQ subset122. Its known
eligibility value0 uses the genuine first R/C strobe, no accepted controller
or RX producer, FIFO0 after actual flushes, and the programmed RX threshold1.
This is a **STRONG INFERENCE within the bounded inactive virtual model**,
not a measured or recovered physical SIM status. The remaining maskFEDD stays
unknown; it includes reserved and other unestablished status/tide lanes.
All generic complete STS reads remain diagnostic.

The second guard requires the original completed first-read proof: correct
external image/site/gate/frame, exactly one admitted read and strobe, and no
physical status knowledge. The owner must independently report clear-strobe
epoch1/lastPC0822C0A4. IRQEN122 must be an actual native write at0817EE4A,
with no controller write, the genuine two FIFO flushes, retry101, TIDE1, CONF3,
and the preserved timeout enable/disable request history. No read value can
substitute for these producer and event records.

## Default-off guard and single owner update

`OpaqueSIMSecondStatusRead` defaults off and supports this read only. After
exact image/code/context preflight, it invokes the authoritative owner's
`record_status_read_strobe(pc=0817EE4C)` exactly once for the actual native
read. The only permitted owner change is clear-strobe epoch1→2 and lastPC
0817EE4C. Known mask122/value0 and unknown maskFEDD remain unchanged. The
first proof is preserved; no extra status lane or event is learned or created.

The guard returns representative0 only within the exact store-free window.
It verifies the pre-replacement scalar/flags atEE4E, then requires the actual
known R0=67B7C and CPSR33 atEE50. Every unrelated register, the full80-byte
native frame, the first proof and the post-strobe owner snapshot must remain
unchanged. Snapshot comparisons preserve data types as well as values.
Board preflight and the independent global observer reject any intervening
write. Missing/duplicate strobes, stale history, wrong source/task/frame/code,
changed flags/state or repeated reads stay diagnostic.

This does not suppress or synthesize a physical pending interrupt. It records
the native read-clear strobe within the supported partial model, with no full
status reply, new card/RX/ATR input, timeout completion or IRQ generation.
The snapshot explicitly separates modeled_status_known_mask122 from
physical_status_known_mask0.

API:

```python
guard = OpaqueSIMSecondStatusRead(external_firmware_data,
    memory_read=diagnostic_memory_read, sim_snapshot=board.sim_startup.snapshot,
    registers=cpu.reg, first_status_snapshot=first_status_guard.snapshot,
    record_strobe=board.sim_startup.record_status_read_strobe, enabled=False)
```

It uses the common read/instruction/write-observation interface. The actual
SIM TASK has entry0816C711 and stack24060+800. Saved returns at SP+0C/+4C/+7C
must be0817F239/080F6EE1/080F6B1D. The top-level owner last_write_pc retains
the historical initial IRQ-disable PC080F6EB4; the later enabled mask's writer
is checked through `interrupt_mask.last_write_pc`0817EE4A.

## Later controller RMW remains essential

The upcoming path at0817EE62 loads the complete CONT word, ORs SIMON1 and
stores it atEE66. Unlike the earlier masked read, it preserves WRSTbit2:
inputs0 and4 yield different output requests1 and5. The manufacturer names
WRST as a write-only warm-reset request. Its read convention is not established
by the W access/reset entry, and the two outputs have different possible
hardware effects. This guard does not force that essential unknown read to0
or authorize activation, deactivation, warm-reset or reserved-lane semantics.
A documented read convention or separately explicit virtual-board policy
would be needed; full generic CONT access remains strict.

## Validation

All76 configured cases in `tests/test_ot208_opaque_sim_status_second.py` pass.
The external raw regression executes all65,536 status values through the real
LDRH/ADDS, observing identical full register/CPSR/PC output and no guest writes.
Additional cases exercise all16 initial NZCV classes at four representative
status values; the ADDS replacement establishes the same known flags.
These are scalar proofs, not physical R/C behavior or card measurements.

A native-tail integration uses the real SIM owner and actual owner callback:
one status read, one epoch update, unchanged first proof, no guest writes,
unchanged unknown mask, and a diagnostic generic later STS read. Unit checks
cover history/callback/type/partial-mask corruption and every context guard.
A read-only preflight also passes against the actual captured ROM/RAM/SRAM,
registers and owner/first-read metadata, using a private metadata copy so the
live/captured owner's epoch stays1. No Home or key event follows from these
tests.

**CONFIRMED subsequent controlled continuation:** the actual second read
passes the owner callback and native ADDS replacement through the EE50 gate.
The authoritative clear-strobe epoch becomes2. Modeled eligibility remains
mask122/value0/unknownFEDD; physical_status_known_mask remains0. No IRQ or
full status word is generated. The next stop is the essential cold CONT read
at0817EE62, after84,397,619 CPU admissions, whose WRST-dependent output
ambiguity is described above. No write1/5 convention, absent-card input,
activation result or ATR timeout is selected by this acceptance.

Live identity windows:

| Span | SHA256 |
| --- | --- |
| `0817EDE0+A4` | `edcf1c875d34779c105d2e9895dd2ea7c79757b7b7bf0d7bc68c8ff1969283fd` |
| `0817F1C8+1E0` | `080d3b0b32ac45058c49c4751df71f10b47fc1a11cfcfc06350a1e647e8d9cf5` |
| `080F6DE8+18C` | `daacebd2aec4095e369a1759a6897c17dffce9b0a4e76852fb62a58285bb66b1` |
| `080F6AF8+30` | `2ee671070a968c704833db049a7ce57e219a193c207d3eea6807f2d2aca6c741` |

The composed image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Firmware, reference inputs and runtime captures remain external. No SIM owner
or machine code is changed by this component, and no staging/commits occur
under the user's visible-milestone hold.
