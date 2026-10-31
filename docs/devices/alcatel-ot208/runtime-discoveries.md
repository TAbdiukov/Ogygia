# OT-208 runtime evidence

## Input and evidence policy

Input identity and task gates are in [the backlog](backlog.md). The original
firmware and decompiler C remain external. Runtime and binary evidence outrank
decompiler types and control flow. Unknown external calls and essential MMIO
stop diagnostically. No original-firmware frame or key event is accepted yet.

Every entry records the prior hypothesis, observation, confidence,
implementation, validation and unresolved limits. Disproved hypotheses remain
in this log.

## First strict execution — 2026-11-01

- CONFIRMED: image bytes at offset zero decode little-endian ARM `B 0xB4`;
  repeated vector-slot `LDR pc,[pc,#0x18]` instructions reference coherent
  little-endian words. Big-endian decoding gives conditional multi-register
  transfers without a coherent reset initialization path.
- CONFIRMED: offset `0x1A4` and other boot sites use ARM BLX immediate; targets
  including `0x080E58EC` decode coherent Thumb. ARMv4T alone is insufficient.
  Exact core/revision remains UNKNOWN. ARM926 is EMULATOR POLICY, configurable.
- STRONG INFERENCE: file offset zero has a reset-visible low window and a
  runtime mapping at `0x08000000`. Absolute pointer `0x08000174`, Thumb callback
  `0x080E5929`, and distant LCD/keypad functions agree on that high mapping.
  Physical remapping remains a separate hardware hypothesis.
- CONFIRMED runtime: real image executes PC `0 -> 0xB4 -> 0xCC`, establishes
  SVC/interrupt-mask bits itself, then reads **32 bits** at `0x80010040`.
  Strict mode stops there with registers, block history and access width.
- Prior hypothesis: the older phones' ARM7 backend might be reusable unchanged.
  Disproved by BLX-immediate instructions. No LG/OT715/OT756 services are used.
- Validation: compileall succeeded; external run `first-strict` stops at
  PC `0xCC`, not a completed boot. Backend tests cover BLX/return, complete banked
  contexts, executable guest RAM and byte/halfword/word MMIO in both transports.
- Regression: `tests/test_ot208_backend.py`, `tests/test_ot208_machine.py`.

## Static leads awaiting native arrival

These are not runtime acceptance claims. Raw LCD code has byte command/data
ports `0x90009000/0x90009100`, halfword status/start registers, and word layer
descriptors. Initialization/flush code agrees on 128x128 geometry; RGB565 is
STRONG INFERENCE from native color conversion and halfword stores. Firmware
must create its own buffers and descriptors. Keypad code reads active-low
halfwords at `0x80110004/08/0C`; phone labels remain UNKNOWN.

Disproved decompiler hypotheses: C folds prior keypad state to `0x2662`, but
raw `0x081D49BA/0x081D49EC` load the previous RAM snapshot. C marks
`sub_1D2620` nonreturning, but raw code returns at `0x081D2638`.
