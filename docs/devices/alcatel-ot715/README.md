# Alcatel OT-715

Original raw ARMv4T firmware execution with a separate board model and explicitly guarded compatibility HLE.

Start with [current status](../../../OT715_STATUS.md). Factory-resource HLE is enabled by default for the supported image; strict bring-up remains available with `--no-factory-resource-fallback`. Add `--sim` for the built-in local test card. Cellular calls and radio service are outside current coverage.

## Start here

- [OT-715 host window](ot715-host-window.md).
- [Optional direct typing through original text-widget APIs](ot715-direct-typing.md).
- [Change language through the original phone menu](language-instructions.md).
- [Original OT-715 boot with a local SIM](ot715-interactive-boot.md).
- [Original no-SIM startup and guarded DSP transaction order](ot715-no-sim-dsp-startup.md).
- [OT-715 startup timing and performance](ot715-host-performance.md).
- [Host launch preflight and accumulated capture files](ot715-launch-preflight.md).
- [Fresh-reset service waits and startup clock artwork](ot715-startup-readiness.md).
- [Early peripheral starts and later native validation audit](ot715-early-start-audit.md).
- [Experimental guarded native IRQ-gate read filter](ot715-native-irq-gate-read-filter.md).
- [Elapsed CPU opportunities](ot715-elapsed-cpu-opportunities.md).
- [Run Run Run input starvation and held-C correction](ot715-game-responsiveness.md).
- [Film/Mozart tone lifetime, work allowance and host pacing](ot715-ringtone-pacing.md).
- [Ringtone field evidence and the 46-entry investigation status](ot715-ringtone-field-evidence.md).
- [Inferred melodic reset selection](ot715-melodic-reset-selection.md).
- [Original manufacturer and ROM channel 9 instrument selection](ot715-rom-percussion-selection.md).
- [ROM-selected kit synthesis and compact converter models](ot715-percussion-rendering.md).
- [IAL harmonic structure and shared pulse approximation](ot715-ial-waveform.md).
- [OT-715 Games and host-control runtime evidence](ot715-games-ui-progress.md).
- [Enable Cyberpoint game and start a match](ot715-cyberpoint.md).
- [Native VOX and Games playback, save states and validation](ot715-vox-playback.md).
- [Killer shooting and source-zero VOX clock ownership](ot715-vox-clock-callbacks.md).
- [Power-off after Killer Expo audio](ot715-game-exit-shutdown.md).
- [Power-off after Infrared and a completed C cue](ot715-infrared-shutdown.md).
- [Original VOX codec identification and independent decoder comparison](ot715-vox-codec.md).
- [Guarded original VOX resources and virtual-board parameters](ot715-vox-resources.md).
- [Native VOX active/cancelled state and PCM replay validation](ot715-vox-validation.md).
- [Earlier native Games audio investigation](ot715-game-audio-investigation.md).
- [OT-715 local test SIM controls](ot715-local-sim-controls.md).
- [Alcatel OT-715 bring-up evidence](ot715-bringup.md).
- [OT-715 special keypad contacts](ot715-special-keys.md).
- [OT-715 NOR, persistence and the missing resource tail](ot715-flash.md).
- [Native settings persistence candidates and restart verification](ot715-native-settings-persistence.md).
- [Repeatable native game and persistence validation](ot715-milestone-validation.md).

Shared controls use **F2** to save, **F3** to cycle five slots and **F4** to load. The phone contact previously bound to F2 is now **F10**; LG's right softkey/Back is **F11**. See [save states](../../shared/save-states.md) and [host preferences](../../shared/device-contracts.md). PC Numpad7 sends phone digit 1 by default; choose Original in Emulation to follow PC digit labels. **Screen and D-pad rotation** is enabled by default for OT-715, with rotation buttons below the screen and an initial angle of 0°. You can disable it in Emulation or with `--host-set rotation_controls=false`.

## Hardware and runtime evidence

