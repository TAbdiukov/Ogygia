# OT-208 runtime evidence

The [operating guide](README.md) describes supported routes and configuration.
This page records the native observations that establish those routes and links
to the detailed evidence. Firmware, reference C, save states, captures and
runtime storage remain external. Executed instructions and raw binary evidence
take precedence over decompiler types and inferred control flow.

Guest instruction admissions and device ticks express emulator work and
timing. Physical frequency, signal values and undocumented register bits stay
unknown wherever the evidence does not establish them.

## Firmware and supported boot

<a name="input-and-evidence-policy"></a>
<a name="folder-and-original-7z-intake--2026-11-26"></a>
<a name="wired-at-and-raw-serial--2026-11-26"></a>
<a name="native-rtc-and-first-logo-transfer-boundary--2026-11-01"></a>
<a name="integrated-authentic-frame-acceptance--2026-11-01"></a>
<a name="newly-supplied-directory-and-explicit-unlocked-variant--2026-11-01"></a>

The original locked image and verified ALNL1 unlocked package both draw the
authentic 128 × 128 ALCATEL startup logo. On the locked image the native LCD
transfer runs at `0x081A300E` and the launcher retains the completed screen at
`0x081A3010`. On ALNL1 the equivalent PCs are `0x081A2AD2` and `0x081A2AD4`.
The 32,768-byte native RGB565 buffer has SHA-256
`00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885`.
The model accepts the observed single zero-control layer and checks the native
ROI, stride and source extent. [First frame](first-frame.md) · [ALNL1 variant](unlocked-variant.md)

