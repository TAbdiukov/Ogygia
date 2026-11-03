# Prospective local TEST SIM publication and IRQ discard

Current evidence, 2026-11-04: the unchanged unlocked firmware has executed the
native response77 IRQ fence using a prospectively observed publication. This
adds no SIM data, status, deadline, interrupt, DMA completion or network service.
The existing local synthetic TEST SIM remains an explicitly virtual backend.

`NativeSIMT0PublicationReceipt` observes only an actual due T0 event. Its begin
callback runs before the existing controller publishes that event; its finish
callback runs after the existing IRQ synchronization. The controller ignores
callback returns. Observer exceptions or unavailable metadata invalidate receipt
eligibility without changing the accepted backend, response, timing or IRQ.
`VirtualSIMCard.snapshot()` is unchanged, including its policy text and keys.
The optional callback defaults to absent and is always a host-only state field.

For the qualified completed SELECT shape, a receipt records native command and
INS identity, actual deadline/publication clocks, before/after controller and
backend hashes, and the full existing completed-engine source hashes. Every
earlier DMA still needs its captured native STOP/ACK. The newest completed send
retains START8000; no native STOP/ACK is invented for it. The shared source
validator now has two explicit phases: the original public contract still
requires a future card deadline; publication requires an actual due deadline
and every DMA completion strictly before it. A deadline-minus-one value is only
a structural completion bound, never an observed device clock.

`OpaquePublishedSIMDMAIRQFence` joins a fresh accepted status and completed
IDLE fence to the actual receipt's before-card hash, then joins the current
controller to its after-card hash. DMA histories must match exactly. It also
requires the same native sleep frame, actual hardware3 response wake at the
publication deadline, and the original 39-admission route to `40000F7E`.
The original H16 load and `MOVS R0,3` then execute; the exact existing
store/code/register/flags/frame checks remain in force. No inverse historical
card projection is used. Each further admission requires strictly fresh
publication/status/IDLE/sleep observations and clocks, within the finite512
record bound. Full state keeps every row; trace events show only the latest.

The historical response73/9404 owner remains separate. Known pending-card
phases delegate to the pending-card category. Other unknown or missing source
shapes remain diagnostic. The already-published response77 checkpoint from
`test-sim-response77-irq-pre-read-20261104-071600` cannot reconstruct an observer
begin or acquire receipt credit by loading it.

The final immutable replay used
`research/checked-v47-published-sim-irq-20261104/source`, based on the checked
V46 source with nine declared V47 overlays and the previously checked trace
writer. Firmware SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The original instruction bytes and relocated native IRQ return sequence are
unchanged; the family-C `sub_27D5EC` discard supports their classification.

| Native checkpoint | CPU / device clock | Complete archive SHA256 |
| --- | --- | --- |
| Before response77 fence, `test-sim-publication77-pre-irq-20261104-080000` | 102363449 / 114182103, `40000F7E` | `0983993bbfd01deeb72f5abf18d56906e32cf1d6e55dea5846acdb9514a01c0a` |
| Native discard complete, `test-sim-published-irq-native-20261104-080300` | 102363451 / 114182105, `40000F82` | `94464e3f148c3dbce3b90500334d4f0912e63f0fa5b79ba210228007c67d2bd6` |

Both captures have `source_changes=[]`, no archive refusal, detached guard,
guest patch, history reconstruction or additional input. Fresh replay from
the genuine pending76 V46 archive recorded publications76 and77. Response77
was the existing SELECT6F42 status9F0F, published at device114182065. Its
before-card hash `ebed6740…` matches actual status26; its after-card hash
`9af24cf3…` matches the current controller. Old response73 and pending76 IRQ
owners remain at one discard each. Card/DMA77, IDLE3, FM1106, receive105 and
all guest memory remain unchanged during the new two-instruction discard.
The phone still shows its native startup image; SIM-present Home is unproved.

V47 adds only two fresh independent roots to exact older schemas. Current
archives require both complete histories and rebuild the actual callbacks.
Mid-publication and mid-opaque transitions are not resumable boundaries.
Saved discard receipts must retain their actual observer prefix; a detached
hash-only prefix view never changes current eligibility, clocks or requests.
Existing V45 powered-off receipts and all V46 authorities remain mandatory.

Validation: 57 observer/controller cases,49 published-fence cases,68 existing
quiescence cases,47 existing card cases and13 installed Machine/archive cases
passed with external firmware and genuine captures, zero skipped. These cover
callback failure, snapshot equivalence, explicit due/future phase rejection,
unchanged native execution, no-history refusal, missing/altered archive fields,
full current graph roundtrips and exact V45 power-off preservation. An initial
legacy-fixture invocation used a nonexistent external directory; its68 setup
errors were corrected and are not passes. A first installed harness expected
one run call to exhaust a native budget despite deadline yields; the corrected
bounded loop passed. The observer-only073000 development capture and its weak
source-compatibility assertion are superseded by the final declared-overlay
replay above; they are not final-schema acceptance evidence.

The complete five-file gate subsequently passed234 cases with zero skips in
163.24seconds on the same immutable source. A surplus test-file EOF blank line
was then removed; this changes no executable statement. The exact normalized
candidate is tree `0e75f3025ba16282ec8fabfd4d2d64f2728b984e`, based onf263521,
which also contains the checked cold-Home and original-tail routing changes.
An independent integration on that tree passes69 cases with zero skips in
515.21seconds: six cold-Home cases,33 original-tail routing cases,12 pending
IRQ Machine cases,13 publication Machine cases, four Trace cases and one
genuine V45 power-off/full-graph/frozen-run case. A separate three-case native
IMEI gate passes with zero skips in32.03seconds, preserving its actual
`*#06#` handlers, text/frame pixels, five audio epochs and complete graph.
Both source-change lists are empty. These counts overlap the component gates.

## Unchanged initialization continuation

The same immutable V47 source then executes30,000,000 more native admissions
without another model input or policy expansion. The clean normal archive is
`runs/test-sim-after-published-irq-20261104-080600/budget-boundary.ppst`, SHA256
`725b0c3300b7399bac14c55ea4ce7e35f8cf0d0ecdb7c2547081dc93592daec1`,
CPU132363451/device146345997, PC081A8654. Native SIM/DMA transactions total139;
all2625 legacy FM probes and six generic ID probes are complete. The separate
old response owner has one IRQ receipt, pending-card category three and new
published-response category six. The finite original receive provider has2469
deliberately virtual words; its DSP commands remain pending.

The source-change list is empty and there are no guard detachments, guest
patches, reconstructed histories, new contacts or added input scopes. The run
ends at its declared work budget, not a new unsupported behavior or Home.
One earlier periodic save at CPU105376304 refused an actually armed deadline
transition; it is preserved as a refusal, and later coherent saves succeed
normally. The frame is still the original startup image and native key count
is zero. This is native initialization progress, not SIM-present Home or
physical card/network acceptance. Continuation uses the whole normal archive.
