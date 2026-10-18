# Remaining startup work

This is one bounded look-ahead from restored031 and native032, updated after
native043. It is not a complete reachability proof or a fixed number of fixes.
The supported image is the16MiB image identified in the [evidence ledger](evidence-ledger.json).
No-SIM/Home and SIM insertion have not been observed. Full regression remains
explicitly deferred.

| Family | Evidence and current decision |
| --- | --- |
| Record-C NOR writer | **Resolved within scope:** all21 original call sites have controlled coverage; native035-039 execute original programming and reach4526 completed NOR operations. This does not prove settings durability. See [NOR evidence](nor-byte-tail.md#record-c-native-parent-and-first-consumed-byte). |
| Pin/reset configuration and mixed input | **Correction:** initialized80xx fields already have Board stored-register support; they were overstated as a missing endpoint in the initial shortlist. Conditional mixed-input semantics still need evidence if reached. No ready input is authorized. |
| Secondary serial channel | **Resolved within scope:**039's A818 stop is preserved. Native043 now executes original open/configure/close with an explicit disconnected [A800 endpoint](a800-serial.md); receive data and hardware IRQs remain unavailable. |

The examined hardware families now have scoped contracts. The current unknown
is the GUI service handoff below, while higher-priority native NOR work is still
active. This does not count or bound future stops. The second descriptor on9800
is resolved separately and is not A800.
SIM insertion later needs its own C300/source8/ATR/APDU transport, beyond the
already implemented stored C300 bank.

The GUI is inside original startup callback DD7AEC, suspended while waiting for
the5001/property01870024 service response. Joining that response to the GUI and
then the native class12/event01BB notice remains unresolved software work.
It is not evidence for supplying a GUI flag, task return or DSP reply. The
inspected text decoder, LCD and memory primitives already execute or have
their documented model contracts.

Native032 now transmits035E/0300/0000 with header0305, wire6 and strobe0101,
retiring ready3 while retaining exactly two A8 replies. Native code owns its
countdown2/flag08 and later192A message; no third response or extra countdown
interrupt is supplied. Completed NOR operations advance154→178 before the
new writer-parent stop. These are runtime observations, not settings durability
or visible No-SIM acceptance.

Much of the elapsed work has been original filesystem/resource initialization
and service waits. Several stops also came from narrow helper/caller coverage,
including the finite TX catalog. A bounded general transmit contract could
remove those artificial stops; it would still need live producer/queue,
instruction, width, publication and ACK proofs. Receive success remains a
separate evidence-gated contract. Save-state progression retains executed work;
it does not repair guest state or count as a new cold boot.

Saved037p3-p10 retain the same1881-byte native relocation, with remaining bytes
1760 -> 448. By038p6 it has completed and the original request has advanced.
Thus tiny requests can trigger kilobytes of copying; NOR operations are not
request counts. No total startup-work estimate is established. See
[diagnostic volume](performance.md#storage-initialization-diagnostics).
