# Final shutdown retained SIMOFF probe

2026-11-04. This is a separate, initially disabled CPU-confinement leaf after
the actual [resource99 final cleanup](shutdown-final-cleanup.md). It adds no
SIM command, retry, status, card byte, completion, timed event or IRQ.

**CONFIRMED actual boundary:** the external coherent archive
`native-shutdown-sim-retained-pre-read-20261104-045400/pre-boundary.ppst`
stops before H16 `80140000` at `0817EE8A`, CPU221963901/device546324733.
The SIM task is the native TCB24860, SP247D4/LR080F6DD9. Long-End shutdown
flags are `0000000000010000`, screens are cleared, resource99 is stopped,
its final queued zero and AFE-bit0 clear are complete, and the final
NVRAM/disk/RTC shutdown sequence has not yet begun.

All four original no-card attempts and their shutdowns remain retired.
The three additional epochs retain all previous events and commands; both
original zero probes are also spent. The actual last OFF0 has both native
store observations and its native result/cleanup receipt. The physical CONT
authority remains unknown-maskFFFF/known-mask0 with12 accepted writes.
That is why the finite startup owner correctly refuses another probe instead
of resetting or extending its old budgets.

**CONFIRMED raw path:** `0817EE84` creates the helper frame, `EE8A` loads H16,
`EE8C` shifts left31, and `EE8E` branches on the resulting sign. Retained
modeled SIMON/CSTOP bits0/1 are0 under the already selected virtual OFF0
convention. All14 unknown upper lanes are discarded by this shift. Native
BPL takes `0817EF12`, restores the frame and returns to `080F6DD8`; no
same-word command store, SIMOFF event or status read occurs on this path.
The raw caller `080F6DC8` invokes this helper at `080F6DD4` between its native
clock-control calls. Original C `sub_22B8D4`, lines592130–592158, corroborates
the low-bit test and fast return; `sub_1A2F2C`, lines448224–448232, supports
the clock-wrapper order. Its offsets are not used as binary truth.

**STRONG INFERENCE / model dependency:** the old approved virtual SIM policy
retains the last authored R/W low2 as0 for these masked readers. This is not
evidence that a physical full CONT read is zero. Primary SIMON/CSTOP R/W field
semantics do not establish WRST/reserved readback. The new leaf carries the
same model convention explicitly, changes no physical known mask and grants
no new virtual response budget. Essential full-word/RMW reads remain strict.

`OpaqueShutdownSIMOffProbe` is default-off and independent of the original
retry controller. Admission checks the exact image/code/literals, task,
register tuple, saved caller, shutdown flags, completed final-cleanup owners,
unchanged SIM authority and every finite startup/off/probe history. Its
diagnostic copy of the48-byte stack frame does not release any existing
unknown-memory guards. While upper lanes are live, the exact two following
PCs, unchanged registers/frame/owners and known NZC result are mandatory;
unrelated reads and every write reject. One completed admission cannot be
replayed. No actor is reconstructed from a late snapshot.

Configured isolated validation:30 cases pass, zero skips. The actual external
RAM/ROM/register fixture executes the unchanged leaf through its caller
return with no ordinary/device stores, unchanged owner snapshots and no new
event. All16,384 possible upper-lane assignments yield identical registers,
flags and store-free return in a mathematical native-code proof. Callback
test doubles use copied actual metadata and are explicitly isolated; this is
not installed Machine/runtime acceptance. Wrong width/PC/SP/frame/task/code,
old-history changes, physical-mask promotion, intervening accesses and
rewritten scalar state reject. No firmware or capture bytes are committed.

## Installed native acceptance

V43 constructs this actor only alongside the existing initial-retry and final
resource99 AFE-clear owners. It routes before the spent retry controller and
uses the normal exclusive scalar-instruction guard. Store-free pending owners,
including the separate completed-SIM-DMA fence, reject a device write before an
earlier output owner can mutate state. No input policy or shipped profile is
changed.

**CONFIRMED installed execution:**
`native-shutdown-sim-fast-return-20261104-051000/pre-boundary.ppst` executes
five original admissions from the genuine pre-read to `080F6DD8`, at
CPU221963906/device546324738. Its error is null and immutable-source manifest
records no changes. There are no new contacts, native keys, SIM commands,
status inputs, interrupts or ordinary-memory writes. All earlier SIM/audio
sources and spent budgets remain identical. The whole normal archive saves
and restores with fresh memory and parent callbacks and equal CPU/device,
memory, uncertainty and history graphs.

Exact V42 migration adds only this fresh unissued root. Its completed-DMA
status/fence histories, V41 final zero authority, V39 low2, FF, BPI and
cold-receive records stay required. Current V43 cannot drop the new scalar,
frame, source proof or root. Later functional full-CONT reads remain strict.
The final storage and RTC control sequence is still unvisited; this leaf
alone does not demonstrate handset power-off, storage drain or physical
keyboard acceptance.
