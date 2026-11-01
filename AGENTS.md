# Repository workflow

The user designated https://github.com/TAbdiukov/w5200emu.git as the repository
for all emulator changes. Its default branch is `main` and its remote is `origin`.
Commit and push small, coherent changes as they are finished and checked.
Do not hold completed changes for a larger milestone or a full regression run.
Use checks appropriate to the change and honor any user-directed test deferral.
Preserve existing history; do not force-push or discard unrelated user changes.
When a separate work branch is needed, use the `codex/` prefix.

Read README.md for build/run instructions and docs/README.md for structured
device evidence. LG runtime findings are in docs/devices/lg-w5200/runtime-discoveries.md;
OT findings are in docs/devices/alcatel-ot715/. Validate emulator behavior with an
external firmware path; never embed the supplied BIF or compile the reference C.
Keep firmware, handoff/reference inputs, NVRAM, runtime captures, build output,
virtual environments and credentials outside commits. Keep the ignore rules
covering those inputs when adding new development scripts or fixtures.

Record new compatibility behavior and its evidence in docs. Run checks relevant
to each change and include the validation result with the commit. Firmware tests
use W5200_FIRMWARE; without it those checks skip. Do not claim skipped checks pass.

# Bring-up persistence

This project has already worked through multiple firmware bring-ups, including
LG W5200, Alcatel OT-715 and Alcatel OT-756. In that context, an unsupported
write in the Alcatel OT-208 bring-up is a comparatively small, routine blocker,
not a reason to stop at a diagnostic or skeleton. Capture the write, inspect
the supplied binary/C evidence, implement the narrow supported behavior, add
a regression test, and continue toward the firmware-generated GUI and input
milestones. Keep unknown behavior diagnostic until supported; this experience
does not justify blanket success returns or invented hardware behavior.

# Current OT-208 scope

The user has shelved further locked/original-image bring-up. Normal launches
of that exact image should render its native startup logo, stop there and
clearly show that the logo is its current support limit. Preserve its existing
evidence and regressions; do not pursue its cipher as the active milestone.
Continue executable bring-up and GUI/input milestones with the explicitly
selected external ALNL1 unlocked package. Keep compatibility policies visible
and narrow; the existing restrictions on invented hardware outputs still apply.
The user explicitly approved supplying the unlocked package's exact clear SECRO
through a guarded compatibility policy, and separately approved reversible
virtual encoding of firmware-created NVRAM records. Keep these policies labelled;
they are not the chip cipher. Unknown/imported ciphertext remains unsupported.
The user also approved explicit virtual analog-board revision0 for unlocked
bring-up. Keep it restricted to verified native identity readers and labelled
as virtual input; the physical revision remains UNKNOWN. Strict profiles must
retain an unknown default. This approval does not permit calibration or RF
results to be fabricated.
