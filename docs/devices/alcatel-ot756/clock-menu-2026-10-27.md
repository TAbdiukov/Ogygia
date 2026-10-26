# Corrected-clock menu measurements, 27 October 2026

## Intermediate comparison before NOR busy-cycle work

Both ordered trials use immutable runtime `890cc12` plus the provisional
q16000 launch defaults. Their executing source fingerprint is
`94636e5bbea1e2971b7d33aae08266bceb15556677810476f416be388722fb16`.
Other emulator/tests were paused during measurement. These are single ordered
observations, not repeated-trial confidence or physical-clock calibration.

Menu264 is the published control kind (`0x0108`), distinct from generic root81
stored in the header's subtype byte. A transient `0x0FFF` control header with
that same root81 subtype can represent construction of the ordinary menu;
it does not by itself identify another application or prove completion.

The tool normally loads each matching captured profile and Home archive, runs
the same20-opportunity saved-profile warmup, then explicitly selects future
work scheduling. Both physical schedules press Select at tick0 and release at
tick2048; both actual releases match that offset exactly. Setup, warmup, saving
and hashing are outside the measured interval. Firmware remains external.

The legacy source is native302's interactive warm Home, SHA-256
`98cec7d37fe8267db25d9e3eb005713ef52fd33f3a4d68ce8c11e584ac36d644`.
The corrected source is the normally saved physical-Back Home, SHA-256
`ca79a0680b4c637d1dcdbae352e59386af2cf38999371a5a16c2d09e96c3d400`.
They have different native histories and absolute clocks. This is an identical
contact schedule across valid matching checkpoints, **not identical starting
CPU/RAM or cross-grid state equivalence**. No loaded clock grid is retimed.

| First observed native menu264 | Legacy opt-out, q1000 | Corrected grid, q16000 |
| --- | ---: | ---: |
| Ordinary epochs | 1264 | 176 |
| Raw board ticks | 40448 | 5632 |
| Guest counter seconds | 1.234375 | 0.171875 |
| Completed native instructions | 838373 | 2012363 |
| Separate post-run NOR-lane completions | 0 | 31 |
| Host wall seconds | 24.1134002 | 26.1548889 |
| Host process seconds | 23.203125 | 25.65625 |

Corrected virtual latency is shorter, but this intermediate configuration has
slightly worse host latency and executes more native work. It does not establish
a host speedup or completed default-adoption gate. Requested backend allowances
are not completed work; replaced whole-function HLE and post-run NOR assists
are excluded from the native completion meter.

Both endpoint checks pass original physical input routing, initializer and
publication witnesses, new native LCD writes and at least500 further ordinary
epochs. The legacy endpoint takes2176 epochs,69632 ticks,2.125 guest seconds,
1574210 completed instructions and37.3603506 wall/35.90625 process seconds.
The corrected endpoint takes688 epochs,22016 ticks,0.671875 guest seconds,
8065669 completed instructions plus135 NOR-lane completions and99.0071107
wall/94.3125 process seconds. These stability intervals retire different work;
their host times must not be presented as equivalent-work throughput.

Both inspected PNGs show the native Directory icon grid with the same selected
item; their displayed handset times differ with the source histories. Captures,
all archive blobs and source manifests remain ignored under
`clock-validation-20261027/`:

- `before-final-code-legacy-warm-fixed-001/report.json`, SHA-256
  `58bc469a4670acd1da408360d13a9a5fcf42a6dee9baa6d297fb70375599b308`.
- `after-final-code-corrected-q16000-warm-fixed-001/report.json`, SHA-256
  `6606406b8f855cf8d293d9d84daff9e276459608970fd4ae4994c379d695a326`.

The name `final-code` in these ignored directories was chosen before this
result; it is not a claim that later performance or lifecycle work was complete.
Native cold Home/menu/off, periodic Main feeds, camera application acceptance
and the final full regression remain separate gates.
