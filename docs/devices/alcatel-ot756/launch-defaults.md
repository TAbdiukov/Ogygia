# OT-756 ordinary launch defaults

The supported original image is recognized automatically. Ordinary launch
uses native144's reset-to-Home startup inputs with the
[corrected synthetic equipment identity](equipment-identity.md); no separate
JSON profile is needed. The identity change has controlled native-consumer
validation, not another complete Home run. The supported image remains external.

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim
```

The first command starts without a SIM. `--sim` inserts the local test card
before reset. It does not supply cellular service. A loaded save state retains
its captured card presence and pending protocol work. Explicit
`--machine alcatel-ot756` remains available.

The detector uses the existing complete 16 MiB SHA-256 and all eight vector
instructions/targets. A matching filename, size or vector table alone is
insufficient. Known foreign model selection and ambiguous positive matches
fail; nonmatching images retain the existing LG fallback.

The window runs until it closes or the guest stops. Headless launch defaults
to 10000 opportunities; `--max-quanta N` selects a finite budget, while 0 runs
until a native stop or host interruption. A finite exhausted budget retains
exit 2. Host budget changes do not change CPU instructions, timer ratios or
device completion protocols. Reset/load restarts the selected window budget.

For a longer headless capture:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --headless --fresh-nvram --max-quanta 160000 --lcd-capture --output artifacts/devices/alcatel-ot756/home-cold
```

This is a capture command, not an automatic Home classifier. A budget exit 2
remains BUDGET_EXHAUSTED even if Home is visible.

## Model-owned virtual inputs

`load_runtime_profile` supplies the Home-tested reset/remap and memory HLE,
startup contact/latch and native admission release, periodic clock, essential
property/mailbox/external-port inputs and full battery. Their canonical profile
SHA-256 is `9b266d6bbf2b24ac005a639b7525b888a2d060183888d57cd97de5d8532988d1`.
The preceding Home profile retains its historical hash
`1dd10c20b9323c720d5ba0acbc662aa107f829994c1c76bb1c6f5192c949c7c2`.
The 32 raw ticks per opportunity are virtual timing policy, not physical MHz.
See [Home acceptance](home-acceptance.md) and [battery](battery.md) for the
underlying evidence and physical limits.

`--config` is optional. Partial JSON overrides the runtime defaults; explicit
false/null values remain explicit. A supplied `--quantum` overrides the JSON.
Complete older profiles remain exact. Unsupported inputs continue to stop
diagnostically rather than acquiring generic ready bits.

The diagnostic `OT756Profile()` constructor and `load_profile()` retain their
previous minimal defaults. The named milestone validator explicitly selects
those diagnostic defaults, including the no-contact cold-off recipe; it still
requires a finite budget for its native collector. Saved profile identities,
state schemas and machine reset semantics are unchanged.

## Validation scope

`cli-defaults-focused-20261024-059` records 85 PASS / 1 FAIL / 0 ERROR / 0 SKIP across 86
risk-selected cases. The failure was a missing slot number in the new host
mock; its assertions were preserved. After adding that mock field,
`cli-defaults-repair-20261024-059-r2` passes all 26 affected host cases without
failures/errors/skips. Production code is unchanged between those two checks.
The 53 new cases cover runtime inputs and host scheduling; real-image routing,
existing model rejection, diagnostic recipes and representative state/SIM
contracts are separately selected.

The unconfigured public launcher then auto-selects OT-756 and executes original
reset/scatterload to KERNEL_ENTRY in both `auto-kernel-155-no-sim` and
`auto-kernel-155-sim`, each STOPPED, exit 0. This verifies the public route and card
selection, not another full boot, card initialization or playable game run.
Full regression is deferred for the next three milestones at the user's
2026-10-24 request. Reports are ignored under `artifacts/shared/ot756-port/`
and `artifacts/devices/alcatel-ot756/`; no supplied firmware is bundled.
