# OT-756 compatibility status

The supported OT-756 image executes original ARM/Thumb code, RTOS task and IRQ
paths, graphics and application callbacks. The emulator supplies the
documented virtual board, timing and HLE behavior. See the operating guide
for commands and controls. [Operating guide](README.md)

## Supported behavior

| Area | Verified result | Open boundary |
| --- | --- | --- |
| Reset and RTOS | Original reset and scatterload reach the native kernel. Native dispatch, timer wake and IRQ return are verified. [Reset](reset-evidence.md) · [Dispatch](native-m3.md) | Physical board mapping and timing |
| Home and menus | A complete reset-to-Home run under its documented profile returns from the native initializer, draws Home and continues stably. Selected physical menus and returns are verified. [Home](home-acceptance.md) · [Menus](menu-leaf-type.md) | Fresh cold Home stability under the corrected clock has separate, partial acceptance. Application lifecycle coverage is bounded. [Clock and lifecycle](clock-lifecycle-2026-10-27.md) |
| Input and Openwave | Direct typing reaches original number, SMS and URL editor APIs. With original Russian and Scarlet settings, native Select receives exact `device:mt` and `device:status` strings. Separate Openwave dispatcher probes return the memorial and status documents. [Direct typing](direct-typing.md) · [Device pages](openwave-mike-tyler.md) | End-to-end page rendering from those URL submissions and general HTML-field input |
| WAP file upload | Loopback delivery preserved the XHTML and factory JAR multipart bodies and Openwave painted both replies. An installed 308,970-byte JAR also delivered intact with a virtual 1 MiB Openwave arena. [Factory JAR](bearer-adapter-results.md#u3-full-jar-delivery) · [Installed JAR](bearer-adapter-results.md#u4-installed-jar-delivery) | The stock heap failed to stage the installed JAR. The general attachment ceiling, physical handset delivery, and HTTP gateway forwarding remain unverified. |
| Settings | Native language selection commits to NOR and an independent cold restart displays English Home from saved NOR. [Language persistence](settings-evidence.md) | Other settings require their own persistence evidence |
| File import | The host bridge invokes original media and filesystem APIs. Native storage drains and byte-for-byte readback establish acceptance. A nonblank imported JPEG displays after an independent NOR-only reboot. [File transfer](file-transfer.md) | Bounded filename, size and format support. JPEG is limited to supported baseline decoding. |
| Java | The native installer registers Actraiser. An independent NOR-only reboot retains it in **JBlend → All** and reaches its title and New Game screens. [JBlend](jar-transfer-evidence.md) | Native heap exhaustion ends the recorded level-load attempt. The tested MIDlet's JSR-75 FileConnection class and `file:` protocol lookups fail. [Game limit](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit) · [JSR-75 audit](jsr75-fileconnection-audit.md) |
| Gulo's Tale | The first-level exit and native completion stores are reached through position and countdown shortcuts plus the native Fire contact. [Gulo's Tale](games-evidence.md#native199-practical-first-level-playability-with-shortcuts) | Unassisted play, later levels and clean game exit |
| Photo and Video | The recorded saved continuations capture and review a black native JPEG or a temporary H.263 recording. Native Stop, discard, exit and reopen complete. [Photo](camera.md) · [Video](video-camera.md) | Physical sensor, capture album durability and general video playback |
| SIM, battery and identity | A local T=0 card reaches native ATR and file reads. Battery and equipment identity use explicit virtual inputs. [SIM](sim-card.md) · [Battery](battery.md) · [Identity](equipment-identity.md) | Cellular registration, physical readings and factory identity |
| Serial, calls and Infrared | The native interpreter answers wired `AT`, recovers from the tested junk and unknown commands and supports raw UART endpoints. Native no-SIM SOS and Hands-Free screens, and Infrared enable/disable/re-enable, are verified. [UART](uart.md) · [Calls](calls.md) · [Infrared](infrared.md) | Additional AT routes, connected speech, cellular service and optical transfer |
| Sound | Original sound commands and native upload/completion drive direct MIDI/WAVE auditions and the verified replacement sequences. [Sound](sound.md) | Approximate voices, unverified phone sound-menu/Java-player routes, no live MP3/AMR decoder and no confirmed MP4 playback |
| Power and state | A recorded held-End contact reaches native shutdown and completed storage cleanup. The window retains the stopped display. **Reboot phone** and complete-state load resume supported routes. [Power and errors](runtime-errors-and-power.md) · [Save states](../../shared/save-states.md) | Exhaustive lifecycle coverage and a complete corrected-clock cold-to-off run. Some active continuations, including GIF and file transfer, refuse save safely. |

Shared image layout follows the original no-image path for a missing descriptor
and completes the recorded Home/Menu/Back route. Native magenta fallback and
distinct release-timeout outcomes retain their own evidence limits.
[Image layout](shared-image-widget-layout.md)

## Defaults and compatibility policies

- **Startup inputs and clocks.** Ordinary image detection uses model-owned
  reset/HLE policies. SIM is opt-in. `counter32768` and `instruction-budget`
  use a 2,000-instruction allowance and four raw ticks per device epoch.
  `--legacy-clock` selects the legacy clock and work settings. Archives
  preserve the clock and compatible settings under which they were saved.
  [Launch defaults](launch-defaults.md)
- **Guest startup settings.** The default mode applies optimized preferences
  only on new or baseline NOR. The window also offers original defaults every
  startup, no policy action and optimized defaults every startup. The original
  and optimized modes use original settings APIs and the native storage worker.
  The optimized group changes language, input method, display media, theme
  and screen saver. These preference changes leave the runtime clock
  configuration separate. [Startup settings](startup-optimizations.md)
- **Storage.** Reset retains completed NOR. Fresh storage restores the image
  baseline, and read-only storage refuses guest writes. Separate bounded
  owners cover the native user volume and factory policy slots.
  [Storage](storage-evidence.md) · [Factory slots](factory-policy-slots.md)
- **Sensor and audio.** Photo and Video use deterministic virtual blank input
  with native processor handshakes. Sound voices and processor timing are
  approximate. Physical device claims have their own evidence boundaries.
  [Photo](camera.md) · [Video](video-camera.md) · [Sound](sound.md)

## Milestones

Acceptance is tied to the original firmware and the configuration used for each
route. A native boot check, saved-state continuation, storage-only reboot
and package smoke test cover different entry points.

| Route | Acceptance |
| --- | --- |
| Fresh boot | Native reset through Home under the cited legacy profile. Corrected-clock cold-to-visible Home, menu and shutdown observations keep their separately recorded scopes. [Native Home](home-acceptance.md) · [Corrected clock](clock-lifecycle-2026-10-27.md) |
| Persisted data | Independent NOR-only reboots establish English Home, nonblank JPEG display and Actraiser catalogue registration for their tested storage. [Settings](settings-evidence.md) · [JPEG](file-transfer.md) · [Java](jar-transfer-evidence.md) |
| Native continuation | Saved-state input and peripheral routes include menus, camera review, held-End shutdown and wired AT. Start from the compatible profile and state identified by each evidence record. |
| Distribution | Wheel and Windows debug/release records specify their tested builds and smoke-check scopes. [Validation records](#validation-records) |

## Validation records

The [regression record](validation.md) gives the source and interpreter,
firmware inputs, suite results and skips. The [operating guide's validation
section](README.md#validation-and-limitations) describes the diagnostic tool.
Its reset check has a positive gate, while its `cold-home` collection has no
positive Home classifier. Application routes with separate native evidence
remain scoped to those tests.

- [Clock and lifecycle validation](clock-lifecycle-2026-10-27.md)
- [Package and camera validation](validation-2026-10-28.md)
- [File and JPEG validation](file-transfer.md#validation-evidence)
- [Java installation and progress validation](jar-transfer-evidence.md)
- [Performance and complete-state evidence](performance.md)
