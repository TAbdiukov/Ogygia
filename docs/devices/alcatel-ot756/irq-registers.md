# Inherited interrupt registers

The native interrupt services preserve the application's R10 as an opaque
register. They do not use it as a task stack pointer. Stack ownership remains
derived from the native TCB, saved frames and actual service SP.

The supported external image is16MiB, SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

## Evidence and correction

**CONFIRMED — original binary:** the ARM IRQ save at raw`00C00064`
(runtime`00000064` after the native copy) saves
`{r0-r8,ip}`. The return at low `000002B8` restores those registers and LR/PC.
R9-R11 are outside that52-byte frame; offset`2C` is LR, not R10. The dispatcher,
Source1 body and the timestamp, power, sample, deadline and queued-timer helpers
leave R10 unchanged. The task frame and interrupt workspace are separate.

**CONFIRMED — passive native continuation:** native121 stops at the deadline
CONFIG halfword read, PC`00017698`, LR`0001765F`, SP`0003C2C8`, CPSR`00000033`.
GUI task`6000`, TCB`1BBC`, has stack base`34CF8`, while live R10 is zero.
Native122 normally reloads the unchanged121p4 checkpoint and reproduces the same
stop. Its bounded CPU observer sees R10=0 at IRQ entry, dispatch, Source1 entry
and the helper. All13 other recorded context predicates pass. The observer
neither reads MMIO nor changes CPU, RAM, work, device state or the original stop.

Twelve live R10-to-stack-base comparisons are removed across seven model-owned
services, including pending sample and immediate receipt validation. Original
instruction identity, state/mode, SP/LR, native frames, consumed operands,
TCB metadata, gate/mask, mapping lifetime and transaction ownership remain
checked. Stored `stack_base` fields still describe the actual native stack.
This corrects admission of an unused register; it changes no device value,
timing, policy tag, archive schema or adapter version.

The passive report is ignored
`artifacts/devices/alcatel-ot756/native-source1-highreg-122/highreg-probe.json`,
SHA256 `d530ea578942213716d0459b3666960d24802ace00e2b38588afe44fefddb6e7`.
Its original failed execution is preserved. The observed runtime/source/test
fingerprint before and after is
`d92dd122acb9932f40bd6fc91d0fed31f74285d1641322401d54c88a32136d4c`.

## Focused validation

Both selected runs use external `OT756_FIRMWARE` and
`.venv/Scripts/python.exe -m pytest -p no:faulthandler`, with explicit selectors
and `--junitxml=<report>.xml -q`. They pass60 checks with zero failures, errors
or skips, on unchanged executable/test fingerprint
`258ddef35e2d55516b863fa0f84a852afda9970d0869ad6bce8116d7867dffdc`:

| Report under ignored `artifacts/shared/ot756-port/` | Selection | Result |
| --- | --- | --- |
| `irq-r10-focused-20261023-047.json` | New18-case `test_ot756_irq_r10.py`; poll-yield foreign-boundary, image/frame-owner and powered-card fallback checks |33PASS|
| `irq-r10-siblings-focused-20261023-048.json` | New `test_ot756_irq_sibling_r10.py` |27PASS|

The new fixtures declare R10=0 or`DEADBEEF` and run original controlled
PUSH/status/helper/POLL/POP fragments. Replacement and resaved archives retain
the exact guest state and independent stack metadata; actual consumed-frame
corruption still rejects atomically. Source0 deadline collection and equal-work
native-versus-yield polling also preserve R10. These are controlled service
fragments, not original reset or outer ARM exception-return proofs.

The obsolete poll-yield negative for R10 is replaced with a consumed R4
corruption; two new positive cases cover R10 explicitly. Other retained
operand, mode, flag, LR, gate, width, foreign IRQ, lease, code and frame checks
remain in047. Report SHA256s are respectively
`e2b4f5307d65d401d20a5171d16cf54f7c0ab3af3ff6d975e4aee5a6eb8dd360`
and`f731f558bc7e97d6404464adfea0bf2c7a265a7f1717d4d263b47beccb82b930`.

## Native123: interrupt stop passed, new GUI output

**CONFIRMED — ordinary saved-reset continuation with HLE:** native123 normally
loads121p4 without resetting or changing presence, CPU, RAM or pending work.
It passes the former130066Q stop, then reaches136211Q/36942178 instruction
entries/5379 IRQ entries on the same unchanged tested tree. Card state remains
113 commands/14 read file IDs; NOR remains3246 completed operations with no
pending operation.

The immutable123p1 archive retains the exact former transaction: deadline
sequence599/source1-generation3453 commits low3/high0 at epoch130065 and
programs frame3456. Source1 generation3453 then retires status1/8000 at
epochs130065/130066, TCB`1BBC`, handler SP`3C2E8`. These device journals prove
the former helper path and service status retire; they do not capture the
outer architectural ARM return.

The firmware draws a new screen with wallpaper, date/time and Russian soft-key
labels. The captured logical GRAM PNG SHA256 is
`4d9871009ad787f3be6273e67e521ab69ae9f1c00b51e03ade5a191949c1b4bb`.
This is native GUI output beyond the camera animation. Its completed Home
state and interactive behavior are not yet established. The whole run is
**FAIL1**, with no finalization errors: a subsequent original ARM redraw store
at PC`00010E6C`, CPSR`80000013`, SP`00036A60` reaches the LCD's separate code
catalogue guard. LR`F821F81F` is transfer data at this multiple-register store,
not a valid caller to invent. No PC or guest register is repaired.

The ignored manifest `native-sim-resume-123/run-manifest.json` has SHA256
`c827703f52159d90f915b54612526ede0cc3b76240f514c3fb59b37c2ff1b294`.
Latest safe123p6 archive is
`ba0706f16794b86bd89e238eb2199201f7519b42c28d016cc811ce88a42f2227`,
sidecar`8f01ae5bc09cb3205dd29aa67a1775472f3a8e3c7670dd83566aa82fe9c9dcbb`.
Reproduce the original123 continuation with the reviewed ignored runner,
SHA256`f99677e6a506e40eaea0c8e74217021f20f159caa462cfb3ba10836b1131414f`:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/sim-production-candidate-2026-10-23/run_native_sim_resume_123.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-sim-resume-121/progress-0004.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-sim-resume-121/progress-0004.json --output artifacts/devices/alcatel-ot756/native-sim-reproduction-new --max-quanta 20000 --progress-every 1000 --lcd-capture --trace bootstrap,assertion,cpu,external_link,sim,card_channel
```

This evidence corrects the interrupt checks; it does not establish completed Home,
physical input, a fresh-storage boot or a full regression result. See
[nested Source1 frames](source1-nesting.md) and [SIM progress](sim-card.md).
Full repository regression remains deferred by the user.
