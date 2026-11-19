# OT-756 compatibility status

This page describes supported routes and their acceptance limits. Use the
[operating guide](README.md) for setup, commands and controls. Detailed evidence
fixes the source revision, firmware, profile and starting state for each result;
it does not automatically validate later revisions. The
[bring-up archive](status-history.md) preserves earlier checkpoints and failures.

## Supported behavior

OT-756 executes original ARM/Thumb firmware through reset, native RTOS scheduling,
IRQs, graphics and application callbacks. Board inputs, unavailable ROM services,
peripheral timing and selected hardware substitutes use explicit virtual/HLE
contracts. Performance remains suitable for investigation, with recorded routes
taking multiple seconds per frame.

| Area | Accepted evidence | Boundary |
| --- | --- | --- |
| Reset and native RTOS | Original reset/scatterload, kernel entry, resource-driven initialization, native dispatch and owned timer wake/IRQ return | Physical reset mapping and hardware timing remain virtual or unknown; [reset](reset-evidence.md), [M3](native-m3.md) |
| Home | Uninterrupted fresh144 reaches the original Home initializer/caller return, new LCD output and 10,000 further opportunities | That historical profile/tree is fixed; corrected-clock cold Home has a separate partial stability result; [Home](home-acceptance.md), [clock/lifecycle](clock-lifecycle-2026-10-27.md) |
| Menus and input | Physical main menu, submenus and return routes; original API typing in number, SMS and browser URL fields | General application return/repeat and separate HTML-worker input remain unaccepted; [menus](menu-leaf-type.md), [typing](direct-typing.md) |
| Settings | Native language setters, queue retirement and completed NOR; independent cold187R5 reads only saved NOR and reaches English Home | Language persistence accepted; other settings require separate evidence; [settings](settings-evidence.md) |
| File import | Shared Interfacing menu invokes original media/filesystem APIs, drains native storage and verifies exact bytes/EOF; progress panel handles native rejection; independent NOR-only cold boot displays the same nonblank JPEG | Host native-API bridge; bounded baseline JPEG and names/types; recorded16k/32 JPEG cold profile; [file import](file-transfer.md); Java JAR installer route and its acceptance scope are recorded [separately](jar-transfer-evidence.md) |
| Java apps | Original JAR installer completes with fresh same-ID readback and two storage drains; independent NOR-only reboot retains Actraiser in JBlend's All view and reaches its title/New Game menu | At the recorded settings, level loading fails with native `OutOfMemoryError` and returns to the catalogue; gameplay unavailable. Games/Applications filters may omit the imported app; use All. [Java evidence](jar-transfer-evidence.md#confirmed-baseline-out-of-memory-exit) |
| Java shared-file access | The guest probe displayed separate class-loading and `file:` protocol errors | JSR-75 FileConnection was unavailable to the tested MIDlet. Other runtime contexts and physical handsets remain unverified. [JSR-75 audit](jsr75-fileconnection-audit.md) |
| Gulo's Tale | Native199 reaches the first-level exit branch and completion stores with physical Fire after position/countdown shortcuts | Practical first level with shortcuts accepted; unassisted play, later levels and clean exit unverified; [game](games-evidence.md#native199-practical-first-level-playability-with-shortcuts) |
| Photo | Native initialization, black JPEG capture/render/cleanup, discard to Photo/Video and physical reopen with settled blank preview | Current v2 saved continuation, exact 52-blob replacement; camera-capture album durability unverified; imported-image evidence is separate; [Photo](camera.md) |
| Video | Six original H.263 frames with positive native duration, physical Stop into retained-clip review, discard/exit/reopen and settled preview | Current v2 saved continuation, exact 52-blob replacement; general playback and album durability unverified; [Video](video-camera.md) |
| Shared image layout | Missing descriptor follows original no-image path; preserved failure source completes settled Home/Menu/Back with intact vectors | Native magenta placeholder and stop/release timeout remain unresolved; [layout](shared-image-widget-layout.md) |
| SIM and identity | Local T=0 test card, ATR/file reads, inserted Home; virtual full battery and synthetic equipment identity | No cellular registration or recovered physical identity; corrected identity has controlled consumer coverage; [SIM](sim-card.md), [battery](battery.md), [identity](equipment-identity.md) |
| UART/AT | Native wired `AT`/`OK`, bounded junk and unknown-command recovery; two raw byte ports and host endpoints | Saved-Home evidence; UART0 ownership exclusive, UART1 needs initialization; broader AT/GUI routes unverified; [UART](uart.md) |
| Calls/Infrared | Native no-SIM 112 outgoing SOS and Hands-Free switch; Infrared enable, shortened-timeout disable and normal re-enable | No cellular connection, speech or optical peer; [calls](calls.md), [Infrared](infrared.md) |
| Sound | Original commands/uploads/completion, direct MIDI/WAVE auditions and all four MIDI/WAVE replacement directions with host playback ownership | Approximate synthesis; phone sound-menu/Java-player routing unverified; live MP3/AMR and confirmed MP4 playback absent; [sound](sound.md) |
| Power and state | Recorded held-End shutdown drains native storage/cleanup to off; retained window, error reporting, reset/load, paused off-state serial and exact restored archives | Corrected-clock Menu-to-off is separately staged; exhaustive cold-to-off/window lifecycle unverified; active GIF snapshots refuse safely; [lifecycle](runtime-errors-and-power.md), [states](../../shared/save-states.md) |
| Packaging | Recorded wheel/debug/release checks, camera v2/shared-layout repairs and isolated file-transfer/JAR progress package with source/native provenance audits | Runtime self-tests and metadata audits cover their recorded builds; complete phone/G3 acceptance remains partial; [package record](validation-2026-10-28.md), [JAR package scope](jar-transfer-evidence.md) |

