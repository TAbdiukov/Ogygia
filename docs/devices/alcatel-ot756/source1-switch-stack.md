# IRQ stack ownership during native context switching

## Observed cold-boot stop

**CONFIRMED — native NOR-only cold attempt187R4 and saved continuation230:**
the original Source1 interrupt arrives at Thumb `03B80F1A`. The scheduler has
stored the new current TCB at `2D30`, but has not switched SP. Native scheduler
inhibit byte `2D34` is1; the modeled IRQ gate depth is0. Interrupts are allowed
while native dispatch remains inhibited. Source1's original FIRST status read at `16E3A`
is rejected by the model because it assumes the current TCB owns the stack.

| Actual captured value | Meaning |
| --- | --- |
| Current TCB `23BC` | New task; saved R0 also contains `23BC` |
| Saved R1 `227C`, R2 `0` | Original old-task operand before `ADDS R2,R1` |
| Old stack `[03150D38,031524A8)` | TCB227C base/size1770 hex; contains the root frame |
| Root frame `[03152414,03152448)` | All52 bytes fit the old task's allocation |
| New stack `[03158138,03158A98)` | TCB23BC base/size960 hex; does not contain that frame |
| Saved CPSR `20000033`, SVC LR `03B81297` | Native Thumb/SVC context; caller words independently agree |

The first capture records the exact original failure and preserves CPU/work.
Continuation230R2 additionally reads the actual old/new TCB records and caller
words. Its `capture.json` SHA256 is
`a152870b984645b84df8ada8e7450a87c27a637c57da137eb9569bfb8dec31af`
under the ignored model-owned `native-source1-cold-stack-probe-230-r2` run.
These replays investigate the failed187R4 lineage; neither is independent cold
persistence acceptance.

## Original instruction contract

**CONFIRMED — binary instructions:** `B80E4A` calls `B806FC`, which increments
the scheduler-inhibit byte. The following `C00974` bridge reaches copied ARM
`360`, releasing the counted hardware gate through `LDRH` at374. Original
`B80F12` then stores the new current TCB before calling `B69FC0`. That bridge
enters ARM, pushes the old callee frame, saves its SP at `B69FC8`, then changes
SP at `B69FCC`. `B8072C` later decrements the scheduler-inhibit byte.

The original IRQ entry `[00000040,00000080)` saves a52-byte root frame: CPSR at+0,
R0/R1/R2 at+4/+8/+C, SVC LR at+2C and interrupted PC at+30. This allows the
old task operand to be recovered from the real interrupted instructions and
saved registers. The current task pointer and interrupted stack owner are
distinct during this bounded transition; changing the guest TCB or delaying
its interrupt would alter native execution.

## Model contract

The correction retains the ordinary current-stack fast path.
An outside-current frame needs positive native scheduler inhibition, exact
original context-switch code/state/register relationships, distinct valid
old/new TCBs, and a complete frame within the old task's actual allocation.
After the native SP switch, ordinary new-stack validation applies. Unrelated
PCs, invalid extents, altered code and missing ownership remain diagnostic.
The native IRQ entry, handler, gate and exception return still execute.

The current/published TCB stays in the owner record; the interrupted stack
bounds can belong to the old task. Active archive validation repeats the same
proof from the unchanged root frame. Retired scalar history does not reopen
expired frames. Bootstrap history retains its exact base/size and a valid
current pool TCB; it no longer conflates that pointer with the old bootstrap
stack owner. The active bootstrap case still needs its independently checked
original constructor and copied size literal. No saved fields, state-policy
identity, IRQ timing, guest register, task record or stack byte are changed.

## Focused validation

Focused097 records206 PASS/4 FAIL/0 ERROR/0 SKIP on unchanged fingerprint
`815b4994132577b38ffd357bfb9b7d52343cc300be28be8dd58fc7785a90b366`.
The four failures occur after successful passive load, full-state equality and
resave: the test's class-level CPU-run sentinel is retained by a constructed
execution delegate and then incorrectly rejects the intended continuation.
The fixture repair keeps the sentinel active through load/equality/resave,
then forwards the exact original CPU method. Production code is unchanged.
Focused098 reruns only those four cases:4 PASS/0 FAIL/0 ERROR/0 SKIP, unchanged
final fingerprint `cad8b926d728e0435e99829bb70b3996e2d76c8d72c58560795e0705160257d4`.
The earlier failure remains retained; this is210 distinct selected passes
across the initial run and affected-only repair, not a fresh210-case run.

The38 new cases execute13 original pre-switch instruction boundaries, two
bootstrap transitions, four active archive replacements,15 atomic ownership
negatives, three retired-history negatives and the normal fast path. Native
exception entry/status/ACK/POP/architectural return and the remaining original
SP swap execute. Task contexts and scheduler inhibition are declared fixture
prerequisites; application housekeeping uses an explicitly declared return
boundary. This is controlled instruction/archive coverage, not a cold boot.
The172 retained cases cover frame clock, nested Source1/state and Source0.

Exact commands (external `OT756_FIRMWARE` configured; no skips):

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_source1_switch_stack.py tests/test_ot756_frame_clock.py tests/test_ot756_source1_nested.py tests/test_ot756_source1_nested_state.py tests/test_ot756_source0_nested.py --junitxml=artifacts/shared/ot756-port/focused-097-source1-switch-stack.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_source1_switch_stack.py::test_active_native_transition_roundtrip_preserves_context_and_resumes_original_code --junitxml=artifacts/shared/ot756-port/focused-098-source1-switch-archive.xml -q
```

Closed reports are under `artifacts/shared/ot756-port/`:097 SHA256
`f8a34bff4c1dfec98693ace9c91c32c3963d011bef7f241a8f27f00a97361ad8`;
098 `5e72f0c975c78d82b15ce5dab6247311012646d2db6a34123dc1659f94a0b50a`.
Final `frame_clock.py` SHA256:
`770e0fabcc66a7128ee6cffffb29106032b969c21fc0bb5b1090b3b97ffaef20`;
new test module SHA256:
`c44f0d06261ecca0e53d85aaa53b7c48af3649f71f37cea11eac6e16a4e2ef28`.

Supported external image SHA256:
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The failed runtime/test fingerprint is
`aa12960690917d04b2835ac53a449c96d7da66cb2b64b533d93ec51b64769b48`.
Physical clock calibration remains unknown. The requested full repository
result is tracked in [validation closure](validation-2026-10-24.md).

## Independent cold continuation after the correction

**CONFIRMED — native reset187R5:** the separate constructor starts from the
original image, completed225 NOR and pristine test SIM only. It passes the
former23909 stop, executes original language getters before any matching
setter and completes normal Home with10000 further coherent opportunities.
It stops0 atQ130828/35,067,038 instruction entries/5217 IRQs, with no errors.
No saved RAM or CPU is adopted. The fixed runtime/test fingerprint is
`cad8b926d728e0435e99829bb70b3996e2d76c8d72c58560795e0705160257d4`;
[settings persistence](settings-evidence.md) records the original NOR identity,
full archive audit, independent proof and actual English native LCD. This
validates the corrected interval in a cold run without extending the claim
to physical IRQ wiring or clock calibration.
