# LG W5200 implementation status

This file summarizes the implemented LG model. Its filename is retained for
existing links; it is not an outstanding implementation plan. The
[device guide](README.md) is the current entry point, and
[validation](validation.md) retains the scoped development checkpoints.

| Area | Implemented behavior and boundary |
| --- | --- |
| Loader and bootstrap | Decodes the eight-byte BIF header and executes original ARM/Thumb startup, banked-stack setup, copies, clears and vectors. Firmware is an external runtime input. |
| RTOS | Observes the original copied kernel, all 50 application descriptors, native task switches, queues and pools. Exact-address resident HLE is a separate guarded fallback; the validated image runs its native scheduler. |
| Time and input | Calls original timer/key routines on checked native contexts. Overlapping host contacts follow the original scanner's [single-key selection and release ordering](boot-key-rollover.md), including during boot. Windowed timing follows elapsed host time at the inferred `650/3` Hz default; headless timing follows quanta. Neither is cycle-accurate hardware timing. |
| Real-time clock | Models the [RTC control and status handshake](runtime-discoveries.md#rtc-control-contradicts-an-always-clear-bit-2-assumption) used during firmware startup. Calendar date and time tracking is omitted to avoid runtime overhead. |
| Displays and host UI | Captures original main/secondary framebuffer flushes and renders both LCDs. Clickable and physical controls, scale, rotation and save states are shared host features. |
| Storage | Native NOR command sequences, persistent phone NVRAM, Reset and guarded Delete NVRAM. Sector geometry and latency remain emulator policies. |
| Local phone services | Stateful local SIM transport with guarded presence changes and hot reinsertion, local registration without network service and full-battery ADC input consumed by original firmware. |
| Menus and editors | Validated Names, language selection/reboot, Converter input and SMS direct typing. The original widgets and fonts still determine accepted and displayed text. |
| Sound | Supported mono SMAF waves, bounded Composer scores with approximate voices and guarded native audio-worker progress. Unsupported confirmation synthesis follows an explicit failure path. |
| AT | Original parser and TX responses over the `native` adapter; shared Console, Command line and TCP endpoint ownership. Endpoints start Off. |
| Packaging | Debug/release build paths and packaged runtime self-tests. Historical executable checks and hashes are retained in the relevant evidence notes. |

Unknown services do not receive generic success, and unsupported tasks are not
automatically quarantined. Firmware initializes poisoned RAM and populates its
own vectors and task state. Compatibility policies are scoped by original
instructions, callers and state; they are not proof of unknown physical hardware
behavior. Supplied handoff documents and reference C are evidence, and reference
C is never compiled into the emulator.

The earliest baseline passed 227 external-firmware tests and reproduced all 15
bootstrap/GUI/key milestones. Later revisions extended coverage to the areas
above; those counts describe separate checkpoints, not a single current test
result. See [validation](validation.md) and
[runtime discoveries](runtime-discoveries.md) for provenance and limitations.
