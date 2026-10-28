# OT-756 nested periodic interrupt frames

## Native evidence

**CONFIRMED — native saved-reset continuation with HLE.** Run118 reaches
source1's original halfword status read at `00016E3A`, address `06004010`,
SP `0003C27C`, LR `00000214`, Thumb/SVC CPSR `60000033`. It has already
processed94 SIM commands and read13 card files. Its LCD contains the
camera-themed beginning of the native boot animation. Home was unverified in
run118; later [Home acceptance](home-acceptance.md) has its own recorded scope.

Passive119 normally loads the exact118p74 archive and reproduces the original
stop at106738Q/23633719 instruction entries/3897 IRQ entries. It observes
native interrupt depth2. Source1's original16-byte PUSH contains
`2D35,1,06002800,214`; the immediate ARM exception frame occupies
`[3C28C,3C2C0)`, with saved CPSR33, return PC `03B44DC6` and LR `03B45231`.
The periodic interrupt preempts the original bank21 callback. Root TCB `1B7C`
and task frame `03154A8C` are separate from that immediate exception frame.

The passive probe changes no CPU, banked state, work, clock, controller, RAM or
guest transaction. It preserves the original Trap. Its ignored report is
`artifacts/devices/alcatel-ot756/native-source1-entry-119/source1-frame-probe.json`,
SHA256 `5f4c945e8fd919c28840d0a7e834454350f38f00f5e08f166a2dd23c334ebfe4`.
The supported external image is16MiB, SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

## Compatibility boundary

The fixed nonnested SP is insufficient to describe a native periodic interrupt.
The extension uses the original PUSH, immediate exception frame, root task
frame and bounded IRQ workspace to establish an owner. Helper stack addresses
are offsets from that owner. A new SP observed during a run is not by itself
permission to serve a request.

The periodic1024 raw-tick interval, setup-pair arming, coalescing and delayed
status acknowledgment remain **virtual policy**. Extending frame ownership
does not establish a physical clock rate, change timer completion, call guest
handlers or replace native housekeeping. Retired evidence cannot authorize a
new active frame. Canonical nonnested states retain their original field sets.

`frame_clock.py` now owns the bounded stack translation. A nested active owner
adds only `irq_depth` and the immutable52-byte `irq_frame`; retired clock rows
add only `irq_depth`. Native PUSH words, immediate return CPSR/PC, copied code,
root TCB/frame, mapping lifetime and transaction ownership are checked
independently. A captured owner can survive a deeper interrupt; serving its
FIRST/POLL or helper request still requires its own current depth and context.

`frame_snapshot.py`, `frame_power.py`, `source1_sample.py`, `deadline_timer.py`
and `queued_timer.py` derive their addresses from that owner. Their existing
SP fields retain the actual stack address; nested records keep independent
depth provenance after the clock journal ages out. A small model-owned scalar
helper shares those checks. Source0 also accepts the same nested Source1
deadline-program subtype when selecting a real expiry; its own frame contract
is unchanged.

The six Source1-family policy tags change together. State adapter version2 is retained;
the previous25 unavailable/14 available complete identities remain in order,
with one complete previous core appended, giving26/15. Old identities reject
new nested clock, sibling or selected-deadline geometry before memory mapping.
No policy cross-products, synthesized frames, load-time epochs or IRQs are
introduced.

The polling optimization predates the SIM controller's instruction fences.
It now falls back to native execution once the card bank/wire has been used.
Only a typed, pristine, unpowered provider can use the shortcut. Its saved
`last_entry` remains its own actual instruction count; tests preserve that
watermark relative to the corresponding machine and compare all other board
state. No completed-instruction count is manufactured. This conservative
fallback has no measured frame-rate claim.

## Focused validation

All277 selected current checks pass across the first runs and failed-case
reruns. This is not a fresh277-case run or a full repository regression.
External `OT756_FIRMWARE` is configured; there are no skips or errors.
Reports under ignored `artifacts/shared/ot756-port/` retain exact command
arrays, environment, source hashes, XML/log hashes and original failures:

| Report stem | First result | Affected-only `-r2` result |
| --- | --- | --- |
| `source1-clock-focused-20261023-041` | 95PASS/57FAIL | 57PASS |
| `source1-siblings-focused-20261023-042` | 27PASS/8FAIL | 8PASS |
| `source1-state-focused-20261023-043` | 18PASS/17FAIL | 17PASS |
| `source1-historical-focused-20261023-044` | 43PASS/12FAIL | 12PASS |

041 selects `test_ot756_source1_nested.py`, `test_ot756_frame_clock.py` and
`test_ot756_frame_poll_yield.py`.042 selects27 new sibling cases and eight
existing native helper cases.043 selects all35 cases in
`test_ot756_source1_nested_state.py`.044 selects42 historical identity checks
and13 representative old archive continuations. Each uses
`.venv/Scripts/python.exe -m pytest -p no:faulthandler`, the explicit selectors
recorded in its report, `--junitxml=<report-stem>.xml -q`.

