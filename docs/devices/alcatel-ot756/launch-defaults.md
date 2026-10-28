# OT-756 ordinary launch defaults

The supported original image is recognized automatically. Ordinary launch
uses the reset-to-Home startup inputs established by native144, with the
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
property/mailbox/external-port inputs and full battery. The historical
pre-clock-update runtime profile SHA-256 is `9b266d6bbf2b24ac005a639b7525b888a2d060183888d57cd97de5d8532988d1`.
The preceding Home profile retains its historical hash
`1dd10c20b9323c720d5ba0acbc662aa107f829994c1c76bb1c6f5192c949c7c2`.
Those hashes describe historical profiles. Fresh runtime launch selects
`counter32768` with `instruction-budget` device epochs, a 2000-instruction
work allowance and four raw ticks per completed device epoch. The canonical
runtime profile SHA-256 is
`991f56973c1bae6089cf064f2b4484cf1568f822178968dd1fbcfde6c50325a0`.
Internal HLE/IRQ
yields do not each charge a whole device epoch. Exact integer/rational joins
connect the original counter and native frame/timer units. This is virtual
policy, not physical MHz or real-time pacing.
See [Home acceptance](home-acceptance.md) and [battery](battery.md) for the
underlying evidence and physical limits.

`--config` is optional. Partial JSON overrides the runtime defaults; explicit
false/null values remain explicit. A supplied `--quantum` overrides the JSON.
`--legacy-clock` explicitly selects `legacy1024`, `legacy-yields`, 32 raw ticks
and the old 1000-instruction default, overriding all four JSON fields; an explicit
`--quantum` still wins. For example:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --legacy-clock
```

A JSON profile can also explicitly select all four clock/work settings.
Omitted runtime fields use the runtime defaults. Old archive profile hashes
remain exact through `OT756Profile()` and `load_profile()`; ordinary loading
requires matching captured settings, for example the legacy opt-out plus any
other original overrides. Loading never reinterprets active legacy timers
under the corrected grid. Unsupported inputs continue to stop diagnostically
rather than acquiring generic ready bits.

The diagnostic `OT756Profile()` constructor and `load_profile()` retain their
minimal defaults. The named milestone validator explicitly selects
those diagnostic defaults, including the no-contact cold-off recipe; it still
requires a finite budget for its native collector. Saved profile identities,
state schemas and machine reset semantics are unchanged.

The finer step honors short declared device deadlines more closely. For
example, the virtual NOR program delay is three raw ticks; a 32-tick epoch can
round completion up much further than a four-tick epoch. Both the previous
16000/32 candidate and 2000/4 retain 500 work units per raw tick and the same
counter/frame grid. In a diagnostic from the same normal Home checkpoint with
the same 2048-tick Select input, 2000/4 permits actual native stop and destroy
returns 0 before the image/view is released; 16000/32 times out and retains the
old context. Every device's positive-epoch completion shares this finer
granularity, so the result does not isolate NOR as the sole cause. The runs
perform different amounts of native work and do not establish a host-speed win.
Ignored evidence is `clock-validation-20261027/native-stop-granularity-comparison.json`,
SHA-256 `03038fd85151740cd676868a1851fdb3c50d3ae8f52abb7d18a89622a2ea5296`.
The [recorded clock validation](clock-lifecycle-2026-10-27.md) keeps three stages
separate: power-on to visible Home, saved Home to menu, and Menu to shutdown
using actual physical End contact handling. Fresh009 records 4,473 safe Home
observer samples, below that run's 8,001-sample stability requirement. The stages
do not establish an uninterrupted cold cycle on later revisions or a second
complete Home acceptance. [Photo](camera.md) and [Video](video-camera.md) have
separate saved-route capture, discard, exit and settled-reopen evidence. Their
results do not extend the clock runs. See [compatibility status](OT756_STATUS.md)
for validation gaps across these routes.

<a id="validation-scope"></a>

## Recorded default-adoption validation

The results below describe the recorded source/profile identities. They are
historical validation evidence, not an automatic pass for later revisions.

The final default-adoption selection passes 146 checks in 15.59 seconds with
all three external images and native/clock helpers configured, without failures
or skips. It includes profile/CLI precedence, execution epochs and shared image
selection. Its report is `default-adoption-focused-20261028-001.xml` under the
shared artifact directory; it overlaps the earlier selections below.

The recorded profile, explicit legacy opt-out, JSON/command-line
precedence, headless/windowed construction, instruction-budget epochs and
shared-launcher forwarding pass 109 focused checks without failures or skips
in 15.57 seconds. All three external firmware paths and the native/clock
backends are configured. These are focused construction and controlled
execution checks, not a new native boot or a full regression. Their ignored
result is `artifacts/shared/ot756-port/default-docs-review-focused-20261027-001.xml`.
The earlier 87-case defaults selection overlaps these cases and is not added
to this count.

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
Full regression was deferred at that recorded 2026-10-24 checkpoint. The
recorded batches do not supply a completed configured full regression.
Reports are ignored under `artifacts/shared/ot756-port/` and
`artifacts/devices/alcatel-ot756/`; no supplied firmware is bundled.
