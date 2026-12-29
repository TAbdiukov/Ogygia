# Alcatel OT-715 evidence catalog

The [device guide](README.md) is the operating entry point; [current status](OT715_STATUS.md)
defines current defaults, supported behavior and remaining limitations. This
catalog classifies the detailed notes so a historical stop, provisional model
or isolated fixture is not read as a current device-wide result.

The [documentation evidence convention](../../README.md#reading-evidence)
distinguishes native behavior, virtual-board policy, model fits and unresolved
hardware. [Device contracts](../../shared/device-contracts.md) define the
`CONFIRMED`, `STRONG INFERENCE`, `TENTATIVE` and `UNKNOWN` confidence labels.
Firmware, reference inputs and runtime captures remain external or ignored.
Tests requiring external firmware skip when it is absent; skips are not passes.

## Operation and repeatable validation

Use these pages to operate the phone or reproduce a bounded native check. Recorded outcomes apply to the source, image, settings and scope stated in each page.

- [Change the OT-715 language](language-instructions.md).
- [OT-715 Cyberpoint Games hack](ot715-cyberpoint.md).
- [OT-715 direct typing](ot715-direct-typing.md).
- [OT-715 host window](ot715-host-window.md).
- [Rapid on-screen `*#06#` and shared matrix-tap delivery](../../shared/rapid-keypad-clicks.md).
- [OT-715 Infrared and native AT access](ot715-infrared-at.md).
- [OT-715 emulator UART exposure](uart-exposure.md).
- [OT-715 guest service channel survey](uart-guest-service.md).
- [Launch preflight with accumulated captures](ot715-launch-preflight.md).
- [OT-715 local test SIM controls](ot715-local-sim-controls.md).
- [Repeating native OT-715 milestones](ot715-milestone-validation.md).

## Knowledge for related phone ports

- [OT-715 environment knowledge for OT-756 support](ot715-environment-for-ot756.md): current implementation contracts, image-specific anchors, reusable HLE patterns and conditions to establish on OT-756.
- [OT-756-to-OT-715 optimization guide](ot756-to-ot715-optimization-guide.md): separates optimizations already present in OT-715 from worthwhile and conditional porting candidates, with scoped OT-756 measurements, rejected approaches and validation requirements.
- [28 October optimization follow-up](optimization-followup-2026-10-28.md): current-table scalar learning, exact-state firmware comparisons and remaining candidates rejected after cost or transport review.

## Implemented sound policies and native transport

These pages describe guarded endpoints, factory-resource admission and original transport ownership. Earlier failure captures and validation totals within them remain revision-scoped. Approximate SEQ/IAL/C acoustics are distinguished from independently proved VOX media decoding.

- [VOX ringtone distortion: queue ownership and decoder throughput](ot715-vox-distortion.md).
- [Ringtone start/end transients](ot715-audio-edges.md).
- [OT-715 audio/output configuration](ot715-audio.md).
- [OT715 immediate held-C sound](ot715-c-key-sound.md).
- [OT-715 bounded DSP activation batch](ot715-dsp-activation.md).
- [Native DSP audio disable after SIM initialization](ot715-dsp-audio-disable.md).
- [OT-715 missing factory block1401](ot715-dsp-factory-block.md).
- [OT-715 bounded offline DSP mailbox](ot715-dsp-mailbox.md).
- [OT-715 native reset/unregister DSP transfer](ot715-dsp-radio-reset.md).
- [OT-715 bounded DSP resource setup and selector](ot715-dsp-resource-setup.md).
- [OT-715 startup stream stop and release](ot715-dsp-stream-stop.md).
- [OT-715 first stream-control DSP transfer](ot715-dsp-stream.md).
- [No-SIM emergency-call sound configuration](ot715-emergency-audio.md).
- [Native IAL tone output](ot715-ial-tone.md).
- [OT-715 key-tone parameter resource](ot715-key-sound-resources.md).
- [OT-715 generated key-tone stream](ot715-key-sound-stream.md).
- [OT-715 melody rendering and elapsed host output](ot715-melody-host-output.md).
- [OT715 ROM-selected kit synthesis](ot715-percussion-rendering.md).
- [Native preview-switch cancellation](ot715-preview-switch-cancellation.md).
- [Original ringtone assets and decoder coverage](ot715-ringtone-assets.md).
- [Native ringtone pacing and host throughput](ot715-ringtone-pacing.md).
- [Native ringtone preview: evidence and implementation](ot715-ringtone-previews.md).
- [OT-715 startup sequence and tuning evidence](ot715-sequence.md).
- [OT-715 startup sound cleanup parameter](ot715-sound-cleanup.md).
- [OT-715 diagnostic sound requests](ot715-sound-diagnostics.md).
- [Evidence for a bounded startup sound endpoint](ot715-sound-endpoint.md).
- [OT-715 bounded missing sound parameters](ot715-sound-resources.md).
- [Native sound volume refresh](ot715-sound-volume-update.md).
- [OT-715 startup sequence synthesis](ot715-startup-audio.md).
- [OT-715 intermittent startup sound initialization](ot715-startup-sound-initialization.md).
- [Killer shooting and source-zero VOX clock ownership](ot715-vox-clock-callbacks.md).
- [Native VOX and Games playback](ot715-vox-playback.md).
- [Guarded native VOX resources and virtual-board parameters](ot715-vox-resources.md).
- [OT-715 offline DSP power and frame snapshots](ot715-dsp.md).
- [OT715 power-off after Killer Expo audio](ot715-game-exit-shutdown.md).
- [OT715 power-off after Infrared and a completed C cue](ot715-infrared-shutdown.md).
- [OT-715 native final DSP transaction and power removal](ot715-shutdown.md).

## Board, CPU, input and storage policies

These pages establish device-local register/resource contracts and explicit virtual-board assumptions. A passed component fixture or a resolved bring-up boundary does not establish complete hardware fidelity.

- [OT-715 native action countdown](ot715-action-timer.md).
- [OT-715 bounded activation clock clients](ot715-activation-clock.md).
- [OT-715 channel6 virtual input](ot715-adc-channel6.md).
- [OT-715 state-one analog control resources](ot715-analog-control.md).
- [Guarded analog delay resources 1117/1118](ot715-analog-delay.md).
- [OT-715 synthetic analog resources](ot715-analog-resources.md).
- [Analog startup flags (`1107`)](ot715-analog-startup-flags.md).
- [OT-715 asynchronous UART and Infrared](ot715-async-serial.md).
- [OT-715 C300 auxiliary serial configuration](ot715-aux-serial.md).
- [OT-715 asynchronous board ADC completion](ot715-board-adc-events.md).
- [OT-715 provisional output configuration flags](ot715-board-options.md).
- [Alcatel OT-715 bring-up evidence](ot715-bringup.md).
- [OT-715 calendar and capacity resource policies](ot715-calendar-storage-resources.md).
- [OT715 channel 9: independent acoustic constraints](ot715-channel9-acoustic-observations.md).
- [OT-715 provisional clock resource data](ot715-clock-resources.md).
- [OT-715 disabled E2 comparator bank](ot715-comparators.md).
- [OT-715 bounded detection thresholds](ot715-detection-resources.md).
- [OT-715 display and input evidence](ot715-display-input.md).
- [Deferred display timer resource130C](ot715-display-timer-resource.md).
- [Native text cursor cadence and performance](ot715-cursor-timing.md).
- [OT-715 asynchronous producer/consumer and early-start audit](ot715-early-start-audit.md).
- [OT-715 elapsed CPU opportunities](ot715-elapsed-cpu-opportunities.md).
- [OT-715 acknowledged frame boundary](ot715-elapsed-frame-boundary.md).
- [Default guarded factory-resource compatibility](ot715-factory-resources.md).
- [OT715 executable NOR bus integration](ot715-flash-bus.md).
- [OT-715 NOR, persistence and the missing resource tail](ot715-flash.md).
- [OT-715 frame interrupt and native software timers](ot715-frame-timer.md).
- [OT-715 game input starvation](ot715-game-responsiveness.md).
- [OT-715 Games and host-control runtime evidence](ot715-games-ui-progress.md).
- [Native handset identity](ot715-imei.md).
- [OT-715 interrupt and timer evidence](ot715-interrupts.md).
- [OT-715 four-range configuration bank](ot715-memory-ranges.md).
- [OT-715 configuration halfword 06000810](ot715-misc-control.md).
- [Native IRQ gate read filter](ot715-native-irq-gate-read-filter.md).
- [OT-715 native settings persistence candidates](ot715-native-settings-persistence.md).
- [OT-715 offline radio sleep boundary](ot715-offline-radio-sleep.md).
- [Original tag31 directory reconnection](ot715-original-tag31.md).
- [Bounded two-level output profile: 1303 and 1304](ot715-output-resources.md).
- [Copied NOR helper's masked Thumb byte loads](ot715-packed-flash-bytes.md).
- [OT-715 panel resource `1A00`](ot715-panel-resources.md).
- [OT-715 power-idle request and hardware wake](ot715-power-idle.md).
- [OT-715 131A/B/C controller selectors](ot715-range-resources.md).
- [Native resource131D flags](ot715-resource-flags.md).
- [Original resource 5102/5103 zero-clear probe](ot715-resource-probe.md).
- [Sample-level ringtone transitions](ot715-sample-transitions.md).
- [OT-715 task and scheduler milestone evidence](ot715-scheduler-observation.md).
- [Native SEQ factory option fallback170C](ot715-seq-factory-flags.md).
- [OT-715 synchronous serial FIFO](ot715-serial.md).
- [OT-715 SIM idle timer resources 1309 and 130A](ot715-sim-idle-resources.md).
- [OT-715 local SIM serial boundary](ot715-sim-serial.md).
- [OT-715 original SIM warning and input paths](ot715-sim-warning.md).
- [OT-715 startup key resource 130D](ot715-startup-key-resource.md).
- [OT-715 virtual power-key startup](ot715-startup-power.md).
- [OT-715 startup sound allocation follows native heap state](ot715-startup-stream-allocation.md).
- [OT-715 stream-task startup resources](ot715-stream-resources.md).
- [OT-715 system/reset and clock-control registers](ot715-system.md).
- [Guarded task configuration resources](ot715-task-resources.md).
- [Native UI key observation](ot715-ui-keys.md).
- [OT-715 native startup animation timing](ot715-ui-startup-timing.md).
- [OT-715 calibrated virtual battery](ot715-virtual-battery.md).
- [OT-715 virtual CPU clock](ot715-virtual-clock.md).
- [Virtual RF resource profile](ot715-virtual-radio-profile.md).
- [Optional analog watcher resources](ot715-watcher-resources.md).
- [OT-715 native wired accessory and AT attachment](ot715-serial-accessory.md).
- [Easy-EU applicability to the OT-715](easy-eu-ot715-applicability.md) and the [shared Easy-EU flash-read path](../../shared/alcatel-easy-eu-read-path-notes.md).
- [OT-715 serial baud factory byte](ot715-serial-baud.md).
- [OT-715 special keypad contacts](ot715-special-keys.md).

## Revision-scoped measurements and source evidence

These pages preserve dated boot/runtime measurements, primary firmware/manufacturer observations and acoustic comparisons. Host timings, historical defaults and source-specific test totals are evidence for those runs; they are not current performance guarantees. Later corrections are linked where they supersede older policies.

- [OT-715 startup measurement and work-rate search](ot715-boot-measurement.md).
- [W5200 regression evidence during OT-715 bring-up](ot715-bringup-regression.md).
- [OT-715 clock calibration: measured ratio and physical limits](ot715-clock-calibration-evidence.md).
- [OT-715 instruction observer throughput](ot715-host-performance.md).
- [CPython/PyPy headless startup comparison, 26 October 2026](ot715-cpython-pypy-startup.md).
- [IRQ-mask experiment reassessment, 29 October 2026](irq-mask-reassessment-2026-10-29.md): bounded Cow regression, controlled equivalence and host-monitoring limits.
- [IAL harmonic-family approximation](ot715-ial-waveform.md).
- [Original OT-715 boot with a local SIM](ot715-interactive-boot.md).
- [OT715 implicit melodic instrument selection](ot715-melodic-reset-selection.md).
- [Original audio-before-radio DSP startup](ot715-no-sim-dsp-startup.md).
- [OT715 ringtone acoustic field evidence, 8 October 2026](ot715-ringtone-field-evidence.md).
- [Original channel 9 note selection](ot715-rom-percussion-selection.md).
- [OT-715 startup service waits and host cost](ot715-startup-readiness.md).
- [OT-715 original VOX codec and independent decoder](ot715-vox-codec.md).
- [Native VOX retained-state validation](ot715-vox-validation.md).

## Historical investigations and handoffs

These are retained earlier checkpoints, not active next-step instructions. Pre-codec VOX rejection, paused ADC6 work, old battery-report substitutions and then-pending releases have been superseded where current status and the implemented-policy pages say so.

- [Historical ADC channel6 checkpoint](ot715-adc6-resume.md).
- [Games VOX, instrument and original DSP dependencies](ot715-game-audio-instruments.md).
- [Native Games audio investigation, 2026-10-07](ot715-game-audio-investigation.md).
- [Native Games sound resources](ot715-game-audio-resources.md).
- [Games audio investigation: pre-implementation baseline validation](ot715-game-audio-validation.md).
- [OT-715 initial bring-up history](ot715-initial-bringup-history.md).
- [OT-715 historical work handoffs](ot715-resume.md).
- [OT-715 chronological status history](ot715-status-history.md).
- [Recorded VOX playback boundary](ot715-vox-boundary.md).

[All phones](../../README.md) · [Shared emulator](../../shared/README.md).
