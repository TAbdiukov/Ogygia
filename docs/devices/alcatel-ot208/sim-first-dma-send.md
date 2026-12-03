# First native local-SIM DMA send (2026-11-03)

CONFIRMED runtime sequence in the external ALNL1 image:

1. The native SIM task consumes ATR bytes `3B 00` and stages `A0 A4 00 00 02`.
2. Original DMA configuration writes PGMADDR=`2476D`, CON=`14`, COUNT=`2`.
   The ordinary source contains `7F 20`.
3. H16 INS=`01A4` at `081A94A6` precedes the actual W32 DMA START=`8000`
   at `080DC5E2`. Requiring a complete data payload at INS was disproved.
4. The local test-card transfer selects DF_GSM (`7F20`). The unchanged native
   interrupt/driver path consumes T0END=`80`, then executes W32 STOP=`0` and
   ACK=`8000` at `08187C48` / `08187C4E`.
5. Original firmware stages `A0 C0 00 00 16` and programs its next receive
   destination `247A8`, CON=`40018`, COUNT=`22`. That programming alone does
   not authorize or complete receive DMA.

The supplied primary manual, printed pages55–58 and103–104, describes the
byte/SINC/DREQ selection, PGMADDR source/destination direction, INS-before-START
ordering, derived RUN/remaining fields, retained STR and separate ACKINT.
The family DMA header agrees that control`14` is byte/SINC/DREQ with SIM master
selection. The manual's illustrative SIM recipe uses`74`; the actual firmware
uses`14`, which wins. In particular, the hardware manual explicitly says STR
does **not** clear itself when a transfer finishes. The model retains the
authored`8000` until the real native STOP0. ACKINT is not a card ACK/status.

`VirtualSIMCard` records an awaiting-payload token only at the exact first
native INS, with its five staged bytes, P3, caller, original code, fresh three
DMA stores and actual timestamp. That store produces no card result or IRQ.
`SIMDMAChannel` accepts the actual native W32 START only after that token and
the original ordinary source/descriptor/frame agree. It retires the separate
reset-idle owner, which thereafter cannot return its old global reset zero.

Byte movement and card timing are deliberately virtual: the two-byte send
finishes after two configured virtual character intervals. The local backend
then waits another positive virtual interval before committing its response.
This is not measured electrical timing, DMA bus accuracy, network service or
physical card authentication. The actual CON14 has ITEN clear, so no DMA IRQ
is supplied. Derived RUN5/remaining state follows this one accepted virtual
transfer; other channel activity and unsupported widths remain diagnostic.
The original SIM controller/IRQ and CPU handle the local T0 result.

The first source/configuration, INS token, transfer bytes/ticks, old-owner
retirement, native STOP/ACK and subsequent setup/configure control stores are
retained together. A complete state restores them and binds fresh callbacks
to the restored card/old DMA owner. V26 allows an exact older card archive to
add only an unissued DMA-token field when INS is still0, commands0 and no
private T0 plan exists; it cannot reconstruct a previously issued command.

External coherent captures under `runs/test-sim-cold-20261103-224812/` include:

| Boundary | CPU / device ticks | Archive SHA256 |
|---|---|---|
| `first-dma-start/pre-store.ppst`, before native START | 86,030,465 / 97,555,547 | `cf240bc2f87d5cbfc38c123b803df00efbb70064a53278821f0358b49005e864` |
| `first-select-stop/pre-store.ppst`, after native T0END, before STOP | 86,175,168 / 97,700,250 | `69a546a869ef5c3476c7e2040efdb6100d1ad62d0f6239f7964c10cb79b9376e` |
| `get-response-setup/pre-store.ppst`, next native setup | 86,175,783 / 97,700,865 | `053a7f38a7471ad3242289a24ca3274f1b25197378e2c4962514e14337822258` |
| `get-response-programming/pre-store.ppst`, before next PGMADDR | 86,175,928 / 97,701,010 | `21fdc5ddbddc77581a9321962d09169a84c7d878a19135ff1d122000654c9ca6` |

Each listed continuation reports `source_changes=[]`. The initial reset run
reported an unrelated concurrent UART-file change; it must not be relabelled
as a source-frozen full reset. No contact was injected in this SIM lane.

Validation covers the actual native START, retained STR after positive-time
transfer, strict access/caller/source/clock checks, old-owner retirement,
original native STOP/ACK and next receive programming, and complete normal
save/load comparisons. Isolated controller and clock doubles are explicitly
labelled in the tests. Subsequent transfers have separate [receive evidence](sim-later-receive.md)
and the full observed route reaches [native TEST SIM standby](sim-native-standby.md).
