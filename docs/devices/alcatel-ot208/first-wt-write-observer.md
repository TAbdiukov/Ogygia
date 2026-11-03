# First WT stop: observe the captured allocation after save/load

## Confirmed runtime blocker

The native TEST SIM [Idle/Searching state](sim-native-standby.md) retains its
startup player allocated at127D8. A released internal Star contact7 reaches the ordinary
first stop producer080E90CE, with R4 and the native registry both127D8. The
existing allocated-handle validator accepts it, including the unchanged MED
frame, startup SMF parameters, registration, parents and fully known control1.

The earlier capacity-only source predates the allocated-handle fix and rejects
that address at the producer. The current checked source instead reaches
080E90D0, then rejects missing continuous stop-store observation. Its host
write hook still covers only12701-63 through12749. The actual one-byte native
store is at127D9, outside that range. **DISPROVED:** a validated dynamic handle
alone is sufficient when the host observer still watches older allocations.

Original binary080E90CE is the stop-flag byte store. The unchanged producer
later clears it at0813D390; supporting original C `sub_13D8DC`, lines343521–
343605, describes that commanded-stop path. Numeric C offsets are not used as
the target's function addresses; see [binary/C joins](second-wt-stop-binary-evidence.md).

The genuine coherent pre-store archive is
`runs/native-sim-first-stop-pre-20261104-114500/pre-stop.ppst`, SHA256
`9ecfd825ecce689e4766ca53a65a4a9cf54d6957a49e2dd634486fc1055308cf`,
CPU206873783/device334979512. It contains the continuously observed pre-store
registers and no request, observed store or notification yet. No byte or
receipt is reconstructed from the later failed run.

## Host observer change and exact scope

There is no owned stop-byte watch before the verified native producer captures
its pre-store source. That source then binds the memory-write hook to its
actual byte, widening only the lower address by up to63 bytes for overlapping
ARM multiple-register writes and clamping at ordinary address0. The existing
provider still requires the exact byte width, value, PC, SP, old flag and
predecessors. The native memory-write callback must actually occur; a changed
byte or the next PC cannot stand in for it.

The existing excluded host field holds `(byte, hook)` and keeps an identical
binding on pre-store retries. A normal restore rebuilds it from the saved
captured source. No hook, address or new field is serialized into guest state;
the live registry cannot rebase an existing receipt. Strict/no-service states
need no watch. The watch remains installed for the actual later native clear
and invalidation. No virtual input, budget, reply, IRQ convention or policy
identity is added.

The fresh immutable-source replay
`runs/native-sim-watched-star7-20261104-115000` starts from the original Idle
archive, rather than the pre-store capture. It records stop127D9 at device
334979512 and commit334979513, matching the earlier control clocks exactly.
The existing seven notifications/42 reads run unchanged firmware through its
real flag clear, control3, VBI839 and software state2. Source hashes remain
unchanged. The contact is released and no extra card data or radio input is
supplied. The visible Star and native key callback remain unaccepted: the next
real stop is the completed-SIM-DMA fence at40000ED0, CPU206885714/device334992146,
which lacks a prospectively observed native status receipt. It remains
diagnostic; current bytes do not manufacture that history.

## Regression evidence and retained failed experiments

`tests/test_ot208_wt_stop_write_observer.py` passes two actual active-state
cases with zero skips in190.15seconds. They restore the complete pre-store
graph, execute the exact native byte/commit with unchanged other RAM, restore
again, observe the first real native clear and compare complete twin states.
The final inactive-profile case separately passes in4.11seconds. It first
reproduced an AttributeError without the defensive optional-hook lookup.
Its initial test-only fixture failed earlier on the unlocked image's explicit
minimum RAM requirement; that fixture was corrected, with both records kept.
These are three distinct passing cases, not one three-case invocation.
Two existing native persisted-cold12700 controls also pass, zero skipped, in
163.94seconds on the final source. They execute the real first byte/commit,
complete-state restoration and seven-notification route, covering first hook
installation when no pre-store source existed at load. Source hashes stay
unchanged; the only difference from the active SIM tests' source is the
defensive optional-hook lookup exercised by the inactive-profile case.

The first observer experiment's pytest run was manually aborted before any
case completed. Repeated hook recreation was suspected, not established as
its cause; its immutable source and empty/aborted log are retained and provide
no passing or performance claim. The final host binding is idempotent and its
fresh-entry native clocks are checked above. A separate initial driver labelled
contact20 as Star; it is an End alias. That run and an explicit rejected-label
disposition remain external. Only the corrected contact7 run is Star evidence.

External fixtures use `OT208_UNLOCKED_FIRMWARE` and `OT208_SIM_WT_PRESTORE_RUN`.
Firmware, reference C, state archives, RAM and runtime captures stay external.
No cursor, focus or OS-key automation is used.
