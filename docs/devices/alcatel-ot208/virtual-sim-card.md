# Separate local TEST SIM controller

The user explicitly requested a virtual SIM as a new bring-up lane. The
separate `sim_policy="virtual-card"` selects a synthetic local card through
the original native SIM controller/driver. Intrinsic selection remains strict;
the existing unlocked TOML still selects its earlier no-ATR policy. The new
card policy requires the old no-response/shutdown/retry owners to be disabled.
There is no network service, real subscriber credential, authentication result,
card-presence GPIO, host MMI message or direct UI shortcut.

## Evidence and scope

**CONFIRMED primary register interface:** the cached MT6223 Rev2.10 manual
SHA256 `8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`,
printed pages95–104, defines the H16 SIM interface at `80140000`:

| Offset | Contract used here |
| --- | --- |
| `00/04/08/10` | CONT, CONF, BRR and IRQEN control/configuration fields |
| `14` | RXTIDE bit1 is a FIFO level; T0END bit7 and SIMOFF bit6 are R/C events |
| `20/24` | Retry limits and FIFO threshold encodings |
| `30/34` | Data byte in a halfword access; FIFO occupancy and write-to-flush |
| `40/44/48/4C/50` | Activation, deactivation and character/guard/error timing parameters |
| `60/64/68/6C` | T=0 INS/direction, P3/remaining count and SW1/SW2 procedure/status bytes |

The selected related-family `drv/include/sim_hw.h` corroborates the addresses
and bit names. `drv/src/simd.c`, lines1046–1107, supports the ATR receive
state-machine purpose. The supplied original C, `sub_22BEA4` near592578,
supports the native ATR flow, and its command body near455824–455939 shows
five header bytes, P3, INS/direction, SW1/SW2 and DMA integration. These files
are read-only evidence and are never compiled into the emulator.

**CONFIRMED unlocked raw instructions:** cold CONT read `0817EE62`, OR and
actual H16 store `0817EE66` finish at `0817EE68`. The registered DRIVER HISR
reads status at `0822B8E6`; RXTIDE2 calls `0822BDF0`. In native WAIT_ATR state1,
that function reads TS once at `0822BE2A` and T0 once at `0822BE68`. With
`3B 00`, it follows its own zero-extra-byte branch, stores result4 and reaches
its original event-setting call at `0822BEC6`. The decompiler repeats DATA
expressions while testing cached bytes; its apparent extra reads are not used
as a bus specification. Raw instructions and actual execution take precedence.

The first native TIDE value1 encodes a two-byte receive threshold. Therefore
the initial test ATR presents both bytes together. OT-756's one-visible-byte
transport cannot be copied directly, although its shared synthetic `SimCard`
T=0 backend is reusable.

## Deliberately virtual behavior

`VirtualSIMCard` reuses only the existing exact cold read/OR/pre/store/commit
proof and old-owner invalidation. It does not consume or emit the no-ATR20
policy. A current SIM task, saved caller chain, live code/literals, actual quiet
configuration and completed second status strobe must all match. Both actual
store observers and the post-store gate remain required. There is no late
adoption, missing-token reconstruction or API for inserting an ATR into a
saved no-SIM phone.

After the real activation, this separate owner exclusively handles its known
SIM registers. Reserved read lanes have an explicit virtual zero
representation; physical reserved values remain unknown. The local card's
chosen ATR is `3B00`. Its chosen activation delay is
`ceil((3*(AFC7+1)+400)*qbit_ratio/3)` device ticks. Character/refill delay is
`ceil(372*12*qbit_ratio/3)` ticks. These are test conventions, not recovered
chip timing or measured electrical behavior. The optional one deactivation
uses the earlier explicitly virtual three-DTIME-stage conversion; another
activation remains diagnostic rather than adopting retained SIMON state.

RXTIDE is derived from visible receive occupancy exceeding the written
threshold. Status reads clear only the model's R/C event lanes. DATA consumes
one actual visible byte, and an empty read traps. IRQEN gates this owner's
native logical-source4 level; global interrupt masks remain firmware work.
No CPU exception, native RTOS event, callback or ordinary RAM write is supplied.

The T=0 subset requires actual T0EN, an enabled clock, staged header/data,
matching INS/P3, idle controller/FIFO and a fresh bounded command. A private
backend plans the response; positive virtual time must pass before it commits.
Up to16 staged TX bytes,256 response bytes and512 commands are supported.
Large RX data uses bounded16-byte windows and positive-time refills. T0END
occurs only when the final response window is available. The original driver
must read FIFO/SW fields and update its own buffers and task state.

The default `--sim` profile uses the shared W5200 **NTS** synthetic subscriber
data. The configured name is provided through EF SPN, with IMSI and ICCID
in their own SIM files. Their layout and PIN behavior use the shared local-card
backend. Unsupported authentication/instructions return
explicit card error `6D00`; no radio authentication is implemented. PPS,
streaming TX tides, DMA, T=1, warm reset, changed baud timing and unidentified
registers remain diagnostic. In particular, the real command path may reach a
DMA dependency before this FIFO-only subset can complete a native APDU.

## Selection and complete states