The ALNL1 scatter directory and original `.7z` compose identical firmware
bytes, and a reset state saved with one form restores with the other. Hash
validation covers the archive, the scatter map and the five supplied sections.
Unprovided flash is modeled as erased. [Input identity and assembly](unlocked-variant.md#run-and-input-identity)

Normal locked boot reaches a mode-2 Security Engine word read at
`0x801700D0`, guest PC `0x080D6A4C`, after submitting encrypted verification
metadata. The ALNL1 metadata length exceeds the firmware's bound and the native
boot skips that request. Its own first cipher output is instead the mode-14
read at `0x080D68DC`. Both strict cases stop at their first enabled output.
The unlocked profile supplies the verified package's 514 `SECURE_RO` words
and uses a separate virtual encoding for firmware-created NVRAM records.
The original-image feature-bit experiment reaches an assertion because the
normal path requires that bit. The hardware cipher and authentic decrypted
original contents remain unknown. [Boot comparison](locked-unlocked-boot-report.md) · [Security Engine evidence](security-engine.md) · [Protected storage](nvram-evidence.md)

<a name="stateful-security-engine-boundary-and-explicit-compatibility-replay--2026-11-01"></a>
<a name="disproved-security-feature-policy-and-normal-bootstrap-requirement--2026-11-01"></a>
<a name="native-storage-continuation-and-exact-cipher-call-capture--2026-11-01"></a>
<a name="user-directed-scope-and-approved-unlocked-storage--2026-11-01"></a>

The native cipher-call observer records the exact wrapper, PC/LR/SP, raw mode,
direction, seed, source size and live digest. It reads bounded ordinary
memory. The digest describes the declared buffer at entry. An odd output
length has an observed two-word source-only trailer, including the original
221-word mode-2 call. ALNL1's 514-word mode-14 request has no such trailer.
[Native call evidence](security-engine.md#read-only-native-call-evidence)

## Native reset, remap and bootstrap

<a name="first-strict-execution--2026-11-01"></a>
<a name="native-reset-remap--2026-11-01"></a>
<a name="native-identity-check-and-copied-nor-probe--2026-11-01"></a>
<a name="native-nor-identification--2026-11-01"></a>
<a name="native-memory-and-clock-configuration--2026-11-01"></a>
<a name="native-main-bootstrap--2026-11-01"></a>
<a name="native-startup-downloads-gpio-and-lcd-arrival--2026-11-01"></a>
<a name="native-lcd-control-and-variant-straps--2026-11-01"></a>

- Reset bytes decode as little-endian ARM `B 0xB4`. Native vector loads and
  ARM BLX immediate at offset `0x1A4` establish little-endian execution and an
  ARMv5-or-later instruction requirement. The selectable ARM926 model is an
  emulator choice. The exact physical core remains unknown.
- The first native register access is a 32-bit read at `0x80010040`, PC
  `0xCC`. The original writes word `0x44004404` at `0x80010000/08`, then
  halfword 2 to `0x80010040`. It copies the reset-visible `0x40` and
  `0x174`-byte ranges before writing halfword 3. The emulator models control
  2 as writable high staging and control 3 as low RAM with the original high
  executable image. The mapping takes effect at the instruction boundary
  after the MMIO store completes.
- The native identity check reads halfwords at
  `0x80000008/0x80000000/0x8000F010`, accepts code `0x6223` with the tested
  flag clear and uses a diagnostic UART loop on mismatch. The configured
  identity, revision and flags are virtual inputs. The Security Engine
  initialization reads `0x801700C0` as a halfword at `0x080D695E` and
  writes the OR-with-`0xC00` as a word at `0x080D69B2`.
- The original copies `0x48` bytes from `0x08282564` to SRAM
  `0x400083F0`. The Thumb helper issues the halfword NOR query, then selects
  native callback `0x081CA440`. The selected callback retains words at
  `0x80010078/00/08/44/50`, ending at
  `0/44C94325/44C04324/EEEEFB80/03030107`. That native configuration does
  not establish physical flash timing. The final unlocked policy covers
  observed identification, program, erase and SecSi paths. Other accesses
  remain diagnostic. [NOR evidence](flash-evidence.md)
- The deterministic startup conversion follows the native H16 trigger and
  polls `0x8020021C & 2` before reading `0x80200228/24`. Its configured
  `0x300` result meets the later native `result - 651 < 299` predicate.
  Peripheral identity and physical conversion latency are unknown.
- Native I2C startup setup retains two observed halfword writes,
  `0x20@0x80070010` and `0x0002@0x80070048`. The transport and physical bus
  behavior remain outside these configuration writes.
- At native return `0x08001450`, the firmware has executed four nonempty
  ROM-to-RAM copies and five nonempty clears. The original's `0xBE4` clear
  has size zero and the `0x367C` clear has size `0x634`. Assertions check
  the bytes after the original instructions run.
- Startup writes a 16-channel configuration table and two passive DSP
  downloads. Original PCs `0x081D3480/348A` and `0x081D34CC/34D6` use
  sources `0x08233770/0x08234770`, respectively. Each stream contains
  exactly 1,023 words from indices 1–1,023. The original code reads word 0
  but overwrites it before the store. The endpoints retain ordered words
  and hashes. Physical DSP completion remains unknown.

[Bootstrap and original-image regressions](../../../tests/test_ot208_machine.py) · [Clock domains](clock-domain-evidence.md) · [DSP loading](dsp-patch-evidence.md)

## Interrupts, clocks and device requests

<a name="native-interrupt-controller-initialization--2026-11-01"></a>
<a name="native-instruction-timer-reset-controls-and-conversion-constraint--2026-11-01"></a>
<a name="native-power-on-contact-external-pins-and-uart-setup--2026-11-01"></a>
<a name="documented-periodic-timer-behavior--2026-11-01"></a>
<a name="approved-virtual-analog-inputs-and-native-idle--2026-11-02"></a>
<a name="corrected-clean-launch-reaches-mmi-fm-initialization"></a>
<a name="dsp-bit0-update-and-complete-first-fm-initialization-routine"></a>
<a name="timed-radio-parameter-writes-and-current-runtime-request-boundary"></a>

The native interrupt controller inverts its ROM mapping at `0x0822DBD8`
into RAM `0xE5D8` on the original image. The observed keypad logical source
8 maps to hardware 7, and GPT logical source 10 maps to hardware 9. Cause bit
`0x100` represents no eligible line. The native GPT handler uses bitmap EOI
at `0x8002002C`, which clears the selected active cause and preserves
unrelated lines. A sustained device level remains eligible until its
peripheral withdraws it. The reset mask, latched pulses and arbitration
order are emulator policy. [Interrupt routing](interrupt-routing-evidence.md) · [Timer state](timer-evidence.md)

Native GPT setup uses halfword prescalers, requires independent countdowns
and reloads the period on the documented boundary. Timing is attached to
guest instruction admissions or the modeled device clock as appropriate.
The native TDMA interrupt, idle-sleep, SIM and EMI paths retain their own
guarded contexts. Unrelated IRQs, unknown reserved bits and inferred DMA
data do not become inputs to supported paths. [TDMA](tdma-evidence.md) · [Native sleep and wake](idle-sleep-evidence.md) · [IRQ and EMI recovery](irq-emi-recovery-evidence.md)

The original firmware writes RTC calendar fields and signatures
`0xA357@0x80210050` and `0x67D2@0x80210054`. The cold power-on cause,
held matrix contact and display release are explicit board policies.
The original keymap pointer `0x42DD8` selects the ROM table at
`0x0823C34C`, with power marker 23 at index 40 matching physical contact 6.
This path establishes native boot and matrix mapping. Physical year base,
oscillator, debounce and strap levels remain unknown.
[Power-on timer](power-on-timer-evidence.md) · [RTC counter](rtc-counter-increment-evidence.md) · [Native input mapping](input-evidence.md)

Both UARTs complete native halfword initialization, including the enhanced
bank, divisor and ordinary register state. The observed initial LCR, IER and
divisor-low values are `3`, `0x13` and `7`. UART0 drives the original L4
AT parser. Wired AT startup waits for the identity table. UART1 uses native
RX delivery and polled TX, with its TX DMA path separate.
[Wired AT and raw serial](serial-interfaces.md) · [Receive IRQ](uart-native-receive-lookahead.md)

## Native tasking, receive and audio

<a name="unlocked-flash-identity-and-native-l1-dispatch--2026-11-02"></a>
<a name="analog-setup-and-explicitly-approved-revision-input--2026-11-02"></a>
<a name="native-digital-radio-control-output--2026-11-02"></a>
<a name="native-dsp-boot-control-exchange--2026-11-02"></a>
<a name="native-audio-configuration-and-discarded-reads--2026-11-02"></a>
<a name="native-audio-task-handoff-and-first-timed-interrupts--2026-11-02"></a>
<a name="cold-verification-through-the-initial-calibration-backup--2026-11-02"></a>
<a name="calibration-setup-and-a-new-mcu-request--2026-11-02"></a>
<a name="nominal-clocks-native-queue-exchange-and-debug-consumers--2026-11-02"></a>
<a name="approved-virtual-calibration-failure-and-guarded-cleanup--2026-11-02"></a>
<a name="approved-frame-control-input-and-actual-diagnostic-reuse--2026-11-02"></a>
<a name="masked-dsp-echo-and-auxiliary-adc-selection--2026-11-02"></a>
<a name="remaining-bounded-timing-groups"></a>
<a name="fresh-reset-verification-of-runtime-request-ownership--2026-11-03"></a>
<a name="extended-command-observer-and-essential-receive-result"></a>
<a name="approved-finite-receive-underflow-pass"></a>
<a name="approved-fresh-request-frame-input-reuse"></a>
<a name="second-mcu-request-batch-and-actual-deferred-consumer"></a>
<a name="frozen-complete-regression"></a>
<a name="approved-first-deferred-receive-triplet"></a>
<a name="prepared-identified-job-receive-test-continuation"></a>
<a name="approved-identified-job-continuation-reaches-the-first-credit-boundary"></a>
<a name="empty-credit-continuation-and-independent-cold-launch"></a>
<a name="guarded-bsi-output-passes-request549-exposes-bpi-count-assumption"></a>
<a name="second-scan-pass-and-actual-recurring-bpi-gap"></a>
<a name="native-post-logo-image-and-subsequent-med-output-boundary"></a>
<a name="fir-and-afe-pass-fresh-reproduction-of-overlapping-receive-bookkeeping"></a>
<a name="pending-afe-start-reaches-the-native-dsp-notification-output"></a>
<a name="native-audio-active-bookkeeping-changes-the-next-receive-callback"></a>
<a name="audio-transition-passes-actual-marker-omission-disproves-count-floor"></a>
<a name="marker-callback-consumed-natively-analog-audio-power-output-boundary"></a>
<a name="actual-first-sleep-playback-poll-new-reply-remains-disabled"></a>
<a name="single-virtual-playback-reply-separately-approved"></a>
<a name="fresh-causal-request-verified-approved-reply-and-animation-advancement"></a>
<a name="final-approved-receive-triplet-reaches-its-terminal-audio-context"></a>
<a name="first-audio-stop-service-prepared-real-request-observed-with-input-off"></a>
<a name="approved-bounded-stop-reaches-real-native-cleanup-and-state2"></a>
<a name="known-analog-control-bits-determine-one-branch-without-full-readback"></a>
<a name="native-partial-control-clear-and-second-keypad-tone-coefficient-copy"></a>
<a name="second-med-configuration-cycle-completes-before-operation-control-rmw"></a>
<a name="second-operation-echo-preserves-reserved-uncertainty-and-reaches-mcu838"></a>
<a name="second-mcu838-completes-a-distinct-keytone-idle-precondition-stays-strict"></a>
<a name="approved-first-keypad-tone-idle-input-reaches-the-queued-analog-zero-output"></a>
<a name="queued-zero-and-native-gain44-complete-a-third-analog-command-follows"></a>

The unlocked profile reaches native L1 dispatch, keypad-worker entry and
L4-to-MMI queue exchange. Request ownership is based on native stores and
consumer contexts. Virtual board and DSP/audio inputs are finite and
request-scoped. Unknown lanes remain guarded, and a retained or spent
request cannot authorize a fresh event. [Queue exchange](queue-evidence.md) · [DSP runtime requests](dsp-runtime-request-evidence.md) · [Receive epochs](receive-job-epochs.md)

Native audio completion is established from the firmware's own stop,
queue, analog-control and state transitions. The first bounded WT stop
consumes seven notifications, drains four buffers, emits control 3 and
VBI839, and reaches native software state 2. Known-zero SHERIF mask
`0x0003` remains distinct from the unknown upper 14 bits. Fresh stop and
tone cycles retain their own request identities through native queue wraps.
Host MIDI output uses approximate voices. Physical DSP and analog audio
behavior remain unknown. [First WT stop](virtual-wt-stop-service-proposal.md) · [Native software cleanup](native-audio-stop-runtime.md) · [Fresh audio cycles](request-audio-cycles.md) · [Host MIDI output](host-midi-audio.md)

<a name="cold-verification-and-deferred-slot-retirement"></a>

Deferred slot 3 aliases `0x50000110/116/118` stay distinct from earlier
MCU and boot owners. The native deferred consumer uses B0/B6/B8 plus
`0x20` bytes per slot. Any permitted receive input requires its own
observed epoch and context. A raw B0 value of `0x8000` wraps under native
signed arithmetic into the high-range branch, so it cannot represent a
simple minimum-power input. [Deferred receive ownership](virtual-deferred-receive-underflow-proposal.md) · [Native request and consumer guards](dsp-runtime-request-evidence.md)

## Native Home, local SIM and settings

<a name="shared-nts-test-sim-profile--2026-11-26"></a>
<a name="native-keypad-route-verified-down-waits-for-melody-stop"></a>
<a name="normal-profile-cold-boot-reaches-native-no-sim-standby"></a>
<a name="third-command-completes-a-native-star-event-visibly-enters-the-number-editor"></a>
<a name="first-full-reset-star-probe-exposes-an-alternate-pending-ff-order"></a>
<a name="complete-normal-profile-reset-reaches-the-native-visible-star-editor"></a>
<a name="window-star-succeeds-subsequent-f3-is-too-late-for-causal-acceptance"></a>
<a name="shared-ui-and-coherent-save-state-bring-up"></a>
<a name="accepted-coherent-warm-states-and-shared-window-star-button"></a>
<a name="second-audio-stop-resumed-from-genuine-states"></a>
<a name="approved-second-stop-reaches-native-ready-state"></a>
<a name="2026-11-03--sequential-native-1-then-a-fresh-end-stop"></a>
<a name="2026-11-03--third-native-cleanup-and-fourth-programming-request"></a>
<a name="2026-11-03--native-end-returns-to-home"></a>
<a name="static-leads-awaiting-native-arrival"></a>
<a name="native-imei-reusable-requests-and-saved-latch-correction--2026-11-03"></a>
<a name="warm-native-menus-and-language-selection--2026-11-04"></a>
<a name="native-test-sim-idle-and-bounded-host-costs--2026-11-04"></a>
<a name="sealed-first-cold-tone-and-pending-receive-joins--2026-11-04"></a>
<a name="cold-first-key-dispatch-and-retired-sim-wake-continuation"></a>
<a name="global-default-allow-hle-caller-policy"></a>
<a name="persisted-cold-star-and-second-retired-sim-status-loop"></a>
<a name="complete-cold-star-state-and-observed-sim-timer-causes"></a>
<a name="native-test-sim-star-through-packet-padding-and-evtena-checks"></a>
<a name="2026-11-19-wired-sos-route-changes-and-test-sim-attachment"></a>
<a name="2026-11-19-independent-wired-voiceon-after-the-test-sim-editor-stop"></a>
<a name="2026-11-19-test-sim-wired-send-audio-replacement"></a>
<a name="2026-11-19-test-sim-wired-send-release-and-native-select"></a>
<a name="2026-11-19-test-sim-wired-outgoing-sos-frame"></a>
<a name="2026-11-19-test-sim-wired-native-no-service-result"></a>
<a name="2026-11-19-test-sim-menus-and-first-games-blocker"></a>
<a name="2026-11-20-test-sim-native-game-startup"></a>
<a name="first-ok-from-cold-test-sim-standby"></a>

The ordinary unlocked profile reaches native no-SIM Home, enters the
number editor through a native Star contact and supports the observed
`*1`, End-to-Home and `*#06#` routes. Actual on-screen Star acceptance
and headless contact tests provide separate evidence. The IMEI route
renders the explicitly virtual identity from the active policy.
[No-SIM Home](no-sim-standby.md) · [Native Star](native-star-ui-transition.md) · [End-to-Home](native-end-home-return.md) · [Host input](shared-host-window.md)

The shared NTS card handles native ATR and 139 SIM commands during startup.
Native IDLE screen `11001/2AF9` renders Searching, with the same standby
pixels as the legacy TEST profile. The card's EF content, receive and
interrupt lineage, and completed-state rules retain their own evidence.
The native editor and local call/UI results depend on the tested SIM,
headset and speaker route. Physical radio or network registration remains
outside those observations. [NTS card selection](virtual-sim-card.md#shared-nts-profile-standby) · [Native TEST SIM standby](sim-native-standby.md) · [Native SIM Star](native-sim-star-transition.md) · [SOS coverage](sos-test-matrix.md)

Accepted native menu routes include language selection, settings, ringtone
preview, Games and Stopwatch for the documented input states.
English selection survives cold reset through the native storage path. The
Stopwatch path also observes completed late SIM STATUS reads and genuine
MED table refreshes during a playback cycle. The retired SIM fence and
playback receipts therefore qualify the actual later context. [Native menus](native-menu-settings.md) · [Stopwatch timing](performance.md) · [SIM retirement](retired-sim-gpt-irq-recovery.md)

<a name="clean-source-verification-through-the-second-activation-2026-11-02"></a>
<a name="first-bounded-retry-accepted-second-worker-assumption-disproved"></a>
<a name="native-sim-completion-and-twelve-fm-commands"></a>

In the no-response profile, each bounded SIM activation and shutdown requires
a fresh native request, deadline and cleanup. The second worker uses separate
RX then TX H16 retry clears when selector `0x67CFB` is zero. This produces
`0x0101 → 0x0100 → 0x0000` and native configurations `0x43/0x40/0x00`.
The finite extension completes three additional attempts. The unresponsive
FM policy separately observes native address extraction and all 84 failures
across twelve start-up writes. These are explicitly virtual input cases.
[SIM retry acceptance](virtual-sim-initial-retries-candidate.md) · [FM address and command evidence](fm-generic-id-address-evidence.md)

The released OK contact after cold TEST SIM standby reaches native callback
`0x0804A7F9` and renders the main grid at screen `0x0002`. Its RGB565 hash
`9e214749b17508f852d46171eb71d2b6e0c3a9e3f4393410b1d0bb693ec34d80`
matches the independently accepted main grid. The two-tick MED sleep guard
accepts the observed MMI_Base successor `0x2F548` when the timer-list owner,
head, reciprocal links and native kernel code agree. This retains the actual
timer topology in place of assuming a single fixed successor.

The TEST SIM wired outgoing UI consumes Send release and native SELECT with a
drained ring. The wired no-service frame retains the headset status and 143
native SIM transfers. Replaying contacts 18 and 24 queues the true LSK and RSK
edges without reaching their outgoing callbacks before that frame. The
no-input trace identifies the native radio failure directly. A local
connected-call peer and physical speech remain unverified.
[Wired TEST SIM evidence](native-sim-sos-outgoing.md) · [Native no-service and shutdown](sos-test-matrix.md)

With the local TEST SIM, F1 Race consumes a native Left press and release and
visibly moves the car. Copter with its native Audio setting off consumes 5-down
and 5-up, raises the helicopter and drains the ring. The Audio On path still
reaches the unsupported native H16 waveform read at `0x58000414`, PC
`0x081F7F76`. The no-key replay reaches that same read.
[Games and Audio setting evidence](native-menu-settings.md#native-gameplay-frames-with-the-test-sim)

## Persistence, shutdown and unresolved limits

<a name="native-cold-boot-and-shutdown-continuation--2026-11-04"></a>
<a name="native-interrupt-resumes-fm-and-sim-initialization--2026-11-04"></a>
<a name="registered-receive-callers-and-the-next-scan-window--2026-11-04"></a>
<a name="deferred-receive-original-credit-and-final-cleanup--2026-11-04"></a>
<a name="completed-sim-transfer-and-the-next-interrupt-fence--2026-11-04"></a>
<a name="separate-interrupt-and-shutdown-sim-paths--2026-11-04"></a>
<a name="post-shutdown-reboot-diagnostics--2026-11-04"></a>
<a name="persisted-cold-home-and-separate-reboot-tail--2026-11-04"></a>
<a name="prospective-test-sim-response-proof--2026-11-04"></a>
<a name="cold-key-player-and-post-shutdown-receive-receipts--2026-11-04"></a>
<a name="native-first-credit-and-post-shutdown-cold-home-lineage--2026-11-04"></a>
<a name="fully-cleaned-sim-idle-and-first-cold-keytone-wait--2026-11-04"></a>
<a name="ringtone-preview-fm-prompt-and-shutdown-replay"></a>
<a name="test-sim-stopwatch-and-late-background-work"></a>

Persistent unlocked boot reaches native Home from the documented seed and
the separately validated post-shutdown container. Native input after a cold
restore uses its actual allocated player and request lineage. Complete
save states retain machine state, storage, virtual input receipts and clocks.
[Cold boot](persistent-cold-boot-evidence.md) · [Cold Star archive](persisted-cold-star-archive.md) · [Complete state format](save-states.md)

The verified long-End sequence executes native audio shutdown, SIM
deactivation on the documented card route, NV/disk/FS returns and RTC
power-down stores. A virtual board cut then freezes the observed powered-off
state. The exact committed storage container boots to native Home. This is
acceptance for the documented route. Other shutdown sequences and physical
power-controller behavior remain open. [Native shutdown receipts](native-shutdown-lifecycle-receipts.md) · [Virtual power-off](virtual-rtc-power-off.md) · [Persisted reboot](post-shutdown-cold-home.md)

Retired SIM/DMA acceptance includes two additional native STATUS commands
after the 139-command startup sequence. The Stopwatch replay reaches 141
completed commands and the native IDLE discard at `0x40000ED0`. The W32
status at `0x40000E9A` is read before the H16 discard. Late frame ISR stores
can update the two native eight-halfword MED tables and the four-halfword
Sleep2 suffix while playback proof remains tied to the rest of the exact map
and the live wait token. The stopped-timer Wood request's byte 34 is an
observed nonzero `0xC4`, like the separately observed `0x2C` branch.
Physical DMA latency and analog values remain unknown.

Use the [feature evidence table](runtime-feature-milestones.md) for support
limits, the [boot comparison](locked-unlocked-boot-report.md#regression-evidence)
for the checked locked/unlocked regression result and
[performance measurements](performance.md) for specific accepted workloads.

## Related hardware and runtime evidence

- **Boot and timing.** [Clock controls](clock-control-evidence.md), [slow clock](slow-clock-evidence.md), [DMA idle state](dma-idle-evidence.md), [BPI prefix](dsp-runtime-bpi-prefix-evidence.md), [FM IRQ stack](fm-irq-spill-evidence.md), and [MMIO observation cache](mmio-register-observation-cache.md).
- **DSP and receive.** [DSP audio configuration](dsp-audio-configuration-evidence.md), [VLB profile and bridge](vlb-profile-reassert.md), [BFE setup](opaque-bfe-setup-evidence.md), [BFE backup](opaque-bfe-backup-evidence.md), [receive-job terminal audio](receive-job-terminal-audio-evidence.md), and [receive NVRAM caller](receive-nvram-caller-context.md).
- **Audio requests.** [Epoch states](audio-epoch-states.md), [cold WT allocation](cold-first-wt-allocation.md), [first WT write](first-wt-write-observer.md), [registered player](wt-cycle-registered-player.md), [second keytone sequence](second-keytone-initial-order.md), [initial zero](second-keytone-initial-zero.md), [initial FF](second-keytone-initial-ff.md), [cycle-three power output](keytone-cycle3-power-output-evidence.md), and [gain44](native-audio-gain44-evidence.md).
- **Audio cleanup and accessories.** [Second audio-off control](second-audio-off-control-evidence.md), [registered audio-off request](second-audio-off-registered-request.md), [second analog initialization](second-analog-initial-order.md), [third queued analog output](third-queued-analog-ff-evidence.md), [pending FF and VBI](pending-ff-second-vbi-evidence.md), [speakerphone route](no-sim-speakerphone-native.md), [standalone limiter](standalone-voice-limiter.md), and [limiter bit0](voice-limiter-bit0-confinement.md).
- **SIM controller.** [Retry configuration](sim-retry-configuration-evidence.md), [retry status](opaque-sim-retry-status-evidence.md), [deactivation probe](opaque-sim-deactivation-probe-evidence.md), [task frames](sim-native-task-frames.md), [later receives](sim-later-receive.md), [publication receipts](sim-t0-publication-receipts.md), and [bounded BCCH fixture](sim-bcch-fixture.md).
- **SIM DMA.** [CTIRQ enable bits](sim-dma-ctirq-enable-bits.md), [observed causes and retirement](sim-dma-observed-ctirq-causes.md), [IRQ recovery fence](sim-dma-irq-recovery-fence.md), and [native status scratch](sim-dma-native-status-scratch-registers.md).
- **Home and shutdown.** [Native Home route](home-lookahead.md), [headless Star](headless-star-transition-probe.md), [cold Home and pending-card fence](cold-home-validation.md), [long-End call chain](shutdown-lookahead.md), [executed shutdown](native-shutdown-progress.md), [SIM cleanup](sim-shutdown-cleanup-evidence.md), [SIM-off probe](shutdown-sim-off-probe.md), [first analog shutdown cycle](analog-shutdown-cycle-initial-order.md), and [analog shutdown output](analog-shutdown-output-cycle.md).