The94 initial failures divide into38 controlled entry-mask prerequisites,
50 current archives misclassified by the stable-ACK schema check, and six
obsolete mailbox fixtures. The entry helper now declares the dispatcher's
in-service source1 mask before its original PUSH, without changing the cause.
The loader recognizes exactly queuedv3/v4's unchanged ACK scalar after complete
identity matching. The mailbox fixtures now distinguish general DSP demand
storage from the immutable setup pair; their three malformed-pair cases use
real CONTROL/GATE value/type corruption instead of a removed mailbox receipt.
The three parameter-name changes are recorded explicitly in the audit.

Five existing negative archive checks are repeated after that classifier
repair in `source1-rejection-focused-20261023-045`: **5PASS**. They verify
unretired/post-LDRH state, ended IRQ ownership, another task and a disabled
profile still reject. These are repeated identities, not five new cases.

Every individual run keeps global and scoped hashes unchanged. Initial runs
validate fingerprint
`621d2d4b280a8d5b36c95615b4e5fd8535d706f25b7852dda5ba99c4dc8aabb4`;
the repair reruns and045 validate
`3a7b1cb535427cb03120cea8a556180d8143ff5b9b121890572e1cf4310f0c4f`.
The aggregate audit is ignored
`hle-investigation/source1-nested-2026-10-23/family-focused-validation-audit.json`
under the model artifact root, SHA256
`8009d7c69e7f73ea63ad278f025dad4a57a5d036995f1a2e1bca6422e3587547`.
The separate045 report SHA256 is
`7b4ddc1216d38481f872e24c07a0213b51971236e72fc93ba46f74c967890a49`.
The loaded shared native DLL remains
`09c9072133c811880cf77b8239d917430fff618e5a6c260a507b39978faf8b38`.

## Native120: the former stop passes

**CONFIRMED — ordinary saved-reset continuation with HLE.** Normal118p74 load
preserves the original CPU/work, completed NOR and inserted card. No reset,
presence change, guest frame, flag, message or callback is supplied. The exact
previously blocked generation2724 at SP `3C27C`, depth2, returns status1 at
epoch106737 and retires status8000 at epoch106738. The bounded observer copies
the actual clock retirement row after the ordinary run. This proves the device
status transaction; it does not capture the outer architectural IRQ return.

All20000 requested continuation opportunities run without a Trap. The whole
result is **BUDGET_EXHAUSTED2**,125992Q/32266276 instruction entries/5059 IRQ
entries, with no finalization errors. CPU/device time and requested work remain
distinct from the315.94 host seconds, which include captures and concurrent
focused checks and are not an FPS measurement.

The card now records113 commands,149 transmitted bursts,1703 retired byte
events and14 read file IDs, including five SMS and five phonebook record reads.
No card byte or transaction remains pending. Native NOR completion rises from1
in118p74 to3246, with no unfinished operation at the final boundary. The LCD
still contains the camera-themed animation frame, SHA256
`f0f8a63587241268f947f9872833effda21a1e68cc22417a92019e1e9871d02f`.
Home is **NOT_REACHED**; this budget result is not a completed boot pass.

The ignored run manifest
`native-sim-resume-120/run-manifest.json` under the model artifact root has
SHA256 `994483c5d0dd1a62315fd3539fdcf24845631836617ad2f5b6a299eafe04c63a`.
Its before/after fingerprint is the unchanged repair tree `3a7b1cb5…` above.
Latest safe120p20 archive SHA256 is
`fca051743e440f55dae6d44bd5e9a09e8a93b8939d5b43b03cb0c324453523bb`,
sidecar `f8353a3053d660fec5709080c58682addf627fc6f9c08d5cff2448cf18299fcc`.

Reproduce the original continuation using the reviewed local investigation
runner, SHA256 `01034eb3199ecdd1b83c627ddc08f741c2597b137dc4744c289538f7dc0c1a03`:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/sim-production-candidate-2026-10-23/run_native_sim_resume_120.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-sim-resume-118/progress-0074.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-sim-resume-118/progress-0074.json --output artifacts/devices/alcatel-ot756/native-sim-reproduction-new --max-quanta 20000 --progress-every 1000 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel
```

The source archive, sidecar, original observers and base runner are pinned.
These ignored inputs are not packaged dependencies. The public
[launch and independent NOR-only validation procedure](sim-card.md#reproduction-and-remaining-acceptance)
remain separate. Native settings durability was unverified in run120; later
[language persistence](settings-evidence.md) establishes its native retirement
and independent NOR-only cold-readback route. Full repository regression was
deferred for this batch.

Later native121 exposes a separate inherited-register assumption in the
deadline helper. The [R10 correction](irq-registers.md) records the passive
native replay and preserves stack ownership independently of that unused
application register; it changes no frame geometry or policy/schema version.
