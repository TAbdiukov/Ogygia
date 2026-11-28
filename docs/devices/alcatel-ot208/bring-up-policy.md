# OT-208 bring-up policy

Keep the recognized locked image at its native startup logo and show that
support limit during a normal launch. Preserve the evidence and regressions
for that image. Continue executable development on the external ALNL1 unlocked
package. Validate firmware-generated UI and native request paths for `*#06#`,
the local test SIM, audio, host interfaces, durable storage, and virtual
shutdown. See [launch and validation](README.md),
[runtime milestones](runtime-feature-milestones.md), and
[shared window behavior](shared-host-window.md).

## Compatibility and validation

- Keep virtual replies explicitly labelled and scoped to evidenced native
  requests. Under the delegated bring-up choices, record each selected policy,
  its evidence, its guard, and its input budget. Keep intrinsic defaults strict
  and leave essential unknown MMIO, DSP, and RF behavior diagnostic. Preserve
  access widths and let native tasks, queues, handlers, and assertions execute.
- Apply [default-allow HLE caller access](hle-access.md) to implemented services.
  Deny a caller only through an explicit blacklist entry backed by demonstrated
  misuse. Continue to validate service arguments, extents, ownership, and native
  transport. Caller access is independent of MMIO and virtual-input guards.
- Prefer reusable request protocols with a separate owner and finite budget for
  each fresh native epoch. Prove freshness from actual stores and native events.
  Retain earlier receipts and spent budgets across saves. Restore CPU, memory,
  device clocks, and request and ownership histories together. Rebuild host
  callbacks and native hooks. Reject incomplete or incompatible archives. A
  diagnostic RAM dump or JSON export cannot restore missing request history.
  See [request-scoped audio](request-audio-cycles.md) and
  [complete save states](save-states.md).
- Verify local test SIM data, host audio, persistence, and interfaces through
  their native request and transport paths and the resulting firmware behavior.
  Treat cellular service, physical DSP accuracy, subscriber secrets, and the chip
  cipher as outside these virtual policies. See [local SIM profiles](virtual-sim-card.md),
  [host audio](host-midi-audio.md), [serial interfaces](serial-interfaces.md),
  [durable storage](persistent-storage.md), and [shutdown](virtual-rtc-power-off.md).
- Consult [OT-756 optimization evidence](../alcatel-ot756/startup-optimizations.md)
  for applicable performance techniques. Measure comparable runs and preserve
  guest timing, diagnostics, access widths, and complete save-state histories.
  See [OT-208 measurements](performance.md).

## Profile input limits

The [launch guide](README.md#run-and-configuration) describes profile selection.
The linked evidence gives the exact guards for the following input families.

- **Provisioning and protected storage.** Supply the exact clear SECRO from the
  unlocked package and reversibly encode firmware-created records under the
  selected policy. Keep unknown or imported ciphertext unsupported. The
  virtual OTP marker supplies one byte `FF` at logical offset `0A` to its
  verified consumer. [Protected records](nvram-evidence.md),
  [OTP marker](virtual-otp-marker-candidate.md)
- **Analog identity, calibration, and ADC.** Virtual revision `0` is limited
  to verified identity readers. The initial DSP command `7` gets one
  out-of-range test input selecting native failure. Battery and temperature
  channels `6` and `0` get raw `684` and `294` only after fresh native timing
  requests. Native default conversions give about 3.802 V and 25.025 °C.
  [Analog identity](analog-revision-evidence.md),
  [calibration failure](virtual-calibration-failure-candidate.md),
  [ADC](virtual-auxadc-candidate.md)
- **Frame control.** The virtual input requires the native request, caller,
  code, frame, and state. Verified reuse requires a distinct accepted CPU store
  and a fresh unconsumed request. [Initial input](virtual-frame-marker-candidate.md),
  [verified reuse](frame-control-heartbeat-evidence.md)
- **SIM absent at cold start.** The bounded no-card path supplies one initial
  command readback and timed no-response event, then two shutdown readbacks
  and one timed shutdown event. The separate retry policy covers three further
  pairs, each with fresh commands, one no-response and one shutdown event, and
  verified native cleanup. Retain absolute counters. Card data belongs to the
  separate local SIM policy. [No response](virtual-sim-no-atr-candidate.md),
  [shutdown](virtual-sim-deactivation-candidate.md),
  [retries](virtual-sim-initial-retries-candidate.md)
- **FM address probes.** A virtual non-acknowledgment requires native waveform
  and GPIO direction/output history. The limit is seven attempts per verified
  legacy request and six for the separate generic ID probe after legacy startup.
  [Legacy probes](gpio46-serial-evidence.md),
  [generic ID](fm-generic-id-address-evidence.md)
- **DSP receive underflow.** Keep separate owners for the nine immediate zero
  halfwords for slots `0` to `2`, the deferred slot `3` zero triplet, and the
  continuation for requests `5` to `2740` of job `444CC` (at most 2,736 more
  triplets). Preserve command, queue, channel/gain, and timing provenance. Native
  conversion and queue work continue with the DSP commands pending. Diagnose
  terminal callbacks outside the guarded context. [Immediate](virtual-receive-underflow-proposal.md),
  [deferred](virtual-deferred-receive-underflow-proposal.md),
  [job continuation](virtual-receive-job-underflow-proposal.md)
- **Playback and keypad audio.** The initial virtual reply `2` requires the
  fresh native MED request and first wait. Each evidenced WT stop owner has
  at most seven source `31` notifications and 42 ordered H16 reads, including
  six control `2` values followed by one ending-token-guarded control `0`.
  Each Wood_mid start owner supplies one guarded idle `0` and one start `2`
  after its fresh MCU `1` store, authored poll, and native `Sleep2` call and
  return. Earlier budgets remain spent. [Initial reply](virtual-initial-playback-ack-candidate.md),
  [first stop](virtual-wt-stop-service-proposal.md),
  [second stop](virtual-second-wt-stop-proposal.md),
  [third stop](third-wt-stop-evidence.md),
  [first start](virtual-keytone-start-proposal.md),
  [second start](second-keytone-audio-start-evidence.md),
  [third start](virtual-keytone-cycle-proposal.md)
- **Voice and preview cleanup.** `voice_audio_off_policy=virtual-post-voice-zero`
  supplies one full-zero read after the verified native voice zero and queued
  VAPDN25. The optional `virtual-preview-end-idle` supplies one full-zero read
  after native MED `1574`, queued H16 zero, and a matching MMI or IDLE task and
  frame. Preserve each cleanup's own receipts and the `001F` known / `FFE0`
  unknown analog masks. The native AFE clear follows the preview input.
  [Post-voice read](virtual-post-voice-audio-off-zero.md),
  [preview end](host-midi-audio.md#incoming-ringtone-preview-and-back)
