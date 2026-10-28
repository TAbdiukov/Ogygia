# Emulator documentation

Start with the current guide for the component or device below. The project,
shared and device guides use the same sections: status and scope, run and
configuration, controls and host features, validation and limitations, and an
evidence index.

LG W5200 is highly playable; OT-715 is generally playable. OT-756 currently
takes multiple seconds per frame and is primarily for development and
investigation, with [best-effort sound](devices/alcatel-ot756/sound.md).
Its offline ffmpeg anthology exports are separate from in-emulator codec
support: live MP3/AMR decoding is unsupported, and MP4 playback is not confirmed.

- [LG W5200](devices/lg-w5200/README.md): operating controls, configuration, runtime findings and validation.
- [Alcatel OT-715](devices/alcatel-ot715/README.md): boot status, timing, native input/display, peripherals and guarded HLE.
- [Alcatel OT-756](devices/alcatel-ot756/README.md): [uninterrupted original reset to native Home](devices/alcatel-ot756/home-acceptance.md) under explicit virtual policies, native No-SIM output, task dispatch/IRQ, host keypad/numpad, [test SIM insertion](devices/alcatel-ot756/sim-card.md), [native number/SMS/browser-URL typing](devices/alcatel-ot756/direct-typing.md), [practical Gulo's Tale first-level playability with shortcuts](devices/alcatel-ot756/games-evidence.md#native199-practical-first-level-playability-with-shortcuts), [no-SIM SOS/Hands-Free controls](devices/alcatel-ot756/calls.md), [native wired AT/raw UART ports](devices/alcatel-ot756/uart.md), and [language instructions](devices/alcatel-ot756/language-instructions.md). [Infrared control](devices/alcatel-ot756/infrared.md) and [the 2026-10-24 validation closure](devices/alcatel-ot756/validation-2026-10-24.md) record their native and regression scopes. [Native menus](devices/alcatel-ot756/menu-leaf-type.md) retain their saved-route scope. Native language durability passes a NOR-only cold restart; clean game exit and lifecycle coverage retain their documented limits; [full-run and focused repair results](devices/alcatel-ot756/regression-repairs-2026-10-25.md) do not establish a clean regression gate.
- [Current OT-756 closure](devices/alcatel-ot756/validation-2026-10-28.md): corrected default clock, startup/IRQ/timer repairs and separately audited cold/Home, Menu and normal-off stages. Cold Home retains its partial stability scope. Traps now mirror to console stderr; caller-independent deadline-counter reads recover the reported saved run. Current [Photo](devices/alcatel-ot756/camera.md) and [Video](devices/alcatel-ot756/video-camera.md) continuations initialize, capture deterministic blank input, exit to Photo/Video and physically reopen with 2,000 settled epochs and exact archive checks. Photo renders and cleans up its JPEG; Video uses its original encoder and reaches positive-duration retained-clip review. These routes discard temporary captures; album durability, general playback and historical v1 composition have separate scopes. The [shared image-widget guard](devices/alcatel-ot756/shared-image-widget-layout.md) prevents the preserved null-descriptor vector corruption and passes settled Home/Menu/Back; the native absent-image placeholder and release timeout remain documented. The final fresh-Home check and full regression remain deferred. Native MIDI investigation is cancelled.
- [Earlier OT-756 validation](devices/alcatel-ot756/validation-2026-10-26.md): IRQ/public logging, corrected-clock continuation, native physical-key shutdown/window retention, corrected virtual IMEI, direct sound/track switching and [logical sound-file recovery](devices/alcatel-ot756/sound-resource-boundaries.md). [The preceding record](devices/alcatel-ot756/validation-2026-10-25.md) covers native timer-check performance, AT/UART recovery and package builds.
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

## Adding a device

Add a future phone under
`docs/devices/<machine-id>/`, alongside its bundled
`devices/<machine-id>/definition.json`; do not put its findings in another phone's folder.