Use a fresh reset with the external unlocked package and the configured
local SIM.

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\external\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --sim --window
```

Add `--operator-name "Lab"` to override the card name at launch. For a
reusable profile, add a `[sim]` section to a copy of the unlocked TOML.
JSON configurations use a `sim` object with the same fields.

```toml
[sim]
inserted = true
operator_name = "NTS"
imsi = "001010123456789"
iccid = "89010000000000000001"
pin = "1234"
pin_required = false
```

`--sim` and `--no-sim` override insertion at reset. A selected card uses the
original SIM driver, including the OT‑208's 16-byte EF BCCH layout. The firmware
uses **Searching** for SIM-present standby while radio registration is unavailable.

Archives require the same configured card identity and retain its current
files and transport state. Existing `sim_policy=virtual-card` configurations
with no `sim` section still select the historical **OT208 TEST** identity and
load their matching archives. To select that historical card, use these flags
in place of `--sim`.

```text
--set sim_policy=virtual-card --set sim_shutdown_policy=strict --set sim_retry_policy=strict
```

The controller API accepts the external composed image plus explicit memory,
register, passive-owner, second-strobe, clock, IRQ and owner-invalidation
callbacks. `enabled=False` is intrinsic. Only the actual native cold producer
creates activation credit. `next_deadline`, `advance`, ordinary H16 read/write
overrides and the existing opaque sequence observers provide Machine routing.

State policyV20 retains the complete controller/FIFO, private pending backend
plan, card files, counters, native request proof and spent input histories.
Fresh constructors rebuild callbacks. Its validator admits only this explicitly
registered shared card class and complete typed fields. An older strict/no-ATR
archive may add only a fresh `None` card root under the same older policy.
Selecting `virtual-card` has no older configuration variants: normal loading
of a saved no-SIM Home under this selection fails. Reset creates a new local
card; this lane adds no separate cross-process SIM-file store.

## Shared NTS profile standby

**CONFIRMED, 2026-11-26.** A headless run started from an unlocked reset
with the shared NTS defaults and reached native **Searching** standby after
139 SIM commands and 139 DMA starts. Native SIM reads included EF SPN, IMSI
and ICCID. The firmware generated LCD frame 51 with all keys released.

The external capture `ot208-nts-profile-receive-20261126/standby-after-sim`
contains `frame.png`, the diagnostic and `state.ppst`. The state SHA256 is
`3432b8e664d57bd898f1cc5735e765803da0cd5b3c70ec164a304aa58f02df18`.
It restores at CPU `206820002`, device `332028160` with the full 8208-word
receive history. The restored frame matches native LCD RAM and the earlier
OT208 TEST standby frame. The restored machine ran 500 further native
instructions and retained the NTS card and all 139 transactions.

## Validation and current runtime status

The new component file passes47 configured checks with zero skips, including
the original cold instructions and isolated native IRQ/HISR ATR branch.
Its native test stops before the real RTOS event call; that is not a successful
SIM-present phone boot. Separate controller tests perform SELECT MF and GET
RESPONSE, including16+6-byte receive windows, through register accesses. Wrong
widths, unknown registers, incomplete headers, changed authority, clock
regression, exhausted bounds, unimplemented modes and malformed saved state
remain diagnostic. Snapshot data is detached and older no-ATR behavior is
covered independently.

The initial integration group passes107 checks with zero skips. It covers
explicit/exclusive profile selection, actual native Machine/Board cold-store
dispatch, old-owner invalidation, deadline scheduling, full reset-state
roundtrip and refusal to load a genuine no-SIM Home as a card-initialized
phone. The12 later pure state-validation cases are included in the47 component
checks above. A fresh headless reset run is now being used to establish the
actual next native boundary. SIM-present Home and native card-command
acceptance remain open until that run supplies runtime evidence.

## Later executable evidence (2026-11-03)

The fresh-reset native path has now consumed both ATR bytes, staged its first
SELECT, issued its real DMA start and handled the local card's T0END through
unchanged firmware. The local backend selected DF_GSM, and native code staged
the following GET RESPONSE header and receive-DMA configuration. See
[the first DMA-send evidence](sim-first-dma-send.md) for exact captures,
virtual timing, retained start-bit semantics and full-state checks.

Two unidentified debug-register reads are handled only as opaque values
through the verified disabled native logger. Their stack copies keep persistent
uncertainty, including after save/load; they are not known status zeros.
See [the diagnostic-discard evidence](sim-t0-debug-discard.md). Unknown
essential status and receive transport remain diagnostic. This supersedes
the earlier FIFO-only implementation status above without claiming
SIM-present Home or physical card/network operation.

The first native GET RESPONSE has subsequently completed through DMA as well:
all22 local-card response bytes reached the firmware's actual destination,
then the unchanged SIM handler consumed T0END and reached native cleanup.
[Receive evidence](sim-first-dma-receive.md) includes genuine pending,16-byte
refill and completed full-state comparisons. Later APDUs remain bounded by
their own native request/protocol evidence; SIM-present Home is still open.

The firmware next performed an actual legacy reinitialization, including
deactivation and a fresh read/OR/store request. A separately retained token
now gates one second local ATR, with both actual store observers and positive
virtual time. The original native interrupt handler consumed those two bytes;
the following SELECT/DMA setup remains diagnostic. See
[legacy reactivation evidence](sim-legacy-reactivation.md). Original activation
and both earlier APDU histories remain intact. No later reset or physical
voltage claim is implied.
