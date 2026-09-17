# OT-715 paused-work handoff

Research paused at the user's request to conserve usage. No automatic follow-up
or continuing investigation is scheduled. LG/generic production code remains
unchanged.

## Saved checkpoint and builds

`4be76ad` is pushed to origin/main. Its debug/release EXEs are installed under
`dist/w5200emu-debug` and `dist/w5200emu-release`. Both use OT HLE by default and
reach missing field `1159`; strict mode retains the erased-directory diagnostic.
Both pass the LG 15-milestone/two-key baseline with unchanged framebuffer hash.
Clean package audits pass; the five existing user firmware/state/capture files
were preserved byte-for-byte. The source continuation below is newer than those
EXEs and needs rebuilding after work resumes.

## Current source and actual boundary

- Native analog `1159`/`114E` initialization completes, sends `CE 20`, and retains
  invalid calibration and the original error state. Zero interval uses native
  no-submit logic; it is not a fabricated completion.
- Native stream initializer consumes `130E`–`1314`. Capacity 132 is within its
  checked fixed-buffer bound. Unknown score/processing parameters remain opaque;
  exact initializer getters/copies are allowed and later consumers trap.
- Fresh reset reaches device tick 7512, 38 task contexts and 145 native context
  installations. First timer IRQ/callbacks and display event loop are reached.
  No GRAM write or recognizable frame exists yet.
- The firmware requests shutdown reason `0x40` in `030008D0`. Raw `03D42B36`
  writes that reason after `03D42A20` finds no accepted startup-source flag.
  `03C38DCA` loads it and calls `03C25176`; execution stops on power command
  `0x0010` at `03C0B27E`. This is an upstream boot-source question, not evidence
  that the shutdown should be bypassed.

## Next investigation

Trace incoming payload `R1` and flags at `R1+2` in `03D42A20`, including its
producer, resource `5019` capability filtering, reset source and native startup
key scan. A released startup key is observed, but causality is not established.
Do not silently inject a power key or invent a valid calibration flag.

Raw power routine `B274` holds the IRQ gate, writes `10`, delays, releases the
gate, polls status bit1 clear, writes `1`, then loops at `B294`. Separately,
`B3F6` writes `10` and returns, while `B422` writes `20` and returns; these update
cache `03080157` to 0/1. Thus command `10` alone must not be modeled as CPU halt.
Its auxiliary-domain/status behavior is still unimplemented.

Display ring is empty, and main GUI/renderer tasks await native messages. A
saved stack showed the system task preempted during startup notification;
group1 had arrived/expected 10/10. There is no proven calibration barrier.
Pixel path is `326D0 → 32732 → 1A4B6 → 1AD20`; `258A4` alone is only a command
dispatcher and does not establish a draw.

## Validation and local evidence

Checkpoint selected suite: 1,085 passed, two Windows symlink-privilege skips.
Later focused external-image checks: analog-control 39 passed, related analog
43 passed, stream/factory 76 passed. No later clean full-suite or packaged result
is claimed. Firmware tests must use external `OT715_FIRMWARE`; LG uses
`W5200_FIRMWARE`. Run pytest with `-p no:faulthandler` on this host.

Ignored local evidence: `artifacts/ot715-boot-probe/{summary.json,trace.jsonl,
low-ram.bin,initialized-ram.bin}`, `artifacts/ot715_boot_probe.py`,
`ot715-first-frame-review.{md,json}`, `ot715-1159-investigation.md`,
`ot715-130e-investigation.md`, and `ot715-2a00-endpoint.md` under `artifacts`.
The original built source probe is saved as `artifacts/ot715-checkpoint-summary.json`.

After resuming, build with `scripts/build.ps1 debug` then `release`; these stage
and merge packages without deleting user files. Audit the clean staging paths
from `build/package-staging/latest-*.json`, since the installed release folder
also contains the user's firmware and captures. Never commit those inputs or
runtime outputs.
