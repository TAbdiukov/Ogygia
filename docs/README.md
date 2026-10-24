# Emulator documentation

Start with the current guide for the component or device below. The project,
shared and device guides use the same sections: status and scope, run and
configuration, controls and host features, validation and limitations, and an
evidence index.

- [LG W5200](devices/lg-w5200/README.md): operating controls, configuration, runtime findings and validation.
- [Alcatel OT-715](devices/alcatel-ot715/README.md): boot status, timing, native input/display, peripherals and guarded HLE.
- [Alcatel OT-756 diagnostics](devices/alcatel-ot756/README.md): [uninterrupted original reset to native Home](devices/alcatel-ot756/home-acceptance.md) under explicit virtual policies, native No-SIM output, task dispatch/IRQ, host keypad/numpad, [test SIM insertion](devices/alcatel-ot756/sim-card.md), [native number/SMS/browser-URL typing](devices/alcatel-ot756/direct-typing.md), [practical Gulo's Tale first-level playability with shortcuts](devices/alcatel-ot756/games-evidence.md#native199-practical-first-level-playability-with-shortcuts), [no-SIM SOS/Hands-Free controls](devices/alcatel-ot756/calls.md), [raw UART ports](devices/alcatel-ot756/uart.md), and [language instructions](devices/alcatel-ot756/language-instructions.md). [Native menus](devices/alcatel-ot756/menu-leaf-type.md) retain their saved-route scope. Settings durability, clean game exit and lifecycle acceptance remain incomplete; [full-run and repair results](devices/alcatel-ot756/keypad-regression.md) do not establish a clean regression gate.
- [OT-715 knowledge for OT-756 support](devices/alcatel-ot715/ot715-environment-for-ot756.md): environment contracts and porting cautions, with links to native evidence.
- [Shared emulator](shared/README.md): architecture, host preferences, save states, acceleration and packaging.
- [LG implementation status](devices/lg-w5200/implementation-plan.md): supported routes and compatibility boundaries.
- [OT current status](../OT715_STATUS.md): supported routes, compatibility policies and open issues.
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
