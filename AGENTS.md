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
