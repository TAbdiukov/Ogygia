# Third-tone initial-order queued zero

The original native H16 zero store during the
[third-tone first wait](keytone-cycle3-initial-order.md) is now recorded.
This is CPU output only. It supplies no analog readback, status, IRQ, timer
expiry, start2 reply or physical audio result. The following FF store remains
a separate captured boundary.

The source image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The genuine pre-zero archive is
`native-sim-sos-keytone3-final-20261104-193500/before_queued_zero.ppst`, SHA256
`4ff4e077d6f254bc91d3211aa62d55c1b4be278f3def7b854e695c1fe1aba91f`.
At080D8EAA, CPU210804844/device388429068, the actual writer has R1=80500208,
R2=0 and SP40005C14. The current request is58763, first Sleep2 kernel2034;
the native return is unobserved and only idle0 has been spent.

## Actual native wait structure

The MED embedded timer is at28124, TCB280AC+78h. Its ordinary words are
`0,0,280AC,2F8A4,2F548`. Thus+84h is a next link, not the address of a new
independent timer. MED's zero delta does not by itself prove expiry.

A read-only native trace from the real first-call archive observed insertion
at08101CEC..08101D5C. The function traverses the actual delta queue at
40005EC8. The existing head2F548 retains delta2; the request2 subtracts that
delta, then inserts MED with delta0 between that head and2F8A4. Original
stores at101D4E/52 write MED's next/previous links;101D56/58 write both neighbor
backlinks;101D5C writes the remaining delta0. The task's native wait state is2
and its active field+74h is1. The two-tick wait remains represented by the
head2 followed by MED0.

External `research/keytone3-native-wait-trace-20261104/proof.json` retains the
exact code bytes/hash, guest-write PCs/values, call chain, original task data
and source hashes. That trace yields before pre-zero and is not a newly
resumable checkpoint or completion claim. It supplies no input and changes
no guest byte. The full native continuation below independently reaches zero.

The A guard derives both links from the MED node, verifies ordinary bounds,
the actual global head, head delta2/next, successor backlink, owner self,
first-call/request/frame/clock and pinned insertion code. It does not accept
an arbitrary replacement timer address or substitute B's delta2 layout.
It uses no successful-state cache and rereads the required current data.

## Output and retained sources

The existing finite `KeytonePowerOutputCycle` verifies its owned identifier4
programming descriptor, actual third-stop/new-open identity, AM7/7, register
queue6/6, original queued writer/caller and complete prior analog history.
The A source retains first FF/partial1C/zero/FF, second1C/zero/FF and shutdown
ledger3. B's independent pending-FF-restart history remains a separate path.
Mixed histories are rejected.

`record_keytone_cycle_output` adds only a closed serial3, zero-only A history
alternative. It appends the exact actual request to the existing ledger and
preserves every old publication. B and later proven B cycles retain their
old format and behavior. No constructor field, callback, schema, public proof
key or input convention is added. This A alternative does not authorize FF.

The existing proof binds the actual request and Sleep2 hashes, ordinal58763,
complete programming/shutdown/stop/AFE predecessors, current source-analog
hash and real store clocks. After the CPU store the current authored word is0
with known mask1F and unknown upper11 maskFFE0. No whole-word readback0 is
permitted. Native timing and all source snapshots remain unchanged.

## Genuine continuation

Run `native-sim-sos-keytone3-zero-20261104-194000` reports errorNone and
`source_changes=[]`. It adds no contact, policy, IRQ, reply or memory patch.

| Archive | Boundary | CPU / device | SHA256 |
| --- | --- | --- | --- |
| `after_queued_zero.ppst` |Original store complete; D8EAC |210804845 /388429069 |`39c5d145d7f1376e939666283cc9ae2d4007d7594d2e3c76a995bc31253ab71f` |
| `before_queued_ff.ppst` |Before next native store; D8EAA |210809085 /388589061 |`d3cb045d1435eaf85b536f041f56199a4c4b75c2f0c4883e7ee7bc5870d7e5d9` |

At the latter boundary the real queue is7/7 and kernel2035. The linked MED
node remains0 behind its stored head2. No expiry or countdown is inferred
from that unchanged stored delta. SleepReturn/start2 are still absent. All139
SIM commands/transfers, eight released matrix edges, ring5/6 and four native
callbacks remain retained. The first `1` is still pending; no new digit or
call display is claimed.

The146 configured component checks passed without skips in82.34s, including
35 new A cases and111 old B cases. They cover the original one-instruction
store, native delta links/code, source/clock/caller/type changes, complete
history preservation, replay/read rejection and no implied FF permission.
The installed actual store preserves all RAM/SRAM and prior request/budgets,
then restores the complete graph. Three additional corruption checks verify
normal-loader rejection of missing authority, request hash or source history.

The first installed negative incorrectly expected the existing detailed
power crossjoin to reject at archive creation. That frozen codec validates it
at normal load. Its native/full-state positive passed; the three corrected
consumer checks passed without skips in90.62s. No production guard changed.
The test-only post-run correction and restored native source identity are
recorded in external
`research/keytone-cycle-initial-zero-test-correction-20261104/amendment.json`.
