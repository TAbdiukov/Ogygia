# Emulator documentation

Each phone owns its hardware evidence, compatibility policies and bring-up notes.
Shared host features and CPU/backend contracts live separately.

- [LG W5200](devices/lg-w5200/README.md): operating controls, configuration, runtime findings and validation.
- [Alcatel OT-715](devices/alcatel-ot715/README.md): boot status, timing, native input/display, peripherals and guarded HLE.
- [Shared emulator](shared/README.md): architecture, host preferences, save states, acceleration and packaging.
- [Release history](releases/v0.1.0.md).

Add a future phone under
`docs/devices/<machine-id>/`, alongside its bundled
`devices/<machine-id>/definition.json`; do not put its findings in another phone's folder.
