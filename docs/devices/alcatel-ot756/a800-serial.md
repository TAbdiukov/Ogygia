# Secondary byte serial channel

The current runtime uses the [two-port native UART model](uart.md), with raw
bidirectional host endpoints and original RX/TX ring and interrupt paths.
The disconnected policy and native observations below are retained history.

## Historical disconnected policy

The exact supported image uses a separate byte bank at0600A800, distinct from
the9800 transport's two descriptors. `ot756.a800_serial` owns policy
`ot756-native-channel1-a800-disconnected-byte-bank-v1`. Physical controller,
peer, capacity and electrical timing remain **UNKNOWN**.

**CONFIRMED — binary:** native open/configure/transmit/close and busy/empty
queries use sixteen admitted instruction sites. STATUS bits3/4/5 control
busy/RX-empty/TX-full branches. The implementation supplies STATUS10 as an
explicit **virtual disconnected policy**: no RX bytes, no busy transmitter and
no full transmit FIFO. Accepted TX bytes drain immediately to a diagnostic
sink. No ASCII41, hardware IRQ, notification or function result is supplied.
Other data reads, interrupt handlers, widths and contexts remain strict.

Four configuration bytes at A808/A80C/A810/A814 store native format/divisor/
control writes. Initial CONTROL0 is virtual; native RMWs execute. Admission
requires exact image and driver code, Thumb SVC, initialized current task1008,
its declared stack, published channel1 state, native frame/channel/return and
gate state. Original low-byte operands and Board STRB leases are checked.
Open first reads status before requesting clock3; later active paths require
that native request and the complete byte bank. Unrelated addresses return
from dispatch before reading any CPU registers.

The existing Board configuration dictionary gains optional byte keys, with
strict integer bounds and native-order prefixes: CONTROL, low divisor, high
divisor, format. An enabled control requires all four. Later config stores
cannot skip their predecessor. No profile/class fields or save-state policy
identities change; old pre-initialization graphs remain valid. Malformed
stored bytes reject during replacement validation before session adoption.

**CONFIRMED — passive native040 and restored native043:**040 captures the
first A818 read at B71A18/LRB71A0D/SP0314C804, task1008/TCB1EFC, gate1 and
clock mask0800.043 normally restores040p3 and completes native initialization,
configuration and close. Its final stored bytes are CONTROL78, lowA4/high02,
format70; the driver base/mode are zero, clock3 is off, and native source26/27
vectors are installed. The original enable79 and close78 stores establish
this route; no external byte exchange is inferred.

Whole043 is **BUDGET_EXHAUSTED2**, not a boot pass:89536Q/41832233 entries/
2865152 virtual ticks,6155 completed NOR operations, pending none. The native
logo remains unchanged; GUI/text/notice observers record no hit. Its runtime
fingerprint is8acc9cf6ee3f9f820c4950dbcc382fa5fb34d872fd761a89dd80b651c72fb5f3.

`a800-native-fragments-001` passes **30/0 FAIL/0 ERROR/0 SKIP**,
25.16 console/25.9102266 host seconds, unchanged fingerprint
522e5c350ff5479793acd3f2e7636cddba6c5eacdb36a62700e060397662f5b1:

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_a800_serial.py -q
```

Controlled original fragments explicitly stop before ring allocation and
semaphore destruction; they do not prove a full open or boot. They cover
native copying/configuration, TX, close prefixes, actual archive boundaries,
clock accounting, code/frame/transaction failures, malformed optional bytes
and unchanged old pre-initialization state. Native043 supplies the separate
complete-route evidence. Two archive checks are selected again in the later
36-case cache batch; those overlapping counts are not additive.

No-SIM/Home, SIM insertion and durable settings were unproved by these early
runs. Later [Home acceptance](home-acceptance.md), [local SIM](sim-card.md) and
[NOR-only language persistence](settings-evidence.md) have separate evidence.
Full regression was deferred for this batch. Evidence is in ignored model-owned040/043 runs,
the30-case shared validation report and the source operation table; supplied
firmware/reference code is not packaged.
