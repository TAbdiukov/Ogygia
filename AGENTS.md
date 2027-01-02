# Repository workflow

- Use `origin` (`https://github.com/TAbdiukov/ogygia.git`) and its default
  branch, `main`. Group related changes into checked commits and push each
  finished batch. Preserve existing history and unrelated workspace changes.
  Do not force-push. Use the `codex/` prefix when a separate branch is needed.
- Read the [project README](README.md) for build and run instructions and the
  [documentation index](docs/README.md) for shared and device evidence.
- Supply firmware from an external path. Keep firmware, handoff and reference
  inputs, NVRAM, runtime captures, build output, virtual environments, and
  credentials outside commits. Preserve ignore coverage for these inputs and
  outputs. Run the firmware in the emulator and use reference C for inspection
  only.
- Run checks relevant to each change, honor user-directed test deferrals, and
  record validation with the commit. Set the matching
  [firmware test input](docs/README.md#reading-evidence) for firmware-backed
  checks. Report skipped checks separately from passes.
- Use headless firmware runs for automated input validation. Do not automate
  desktop cursor movement, window focus, or OS key input.

## Firmware bring-up

Capture unsupported accesses with their exact widths and native context.
Inspect the binary and reference evidence, implement the narrow supported
behavior, add a regression check, and continue toward the native milestone.
Keep essential unknown behavior diagnostic. Document compatibility behavior
in the relevant device guide, with separate evidence for native observations,
inferences, and explicitly virtual inputs.

Show the first verified UI key as a console milestone only during initial
device bring-up, while validating native input. Once that path is verified,
keep the milestone in diagnostic artifacts and omit it from console output.

## Device guides

- [LG W5200](docs/devices/lg-w5200/README.md)
- [Alcatel OT-715](docs/devices/alcatel-ot715/README.md)
- [Alcatel OT-756](docs/devices/alcatel-ot756/README.md)
- [Alcatel OT-208](docs/devices/alcatel-ot208/README.md)
- [Alcatel OT-311](docs/devices/alcatel-ot311/README.md)
