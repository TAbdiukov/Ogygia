# Ogygia upcoming changelog

Changes since [v0.4.0](v0.4.0.md).

## Shared

- **One-file crash reports.** All four machines write a compact, tab-indented
  JSON report in `crashreports/` when emulation stops with an error. Reports
  include the build and firmware identity, the error and its causes, the
  active settings and CPU registers, and recent execution and bus activity.
  Ogygia prints the saved path. [Crash report guide](../shared/artifacts.md#crash-reports)

## LG W5200

- **Faster gameplay.** Native code-hook dispatch and cheaper repeated LCD
  writes reduce emulator overhead. Shorter CPU slices let real-time runs
  service the original timer more promptly at the same configured tick rate.
  In matched headless stage-one runs, Stone Axe's median rate of changed LCD
  frames rose from 1.40 to 2.12 per second.
  [Game timing and benchmark](../devices/lg-w5200/game-timing.md#stone-axe-follow-up-2026-12-30)
- **Native WAP browsing.** The V309 firmware loads compiled WML from a WAP 1.0
  gateway using a virtual GSM circuit-switched data (CSD) bearer. The shared
  **Internet** menu provides the toggle and gateway settings, and the dashboard
  can enable Internet at startup. A cold-boot loopback run verified loading a
  page, following a link, exiting and reopening the browser.
  [Internet setup](../devices/lg-w5200/README.md#internet) · [Transport evidence](../devices/lg-w5200/wap.md)
