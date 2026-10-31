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

## Native reset remap — 2026-11-01

- CONFIRMED runtime: 32-bit reset-controller read returns the explicit virtual
  reset state 0; firmware writes 32-bit `0x44004404` to `0x80010000/08`, then
  halfword 2 to `0x80010040`. It copies `0x40`, then `0x174` reset-visible bytes
  to the high staging window and writes halfword 3 to the control register.
- EMULATOR POLICY / STRONG INFERENCE: control 2 exposes writable high staging;
  control 3 exposes low RAM and restores high executable image storage. Physical
  wiring and capacities remain UNKNOWN. Memory outside observed initial code
  starts poisoned; no later scatterload/BSS/task state is preinstalled.
- CONFIRMED: original guest instructions produce all `0x174` bytes before the
  mapping transition, checked by `native_reset_window_copy`. PC then reaches
  `0x08000174` and stops at `0x0800017C` writing **32-bit** `0x1971` to
  `0x80040008`. This is the next blocker, not a complete boot.
- Disproved static derivation: the first controller writes were initially read
  as `0x1971`; runtime and correct literal PC arithmetic prove `0x44004404`.
- Backend finding: changing executable mappings inside a memory write callback
  interrupted its fragmented transaction. Remaps now occur at the next actual
  instruction boundary, after the architectural MMIO store completes.
- Validation: compileall and 10 focused tests passed with the real image;
  `native-remap` trace retains the width sequence and assertion. Regression:
  `test_real_image_copies_reset_window_then_hits_next_mmio`.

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
