# Remaining startup work

This is one bounded look-ahead from the restored031 checkpoint and native032,
not a complete reachability proof or a promise of three remaining fixes.
The supported image is the16MiB image identified in the [evidence ledger](evidence-ledger.json).
No-SIM/Home and SIM insertion have not been observed. Full regression remains
explicitly deferred.

| Family | Evidence and current decision |
| --- | --- |
| Record-C NOR writer | **CONFIRMED — native032:** the next stop is copied PC`0x3C57A`, outer return`0x03B6E32D`, task1002/SP`0x0314DCA8`. The existing packed-lane assist recognizes other parents. **CONFIRMED — binary:** parent`0x03B6E288` has21 writer calls with a different frame. Recover these together, preserving original program/poll/merge instructions and live source ownership. |
| Pin/reset configuration and mixed input | **CONFIRMED — binary; conditional execution:** the1981→1982 route can access another80xx register family. Its stored fields and mixed input require a separate contract if reached; no ready input is authorized by the static call graph. |
| Secondary serial channel | **CONFIRMED — binary; conditional execution:** B77D18→B719A0/copied140xx uses the distinct A800 channel, outside the implemented transport. Initialization/status/receive should be investigated together. No incoming packet is inferred. |

Thus the shortlist is **one current family plus two conditional families**.
Those branches may not run before No-SIM; unexamined branches may add work.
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
