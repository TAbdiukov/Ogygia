# ALNL1 native startup and Home

<a name="unlocked-startup-route-toward-home"></a>

The bundled unlocked profile completes all five native animation frames and
reaches no-SIM Home, screen `0x36E5` with “Plaats SIM”, Opties and SOS. The
ready checkpoint requires the native softkey registrations and released key
ring. Internal Star opens the native number editor. Native `*1` and released
End continue to Home under the scoped fresh-audio request policies. The
shared-window on-screen Star path also reaches the native editor.
[No-SIM standby](no-sim-standby.md) · [Ready checkpoint](no-sim-ready-checkpoint.md) · [Star editor](native-star-ui-transition.md) · [End to Home](native-end-home-return.md)

## Native startup dependencies

<a name="current-executed-state-2026-11-03"></a>
<a name="historical-look-ahead-earlier-on-2026-11-03"></a>
<a name="executed-checkpoint"></a>
<a name="what-fm-means"></a>
<a name="static-route-after-the-final-fm-probe"></a>
<a name="candidate-first-idle-screen-path"></a>

The observed startup completes the guarded absence path for the optional FM
broadcast tuner, followed by the generic chip-ID probe and both native MMI
initialization stages. The FM inputs are virtual non-acknowledgments at verified
address phases. Their completion establishes the firmware's behavior with an
unresponsive tuner. Station selection, tuner registers and FM audio remain
outside that policy. [FM GPIO evidence](gpio46-serial-evidence.md) · [Generic ID probe](fm-generic-id-address-evidence.md)

The executed MMI stages contain 15 and 20 direct calls respectively, including
native settings and file operations. After native RTC and ordinary-state calls,
the observed branch at `0x08031F7A` enters `0x080685FC`. This path reads the
selected image setting (NVRAM ID `0x37`), uses native graphics callbacks and
installs screen/timer state. The first transfers on this path draw the animation,
while native screen identity and registered handlers establish the later Home
milestone. [Native animation](post-logo-animation.md)

## Native audio and receive ownership

<a name="earlier-mmi-observer-and-asynchronous-audio-evidence"></a>
<a name="earlier-observer-targets-and-remaining-acceptance"></a>
<a name="concrete-next-l1-epochs"></a>
<a name="runtime-progression-at-the-first-scan-credit-boundary"></a>
<a name="identified-receive-jobs-completion-path"></a>

The first idle-image routine sends a native MED message and returns through
the queue path. The saved MMI stack separately shows message `0x0A55`,
callback `0x08052D64` and an NVRAM read of LID `0x00D8`, record 1, at
buffer `0x46520` with length `0x100`. That native receive wait on queue
`0x2815C` belongs to UI/settings work. The playback poll belongs to MED's
separate request path. Its native request `1`, wait and virtual reply `2`
have their own proof. [First playback request](virtual-initial-playback-ack-candidate.md)

Home can render while L1 receive work remains pending. The firmware's normal
conversion and queue bookkeeping consume the selected virtual words. Each
immediate or deferred batch and subsequent job requires its own observed
producer history. A stale result slot or reused callback cannot provide new
input credit. [Receive job epochs](receive-job-epochs.md) · [Persisted cold Home evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home)

## Remaining scope and evidence

<a name="remaining-work-and-acceptance-risks"></a>
<a name="evidence-scope"></a>

Complete-state tests retain the native requests and device histories across
warm continuation. The separate post-shutdown run starts from a fresh reset
and uses durable storage to reach no-SIM Home. Local TEST SIM Idle/Searching
and supported native menu paths have their own acceptance. Physical keyboard
sequences, cellular network operation and unmodeled DSP/RF outputs retain
their documented limits. [Complete states](save-states.md) · [Post-shutdown cold Home](post-shutdown-cold-home.md) · [Runtime milestones](runtime-feature-milestones.md)

The startup and task observations come from the external ALNL1 image and
complete checkpoints. The original C export corroborates native control flow
where the code agrees. Image-specific runtime addresses come from the selected
binary and capture.
