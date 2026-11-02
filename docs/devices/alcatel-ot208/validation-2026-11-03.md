# Frozen OT-208 regression — 2026-11-03

The complete OT-208 test set at commit
`5adbbafd92767072d8ca11771a94e28621295e87` ran from an independent detached
checkout. All154 `test_ot208*.py` files were selected. Tracked files stayed
clean; imports resolved inside that checkout. Continuing implementation and
profile edits in the main working tree could not change this run's inputs.

Result: **6,582 passed, one skipped, zero failures/errors**, exit0, in1261.759
seconds. This verifies that frozen revision, not later frame-reuse or
second-batch changes. Those later slices retain their separately recorded
focused checks and native continuation evidence.

Both supported original and unlocked firmware inputs were externally configured,
along with the receive checkpoint. The original input's SHA256 was verified as
`899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`.
No firmware, reference C, capture, generated test output or helper binary is
added to the repository.

The only skipped case is
`test_ot208_machine.py::test_real_image_explicit_external_security_replay_is_bounded`.
Its explicit `OT208_SE_REPLAY` input was not supplied. The original firmware
was supplied; a decompiler C export is not a substitute for captured Security
Engine replay. This check is skipped, not passed. Locked-image bring-up remains
shelved at the native logo.

The existing native helper was copied into the checkout's ignored build
directory and passed its loader ABI checks. Its SHA256 is
`3d20f38fbc8c9ae44ba746c40cdcc46d9388f0ac0131c26d1e89dc764aad73ff`.
The external `regression-logs-5adbbaf` directory retains the manifest, full log,
JUnit report, exit code and result summary. The log SHA256 is
`6e8bce76a560eb693a95f28626930833bb95f9b13bc6905e183a46c267663a56`;
JUnit SHA256 is
`a88398326d57e8bae049786e55d10c8cefcf9baa4039ae96a0fa5acc12d29931`.

An earlier in-place full run was interrupted after source/profile edits made
its configuration snapshot inconsistent. It is not reported as passing. The
detached checkout above replaces that attempt with a stable regression record.
Neither test count establishes a Home frame or a physical-key UI transition;
both acceptance milestones remain open at this checkpoint.