## Defaults and compatibility policies

The exact supported external image is 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Ordinary image detection selects model-owned runtime defaults without a JSON
profile. SIM is opt-in, windowed work is unlimited by default, and headless work
defaults to 10,000 opportunities. See [launch settings](launch-defaults.md).

Runtime timing uses `counter32768`, `instruction-budget`, a 2,000-instruction
allowance and four raw ticks per device epoch. The legacy opt-out selects all
four legacy settings. Diagnostic constructors and the milestone validator retain
minimal profiles. Old archives require matching captured clock/profile identity;
loading never retimes them. Work budgets, instruction counts, board ticks and
host time are distinct; physical oscillator frequency is unknown.

Native language durability uses only completed image-bound NOR deltas, without
save-state RAM. The user volume and two factory policy slots have separately
bounded write ownership. Code/calibration outside owned ranges remain protected.
Reset retains committed data; fresh storage restores the supplied image baseline.
Read-only storage rejects guest writes as well as file updates. See
[storage](storage-evidence.md) and [factory slots](factory-policy-slots.md).

Camera input is deterministic blank data, with native processor handshakes,
reads, ACKs, JPEG display and H.263 encoding. Frame deadlines and format choices
are virtual policies, without a host sensor. Sound voices and processor timing
are approximate. Hardware confidence and native/fixture coverage belong to the
individual evidence pages, rather than to a general handset-compatibility claim.

## Milestones

These names preserve the bring-up acceptance scheme. A passed early gate does
not imply later applications or a clean regression result.

| Gate | Status | Scope |
| --- | --- | --- |
| M0–M2 | PASS under documented policies | Input/model registration, original reset/relocation, resource/platform initialization; historical identities in the [archive](status-history.md#milestones) |
| M3 | PASS under documented policies | Native043 production dispatch/wake/return plus supporting IRQ/timer contracts; [M3 evidence](native-m3.md) |
| M4 | PASS for recorded Home route | Fresh144 historical reset-to-Home acceptance; corrected-clock stages retain their separate stability limit |
| M5 | PARTIAL | Selected physical menus and returns accepted; exhaustive input/application lifecycle unverified |
| M6 / G2 | PARTIAL | Practical Gulo's Tale first level with shortcuts accepted; broader game acceptance unverified |
| M7 | PASS for recorded persistence routes | Native225 to independent cold187R5 English Home; imported nonblank JPEG and Actraiser registration after independent NOR-only boots. Other data/settings require their own evidence |
| M8 | PARTIAL | State/reset, recorded normal shutdown and stopped-window lifecycle accepted; exhaustive lifecycle unverified |
| M9 | PARTIAL | Selected SIM, typing, serial, calls, Infrared, sound, camera and native file/JAR import routes; unsupported scopes listed above |
| M10 / G3 | PARTIAL | Scoped package checks recorded; no complete handset/package acceptance |
| G1 | NOT PASSED | Historical full run has failures; affected focused repairs passed, without a clean full rerun covering subsequent changes |

## Validation records

| Fixed record | Result and interpretation |
| --- | --- |
| [2026-10-24 full gate](validation-2026-10-24.md) | 15,797 passed, 58 failed, 34 skipped, 0 errors. This remains a failed historical full run. |
| [Focused regression repairs](regression-repairs-2026-10-25.md) | All 58 affected cases closed in focused selections. Overlapping selections are not a replacement full-suite pass. |
| [2026-10-25 validation](validation-2026-10-25.md) | Scoped AT/UART, timer-check performance and wheel/debug/release evidence. |
| [2026-10-26 validation](validation-2026-10-26.md) | Scoped sound, logical-file recovery, identity, IRQ and physical shutdown checks. |
| [Clock/lifecycle record](clock-lifecycle-2026-10-27.md) | Separate cold-to-Home, saved Home-to-Menu and physical Menu-to-off stages. Fresh009 has 4,473 safe Home samples, below its 8,001-sample stability criterion. |
| [2026-10-28 record and 29 October follow-up](validation-2026-10-28.md) | Trap/deadline repairs, camera v2/shared-image layout, Photo/Video discard/reopen and portable package audits. Saved native stages and package smokes keep separate scopes. |
| [2026-11-04 file import](file-transfer.md) | Native menu import, exact durable readback, nonblank JPEG source/row/rendering, independent reboot scope, focused regressions and isolated release package. |
| [2026-11-04 JAR/progress](jar-transfer-evidence.md) | Original JBlend installation with post-install exact readback/drains, progress/rejection UI, 405 focused checks and isolated package provenance. Independent cold All-view registration and title/New Game reach are recorded; level-load exit is traced to a failed original image allocation and native `OutOfMemoryError`. |
| [Fresh identity-scan performance](nor-class-identity-performance.md) | Matched complete-state native storage runs support the accepted class-scan optimization; the slower method-search follow-up was rejected without a production change. |
| [Bring-up history](status-history.md) | Earlier source/profile identities, foundation failures, stopped runs and focused checks. |

No completed clean full-suite result covers the combined implementation. The
recorded final full regression and fresh-Home validation were deferred; a future
result must name the tested revision and configured external inputs. Native MIDI
investigation was cancelled at that checkpoint; this does not remove the
separately evidenced direct MIDI auditions or host MIDI renderer.

For commands and skip semantics, use the
[guide's validation section](README.md#validation-and-limitations). In particular,
the milestone tool's `cold-home` classifier cannot PASS and its
`menus`/`game`/`persistence`/`lifecycle` scenarios are NOT_RUN stubs. Those tool
limitations do not invalidate separate native acceptance records. `all-supported`
checks reset only. Missing optional firmware yields skips, without establishing
coverage of the skipped scenarios.
