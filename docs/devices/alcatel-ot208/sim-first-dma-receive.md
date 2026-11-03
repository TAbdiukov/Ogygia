# Native first GET RESPONSE over local-card DMA (2026-11-03)

CONFIRMED: after the first native SELECT completed, the unchanged firmware
staged `A0 C0 00 00 16`, programmed DMA5 destination247A8 / CON40018 / COUNT22,
ran its disabled diagnostic logger, authored INS=C0 and executed W32
START8000 at080DC5E2. The source C corroborates INS-before-DMA_RUN and native
SW1/SW2/P3 result handling. Primary printed pages55–58 and103–104 establish
the DIR/DINC/DREQ half-size transfer and retained STR conventions. Runtime
addresses and actual CON40018 take precedence over decompiler offsets and
the manual's illustrative control value.

This receive remains part of the explicitly selected synthetic local TEST SIM,
not a physical card or network. Its token is appended to the first send's
existing history only after the actual native second INS and fresh six-store
configuration agree. The actual native DMA_RUN's quiet stop/ack pair is retained
and checked separately. No earlier token, timestamp, response or input budget
is reset or reconstructed.

The local backend plans its22-byte DF_GSM status response privately. A positive
virtual character interval must pass before those bytes become available. The
DMA then writes one byte per chosen positive virtual device step, waits on the
real model's refill deadline after the first16-byte window, and writes the
remaining6 bytes. These are declared test timings, not measured chip/card/bus
latency. The controller asserts its modelled T0END only after the final known
byte reaches ordinary destination memory, so the unchanged native driver
cannot consume a partial buffer as a complete response. No DMA IRQ is supplied:
the actual control has ITEN clear. START still reads its authored8000 until
the actual native STOP0.

The original native SIM interrupt/handler consumes T0END, masks its interrupt,
and reaches the actual STOP/ACK cleanup. No host callback, RTOS event, MMI
message, guest assertion or native return is substituted. CPU FIFO reads,
flushes and conflicting configuration cannot consume/discard a pending
DMA-owned response. Unsupported later command epochs and the essential
80140074 poll remain diagnostic.

External evidence under `runs/test-sim-cold-20261103-224812/`:

| Boundary | CPU / device ticks | Archive SHA256 |
|---|---|---|
| `get-response-ins-json/pre-store.ppst`, before INS | 86,176,881 / 97,701,963 | `f4487bca4e3ef17c59d835f86ab2ea5cb3dd1c1b00b87600f1df6ea9e7c8e76b` |
| `get-response-dma-start/pre-store.ppst`, before START | 86,176,905 / 97,701,987 | `5377518d94222ce89cfbe57b48e9f3897cd570c9a46cf0ed0d4a7d5a414c7df8` |
| `get-response-complete/pre-store.ppst`, original native cleanup | 86,273,988 / 97,799,070 | `ff94fcfc7c4f8b8c6a49785d4420cc5403571e8ffa88c9a233a1006b9dacc689` |

These continuations report `source_changes=[]`. A failed earlier diagnostic
export found a bytes-to-JSON projection bug in the new second-logger report;
that export was not used as the complete evidence chain. The later `-json`
capture above includes the corrected report and source manifest.

Thirteen focused tests include genuine normal-loader native START/IRQ/cleanup,
exact22-byte contents, no early T0END, first-history preservation and complete
state equality at unreceived,16-byte-refill and completed boundaries. Test
clock/port doubles are explicitly labelled separately from those native runs.
No host key or SIM-present Home acceptance is claimed. The next native APDU
remains the next bring-up step.
