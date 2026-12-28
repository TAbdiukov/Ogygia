# Ogygia standalone OT-208 builds

The standalone and shared Windows packages include the ALNL1 profile and the
7z reader. Supply the original locked dump, the verified unlocked folder or
the original unlocked archive as external firmware. Both build scripts accept
`-Python PATH` for an existing CPython 3.15 development environment. [Firmware input identity](unlocked-variant.md#run-and-input-identity)

## Package verification

`scripts/build_ot208.ps1` builds `ogygia-ot208-debug.exe` and
`ogygia-ot208-release.exe` in independent stage directories under
`%LOCALAPPDATA%\ogygia\ot208\packages` by default. Each stage includes the
executable and adjacent dependencies, `build-manifest.json` and
`build-report.md`. Keep the executable with its distribution. The builder
checks `--help`, source isolation and the included
native helper. It records source and package hashes. A build with
`checkpoint_mixed=true` has source changes during packaging and needs a
stable source checkout for a pinned result.

## First-frame verification

For a standalone firmware smoke check, use `scripts/build_ot208.ps1 -Mode
both -Firmware EXTERNAL_IMAGE -FirmwareStopAt first-frame`. This requires
a clean exit, the native first-frame milestone, a rendered PNG and complete
RGB565 bytes. The builder verifies the unchanged firmware identity, raw
length, and the native-source and canvas hashes. Pin a frame with
`-ExpectedFrameSha256` and the digest from the [first-frame evidence](first-frame.md).

The first-frame check validates the startup image. The locked firmware's
supported milestone ends there. The unlocked profile's no-SIM Home result
comes from a separate headless firmware run.
[Locked and unlocked boot results](locked-unlocked-boot-report.md#regression-evidence)