- [OT-715 native action countdown](ot715-action-timer.md).
- [OT-715 bounded activation clock clients](ot715-activation-clock.md).
- [OT-715 channel6 virtual input](ot715-adc-channel6.md).
- [Paused next boundary: ADC channel6](ot715-adc6-resume.md).
- [OT-715 state-one analog control resources](ot715-analog-control.md).
- [Guarded analog delay resources 1117/1118](ot715-analog-delay.md).
- [OT-715 synthetic analog resources](ot715-analog-resources.md).
- [Coherent virtual factory data and native full-battery reporting](ot715-virtual-battery.md).
- [Native final DSP shutdown, power-off and host Reset](ot715-shutdown.md).
- [Deferred display timer130C and physical hash-key validation](ot715-display-timer-resource.md).
- [Analog startup flags (`1107`)](ot715-analog-startup-flags.md).
- [OT-715 UART banks and Infrared initialization](ot715-async-serial.md).
- [Native AT access through a localhost wired-serial bridge](ot715-infrared-at.md).
- [Native wired accessory, guarded virtual cable and AT attachment](ot715-serial-accessory.md).
- [OT-715 audio/output configuration](ot715-audio.md).
- [OT-715 startup sequence synthesis and reference comparison](ot715-startup-audio.md).
- [Native ringtone preview path, fixes and remaining sound boundaries](ot715-ringtone-previews.md).
- [Ding/Fanfar SEQ factory option fallback and state compatibility](ot715-seq-factory-flags.md).
- [Native volume refresh, resource1700 caller correction and state validation](ot715-sound-volume-update.md).
- [Ringtone resource inventory, IAL decoder and approximate instruments](ot715-ringtone-assets.md).
- [Native IAL tone-register playback and guarded factory compatibility](ot715-ial-tone.md).
- [Ringtone boundary transients and host edge smoothing](ot715-audio-edges.md).
- [Remaining live fade staircases and sample-level transitions](ot715-sample-transitions.md).
- [Ringtone host rendering, elapsed timing and queued output](ot715-melody-host-output.md).
- [Earlier recorded VOX transport and decoder-boundary investigation](ot715-vox-boundary.md).
- [OT-715 diagnostic sound decline and durable request logs](ot715-sound-diagnostics.md).
- [OT-715 original sequence fields and DSP tuning tables](ot715-sequence.md).
- [OT-715 C300 auxiliary serial configuration](ot715-aux-serial.md).
- [OT-715 asynchronous board ADC completion](ot715-board-adc-events.md).
- [OT-715 provisional output configuration flags](ot715-board-options.md).
- [W5200 regression evidence during OT-715 bring-up](ot715-bringup-regression.md).
- [OT-715 calendar and capacity resource policies](ot715-calendar-storage-resources.md).
- [OT-715 provisional clock resource data](ot715-clock-resources.md).
- [Native clock calibration and physical frequency limits](ot715-clock-calibration-evidence.md).
- [Startup measurement and bounded work-rate search](ot715-boot-measurement.md).
- [Acknowledged frame pacing and repeated startup artwork](ot715-elapsed-frame-boundary.md).
- [OT-715 disabled E2 comparator bank](ot715-comparators.md).
- [OT-715 bounded detection thresholds](ot715-detection-resources.md).
- [OT-715 display and input evidence](ot715-display-input.md).
- [OT-715 bounded DSP activation batch](ot715-dsp-activation.md).
- [Native DSP audio disable after SIM initialization](ot715-dsp-audio-disable.md).
- [No-SIM SOS/112 voice calibration and offline selector failure](ot715-emergency-audio.md).
- [Native held-C reset/unregister DSP transfer](ot715-dsp-radio-reset.md).
- [Virtual RF data, original tag22 join and native resource ownership](ot715-virtual-radio-profile.md).
- [OT-715 missing factory block1401](ot715-dsp-factory-block.md).
- [OT-715 bounded offline DSP mailbox](ot715-dsp-mailbox.md).
- [OT-715 bounded DSP resource setup and selector](ot715-dsp-resource-setup.md).
- [OT-715 startup stream stop and release](ot715-dsp-stream-stop.md).
- [OT-715 first stream-control DSP transfer](ot715-dsp-stream.md).
- [OT-715 offline DSP power and frame snapshots](ot715-dsp.md).
- [Default guarded factory-resource compatibility](ot715-factory-resources.md).
- [OT715 executable NOR bus integration](ot715-flash-bus.md).
- [OT-715 frame interrupt and native software timers](ot715-frame-timer.md).
- [OT-715 interrupt and timer evidence](ot715-interrupts.md).
- [OT-715 key-tone parameter resource](ot715-key-sound-resources.md).
- [OT-715 generated key-tone stream](ot715-key-sound-stream.md).
- [OT-715 immediate held-C cue and acoustic provenance](ot715-c-key-sound.md).
- [OT-715 four-range configuration bank](ot715-memory-ranges.md).
- [OT-715 configuration halfword 06000810](ot715-misc-control.md).
- [OT-715 offline radio sleep boundary](ot715-offline-radio-sleep.md).
- [Original tag31 directory reconnection](ot715-original-tag31.md).
- [Native IMEI source, packed factory identity and stability](ot715-imei.md).
- [Bounded two-level output profile: 1303 and 1304](ot715-output-resources.md).
- [Copied NOR helper's masked Thumb byte loads](ot715-packed-flash-bytes.md).
- [OT-715 panel resource `1A00`](ot715-panel-resources.md).
- [OT-715 power-idle request and hardware wake](ot715-power-idle.md).
- [OT-715 131A/B/C controller selectors](ot715-range-resources.md).
- [Native resource131D flags](ot715-resource-flags.md).
- [Original resource 5102/5103 zero-clear probe](ot715-resource-probe.md).
- [OT-715 work handoff](ot715-resume.md).
- [OT-715 task and scheduler milestone evidence](ot715-scheduler-observation.md).
- [OT-715 serial baud factory byte](ot715-serial-baud.md).
- [OT-715 synchronous serial FIFO](ot715-serial.md).
- [OT-715 SIM idle timer resources 1309 and 130A](ot715-sim-idle-resources.md).
- [OT-715 local SIM serial boundary](ot715-sim-serial.md).
- [OT-715 original SIM warning and input paths](ot715-sim-warning.md).
- [OT-715 startup sound cleanup parameter](ot715-sound-cleanup.md).
- [Evidence for the bounded startup sound endpoint](ot715-sound-endpoint.md).
- [Intermittent startup sound: stale action expiry and native callback registration](ot715-startup-sound-initialization.md).
- [OT-715 bounded missing sound parameters](ot715-sound-resources.md).
- [OT-715 startup key resource 130D](ot715-startup-key-resource.md).
- [OT-715 virtual power-key startup](ot715-startup-power.md).
- [OT-715 startup sound allocation follows native heap state](ot715-startup-stream-allocation.md).
- [OT-715 stream-task startup resources](ot715-stream-resources.md).
- [OT-715 system/reset and clock-control registers](ot715-system.md).
- [Guarded task configuration resources](ot715-task-resources.md).
- [Native UI key observation](ot715-ui-keys.md).
- [OT-715 native startup animation timing](ot715-ui-startup-timing.md).
- [OT-715 virtual CPU clock](ot715-virtual-clock.md).
- [Optional analog watcher resources](ot715-watcher-resources.md).

[All phones](../../README.md) · [Shared core](../../shared/README.md).
