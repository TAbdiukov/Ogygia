# OT-715 C300 auxiliary serial configuration

`ot715.aux_serial.AuxSerialPort` retains the four configuration halfwords used
by original initializer `03CF081C`. The later native service chain identifies
this endpoint as the SIM serial port (**STRONG INFERENCE**), as detailed in
[the SIM warning investigation](ot715-sim-warning.md). An optional
[local card backend](ot715-sim-serial.md) now supplies reset/ATR and byte
transactions through the original driver. The configuration-only behavior
below describes a device constructed without that card backend.
Register names in the module describe their observed use, not a recovered
hardware datasheet. No radio or network service is implemented here.

The OT-715 factory fallback supplies a **TENTATIVE** zero cold value only for
the four known configuration registers. The fallback is enabled by default;
`--no-factory-resource-fallback` selects strict execution. The standalone
device defaults to strict mode, which requires preceding writes before
configuration readback. LG W5200 does not instantiate this device.

## Native access evidence

All addresses below are physical execution addresses; file offsets are the
address minus `03A00000`. Raw instructions are authoritative. The decompiler
reduces `sub_32F081C` to `return 0`, losing nearly all initialization behavior.

| Halfword register | Native evidence | Implemented boundary |
| --- | --- | --- |
| `0600C300` | `03CF0840` reads initial control; `03CF0880..8B2` performs masked configuration stores; `03CF08E8` reads back to RAM `03000668` | Retained full halfword; cold zero only in offline profile |
| `0600C30C` | `03CF0844` reads initial configuration; `03CF0878` writes modified value; `03CF08F4..8F8` caches readback at `0300066A` | Retained full halfword; cold zero only in offline profile |
| `0600C310` | `03CF0846` reads, `03CF0868` writes `0100`; `03CF08FA..8FE` caches at `03000666` | Retained full halfword; cold zero only in offline profile |
| `0600C31C` | `03CF0842` reads, `03CF08CA` writes `0300`; `03CF08EE..8F2` caches at `03000664`. Helpers `03CF0C8E` / `03CF0CF6` set/clear individual bits by selector | Retained full halfword; an event-mask role is STRONG INFERENCE |
| `0600C314` | Parent initializer `03C22D00` reads and discards after initialization/callback setup. Interrupt-side entry `03C22D50` saves the read in RAM | Empty event latch only after complete guest configuration in offline mode; nonempty bits/acknowledgement UNKNOWN |
| `0600C308` | `03CF0B98..B9A` loads each source byte then performs `STRH` to this fixed port | Transmit attempts stop; no transmission/completion is invented |
| `0600C318` | `03CF0BC0`-family receive helper tests bit `0100` and copies received low bytes | Reads stop; no empty marker, received byte or error bit is invented |
| `0600C320` | `03CF0ACC` extracts bits 11:8; `03CF0AEC` extracts bit 1 and receive code combines them for its count. Other helpers test individual bits | All reads stop; no FIFO ready/count/status response is supplied |

Only exact halfword accesses to these slots are routed. Register holes,
unsupported widths and status/data writes stop. **CONFIRMED:** accesses,
masks, store ordering and native readback into cached RAM. **STRONG INFERENCE:**
retaining configuration stores. Electrical effects, write-key behavior of
the upper `A` nibble and any self-clearing control bits remain unmodeled.
Configuration writes do not claim that serial activity has completed.

## Initialization and empty events

The native initializer starts only when byte `0307DFCA` is one. It brackets
configuration with auxiliary commands `0200` / `0100` at `06000800` and real
delays through `03CF107E` / `03CF1048`. It also accesses system controls
`06000008` and `0600081C`; those belong to the separate system/DSP devices.
The serial backend neither alters their values nor bypasses the waits.

With the explicit zero configuration, original instructions produce retained
values `C300=A150`, `C30C=A000`, `C310=0100`, `C31C=0300`. The original code
then reads and saves those values itself. The parent `03C22CB2` installs four
native callbacks and reads `C314` at `03C22D00`, immediately replacing the
returned R0 without testing it. This supports an initial event-drain role,
but does not establish read-to-clear versus another acknowledgement mechanism.

The bounded offline policy therefore permits **only an empty event read**
after the guest has written every configuration register. No TX/RX transaction
is accepted, no external byte arrives, and this device generates no events or
IRQs. Repeated empty reads remain empty. Strict mode, incomplete configuration,
nonempty events and all event-register writes stop. This is a **TENTATIVE**
no-events policy for the configured offline endpoint, not an unconditional
zero read for unknown status registers. `C320` remains a separate blocker.

The `aux_serial` trace category includes configuration reads/writes, provisional
reset reads, empty event observations and rejected transactions with caller
context. Snapshots expose retained values, written registers, event reads,
pending events and blocked accesses. Without a local card backend there is no
timer-driven serial completion. Attached-card deadlines and receive events belong
to the separate [SIM transaction policy](ot715-sim-serial.md); no resource/CPU
HLE is implemented by this serial module.

## Validation

`tests/test_ot715_aux_serial.py` passed **13 tests** with external
`OT715_FIRMWARE`. Isolated original-instruction cases execute `03CF081C` and
its complete parent `03C22CB2`, including the real stable-counter delay loop,
configuration stores, readback caches, callback registration and empty event
read. Surrounding system/access-control values are explicit test inputs;
these fixtures do not establish those peripherals' reset semantics or claim
that the full boot has a working serial interface. A strict native case stops
at the first unknown cold configuration read. Original TX/RX and interrupt
helpers stop at their unmodeled data/status accesses. Every native case checks
that all external image bytes remain unchanged.

Unit cases cover strict versus offline configuration, complete-configuration
gating of empty events, rejected nonempty events and writes, status separation,
retained values, exact widths/holes and trace context. Without the external
firmware variable the six original-instruction cases skip.
