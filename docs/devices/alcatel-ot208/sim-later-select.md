# Third native SELECT after the second TEST SIM activation

## Runtime evidence — 2026-11-04

**CONFIRMED:** the unchanged unlocked firmware continues its third header
`A0 A4 00 00 02` from the [checked native setup/logger boundary](sim-native-command-setup.md).
It authors INS01A4, runs the original DMA_RUN quiet STOP0/ACK8000 pair and writes
W32 START8000 at `080DC5E2`. It sends the actual ordinary source bytes `7F20`.

This remains the selected **synthetic local TEST SIM**, not a real subscriber,
network, authentication service or physical electrical model. Two positive
virtual character intervals deliver the two outgoing bytes; another positive
interval commits the local backend's status `9F16`. No response data payload
is added to that SELECT. Firmware's original SIM IRQ/HISR/driver consumes
T0END, masks its IRQ and executes its own STOP/ACK cleanup. The local card has
then selected DF_GSM, with three native commands and three DMA transfers.

The native continuation immediately prepares a fourth header `A0 C0 00 00 16`
and its own fresh receive descriptor. It executes another original diagnostic
logger, leaving eight opaque reads/104 native stack stores over four retained
epochs. Thirty earlier unknown bytes have real overwrite receipts; ten current
unknown bytes remain guarded. The fourth INS has **not** been issued by this
slice and its receive transport remains diagnostic.

The coherent run `runs/third-select-20261104-012120/proof.json` records
`source_changes=[]`, no injected contacts, and these complete archives:

| Boundary | CPU / device ticks | Archive SHA256 |
| --- | --- | --- |
| `pre-start.ppst` | 87,950,566 / 99,475,648 | `16598137a09e73ac320bb83e1a5ee7a090e5bdc07350d38e34c4ed66f03d851a` |
| `pending.ppst` | 87,950,568 / 99,475,650 | `cc68feafcece6b3699b472a381fab2420e4cfebb6fa2cdff0936f45af804e8b0` |
| `pre-cleanup.ppst` | 88,095,269 / 99,620,351 | `d8cc3345c46015cd85e0267a0c4c830587562db2417696bc4aad4b0d63236b79` |
| `fourth-pre-ins.ppst` | 88,096,982 / 99,622,064 | `b7e082fb5806a35b364cbdc99883d91eceb442ba04ad08e8000041b8304d7204` |

This is a continuation of the genuine pre-INS archive, not a new full reset
claim. Firmware and every runtime artifact remain external to the repository.

## Request ownership and uncertainty

The existing card request dictionary gains an append-only `later_requests`
ledger. A later SELECT requires its next serial, the continuously observed
second ATR, prior transfers/cleanup, exact native header/P3, caller/code and
fresh three-store descriptor. INS records a token without moving bytes,
executing a card command or raising an IRQ. The original first send, receive,
deactivation and second activation records are not reset or reinterpreted.

The native DMA_RUN stop records the current token's digest. ACK and START
require that exact digest, so a changed caller, timestamp or payload cannot
borrow the earlier run pair. START also checks the original source bytes and
current native programming digest, and retires the old reset-idle owner using
the exact prior transfer cursor plus the new request hash and configuration
count. The old owner cannot return its former reset zero after any start.

DMA uses functional memory reads, including when rechecking bytes after its
positive delay. The diagnostic logger's persistent unknown stack halfwords
therefore cannot enter a payload through a diagnostic-memory side channel.
All accepted bytes, timestamps, program rows, pending deadlines, old-owner
receipts, original token hashes and native STOP/ACK records restore together.
Historical hash projections copy retained records only; they never construct
a missing request, replace an age or modify the loaded owners.

START retains the MCU-authored8000 until actual CPU STOP0, as the primary DMA
manual specifies. CON14 has ITEN clear, so no DMA interrupt is generated.
The virtual card's SIM interrupt is derived from its current response and IRQ
enable. No host callback, message, return or CPU ordinary-memory patch replaces
the native driver.

## Disproved lifecycle assumption

An initial continuation delivered the third SELECT bytes but reached the
strict IDLE EMI fence without a SIM result notification. Investigation found
that `_fill_rx` tested whether any old receive request existed: the preserved
completed first GET RESPONSE incorrectly suppressed T0END forever. The guard
now defers T0END only for an actually unfinished receive owner. The genuine
native IRQ/cleanup route then ran. The IDLE fence and its DMA-idle restriction
were not relaxed to hide this model error.

## Limits and validation

Later SELECT uses the same bounded per-request route (maximum512 commands),
but only this third transfer has runtime acceptance here. It admits no generic
instruction success or arbitrary transport. Later receive requests, short
responses, unsupported commands, essential `80140074` polling and physical
card/network behavior remain diagnostic. P3 or an expected length cannot
create missing response bytes. SIM-present Home is still open.

Regression coverage includes actual INS and START, positive-time pending and
completed states, native IRQ/result/cleanup/fourth setup, complete normal
save/load equality, original first-two-history retention, functional unknown
memory rejection, changed source/token/configuration, quiet-pair replay and
old-owner cursor/proof refusal. Isolated clock/controller metadata doubles are
explicitly labelled separately from native archive execution.

The new focused transport suite passed45 checks with zero skips. Compile and
whitespace checks passed; existing SIM/DMA regression groups are also run
against the external captures before the combined integration batch is accepted.
