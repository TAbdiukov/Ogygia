# Emulator documentation

Start with the current guide for the component or device below. The project,
shared and device guides use the same sections: status and scope, run and
configuration, controls and host features, validation and limitations, and an
evidence index.

LG W5200 is highly playable; OT-715 is generally playable. OT-756
takes multiple seconds per frame and is primarily for development and
investigation, with [best-effort sound](devices/alcatel-ot756/sound.md).
Its offline ffmpeg anthology exports are separate from in-emulator codec
support: live MP3/AMR decoding is unsupported, and MP4 playback is not confirmed.

- [LG W5200](devices/lg-w5200/README.md): operating controls, configuration, runtime findings and validation.
- [Alcatel OT-715](devices/alcatel-ot715/README.md): boot status, timing, native input/display, peripherals and guarded HLE.
- [Alcatel OT-208](devices/alcatel-ot208/README.md): native unlocked no-SIM Home, [shared UI](devices/alcatel-ot208/shared-host-window.md), [complete save states](devices/alcatel-ot208/save-states.md), native `*#06#`, persisted cold Home and its [first `*` with a complete archive](devices/alcatel-ot208/persisted-cold-star-archive.md). On-screen Star reaches native `*`, headless continuation renders [native `*1`](devices/alcatel-ot208/native-star-one-transition.md), and native End returns to Home. Native shutdown commits external storage; fresh cold boot preserves the selected English language. Virtual TEST SIM reaches Idle/Searching and its [native `*` editor](devices/alcatel-ot208/native-sim-star-transition.md), with its release already drained. Shared physical keyboard, further SIM keys, SOS/accessory routes and further settings remain open.
- [Alcatel OT-756 operating guide](devices/alcatel-ot756/README.md): firmware identity, launch/settings, controls, storage, diagnostic tools and a topic-based evidence index.
- [OT-756 compatibility status](devices/alcatel-ot756/OT756_STATUS.md): accepted Home/menu, language persistence, game, Photo/Video and peripheral routes, their open limits, and fixed validation records. [Bring-up history](devices/alcatel-ot756/status-history.md) preserves earlier checkpoints. [Photo](devices/alcatel-ot756/camera.md) and [Video](devices/alcatel-ot756/video-camera.md) separate operating/protocol references from detailed evidence archives.
- [OT-715 knowledge for OT-756 support](devices/alcatel-ot715/ot715-environment-for-ot756.md): environment contracts and porting cautions, with links to native evidence.
- [OT-756-to-OT-715 optimization guide](devices/alcatel-ot715/ot756-to-ot715-optimization-guide.md): existing OT-715 capabilities, worthwhile porting candidates, conditional techniques, scoped measurements and acceptance requirements.
- [OT-715 optimization follow-up](devices/alcatel-ot715/optimization-followup-2026-10-28.md): accepted current-table scalar-rule learning, firmware comparisons and measured rejection of remaining candidates.
- [Shared emulator](shared/README.md): architecture, host preferences, save states, acceleration and packaging.
- [LG implementation status](devices/lg-w5200/implementation-plan.md): supported routes and compatibility boundaries.
- [OT-715 current status](devices/alcatel-ot715/OT715_STATUS.md): supported routes, compatibility policies and open issues.
- [v0.2.0 release notes](releases/v0.2.0.md) and
  [historical v0.1.0 release](releases/v0.1.0.md): builds and validation recorded at publication.

## Documentation ownership

Shared host features and CPU/backend contracts belong under `docs/shared/`.
Each device owns its operating instructions, hardware observations,
compatibility policies and validation under `docs/devices/<machine-id>/`.
The [project README](../README.md) provides installation and common operation;
the device guides provide model-specific details. Bundled
[device definitions](../devices/) index implementation and evidence without
replacing the model's source or settings.

## Reading evidence

Current guides describe the implemented defaults and supported scenarios.
Detailed investigations preserve the image, source revision, configuration,
observations and validation scope of their recorded runs. Historical or
superseded behavior is labelled and linked to the replacing evidence; old
failures and test counts are not current compatibility or validation claims.

Keep native firmware observations, inferred hardware contracts and explicit
virtual-board/HLE policy distinct. A successful native menu or audio route
does not prove complete peripheral coverage, original physical timing or exact
acoustic output. Retain unresolved limitations alongside the supporting result.
Report passes, skips, failures, reruns and incomplete runs separately. Firmware
checks use external `W5200_FIRMWARE`, `OT715_FIRMWARE` or `OT756_FIRMWARE`
inputs; an unset optional input causes a skip, not a pass. An explicitly
configured missing or wrong image is a configuration failure.

New behavior should update its current device guide/status when coverage or
defaults change, its detailed evidence, and any affected shared contract or
bundled definition metadata. Keep firmware, reference inputs and generated
artifacts outside commits; see [artifact layout](shared/artifacts.md).

Keep operating references useful without a session timeline: describe commands,
defaults, supported routes and unresolved limits in the present tense. Put run
chronology, dates, hashes, measurements and test counts in linked evidence
records. Identify historical settings explicitly in reproduction commands;
omitted settings can acquire different defaults. Avoid unqualified "latest",
"today", "next" or promises to run checks later. Record a deferred or cancelled
check as the disposition of a specific checkpoint. Preserve failures and stable
section links when moving evidence into an archive.

## Adding a device

Add a future phone under
`docs/devices/<machine-id>/`, alongside its bundled
`devices/<machine-id>/definition.json`; do not put its findings in another phone's folder.
