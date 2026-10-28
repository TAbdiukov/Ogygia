# OT-756 native Home acceptance

This records the native144 acceptance run under its captured legacy clock and
profile. For ordinary launch use [launch defaults](launch-defaults.md); the
corrected clock has [separate staged evidence](clock-lifecycle-2026-10-27.md).
The counts, hashes and observations below describe native144, rather than every
later source revision or runtime profile.

**M4 PASS under the selected virtual board policies.** Native144 starts at
the original reset vector with original NOR baseline and a pristine inserted
test SIM. It loads no save state, prior NOR or durable card data. Original
startup, the normal Home initializer and its actual caller return execute,
followed by new LCD pixels and visible Home. The phone then continues10000
ordinary opportunities with coherent Home ownership before the diagnostic
host stop. This is separate from the resumed140/142 Home lineage.

## Original execution and display joins

**CONFIRMED — uninterrupted native reset with virtual services:**

| Boundary | Observed result |
| --- | --- |
| Constructor | PC0/CPSR`D3`, zero work, original8MiB NOR baseline, no saved deltas or source archive |
| Startup | Original reset/scatterload/kernel and native startup-contact admission/release |
| Home entry | `03D91C30`, Q126071, SP`36BC0`, LR`03DF4351` |
| Normal path | Original `D91C48`, `D91C6E`, `D91C78` and `D91C88`; no alternate error path |
| Actual return | Native caller `03DF4350`, Q129177; saved SP/R4 restored; R0 is not interpreted as a success Boolean |
| Committed owner | Active roots[1,2], current/root2, header`1c000b1c`, context`032AD158`, view`032C70CC` |
| Later display | Native GRAM writes81920→135168; all20480 cells known, complete validated samples; camera image replaced by Home |
| Final boundary | Q139178,139186000 requested instructions,36493302 instruction entries,5482 IRQ entries,4453696 raw board ticks |

Both the live final capture and an independent conversion of saved native GRAM
show the park/walkway wallpaper, date/time, status icons and original softkeys.
Their PNG SHA-256 is
`cafa41b6e456faba45307c3ceffb3c21b78923d1331a2954724e6cf55c6658cf`.
The image is produced by original instructions and LCD traffic. Logical GRAM
orientation/channel mapping remains **virtual policy**; physical panel wiring
and clock calibration remain **UNKNOWN**.

Native card work completes113 commands and reads14 file IDs. Retained evidence
includes ATR completion and eight complete architectural IRQ8 returns. NOR has
238 completed operations and no pending transaction at the final boundary.
This is test-card initialization, not cellular registration or native settings
durability. Host audio, AT and direct typing were outside this run. Their
implemented behavior and evidence are documented separately in [sound](sound.md),
[UART/AT](uart.md) and [direct typing](direct-typing.md).

## Run identity and scope

The supported external image is16777216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Executable/test fingerprint is
`2d19f3d898775be11569488c6eb450d4100c992c31606b27a39f5646b7a5a9c2`;
actual native helper SHA-256 is
`09c9072133c811880cf77b8239d917430fff618e5a6c260a507b39978faf8b38`.
Source, tool and backend identities remain unchanged during execution. The
manifest records the actual dirty tree, including preserved unrelated work.

Whole-run status is **STOPPED0**, result
`observed_normal_home_init_plus10000_host_stop`, with no firmware trap or
finalization error. The separately reviewed native/display joins satisfy M4;
the host stop does not imply later menus, gameplay, settings persistence or a
full regression pass. No guest register, callback, readiness flag, message or
device time is supplied by the observer. Expensive GUI checks start only after
the observed normal return. This run supplies no full regression result.

Ignored evidence under `artifacts/devices/alcatel-ot756/`:

| Evidence | SHA-256 |
| --- | --- |
| `fresh-native-home-144/run-manifest.json` | `636ac374b55d98e06834cf48ebb77c0e32dad60786746b82a81d863a85ae4598` |
| `fresh-native-home-144/progress-0014.ppst` | `a4dbbd6ad757ea3ea9e20b2e6192e27556a923ba6c118e2bf9e41ff2616bd61b` |
| `fresh-native-home-144/progress-0014.json` | `17aa96cc7a0c7e5dc831dd15e376cb954902c8d8c97b8d7bba775d365d9fec81` |
| `hle-investigation/fresh144-independent-audit-2026-10-23/final-home-acceptance-audit.json` | `136d45ee48b0e594ce5af3f022bf4449ee41e4348b8a9f1b3fb1ea55bcadbf4c` |

The independent audit verifies all39 final archive blobs, CPU/sidecar/summary
and saved-work equality, fresh-constructor provenance, original code pins and
the actual Home capture. The healthy final checkpoint retains the inserted
SIM, CPU, RAM, NOR and pending-device state for later normal continuation.

<a id="reproducing-display-progress"></a>

## Capturing display progress

For an ordinary capture with model-owned launch defaults:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --sim --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/home-cold --max-quanta 160000 --lcd-capture
```

To retain the earlier investigation's legacy clock instead, use its explicit
profile and `--legacy-clock` together:

Use the explicit JSON profile in the [SIM reproduction guide](sim-card.md),
including its virtual periodic clock, startup contact, service inputs and
full battery. These are declared virtual inputs, not recovered factory values.
Supply the supported image through `OT756_FIRMWARE` and choose a new output:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-sim.json --legacy-clock --sim --fresh-nvram --output artifacts/devices/alcatel-ot756/home-legacy --max-quanta 160000 --lcd-capture --trace bootstrap,assertion,cpu
```

These launcher commands capture display progress; neither recreates native144's
exact source/backend identity, installs its temporary observer or automatically
classifies M4. A budget exit 2
remains **BUDGET_EXHAUSTED**, even when its final capture shows Home. The
milestone tool's `cold-home` automatic classifier remains unimplemented.
Keep that tooling gap distinct from the native144 acceptance evidence.
