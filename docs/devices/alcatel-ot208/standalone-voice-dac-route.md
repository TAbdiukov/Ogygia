# Standalone native voice-DAC24 request

The headset notification path reaches the same native voice-DAC configuration
producer as the no-SIM call path, without a MIDI stop or Wood start request.
The real [VAFEON1 and closed limiter](standalone-voice-limiter.md) are its
parents. This source is retained separately; no Stop, Tone, Wood or Sleep
receipt is fabricated.

The clean first-store state is
`native-headset-standalone-vapdn-pre-20261104-171400/pre-standalone-vapdn24.ppst`,
SHA256 `9831c180dc3c0779b87fb3aad5bec94575d6e72bbc50ce544f56f30d72700853`,
CPU209819801/device365871488. At0818425E the actual instruction is
`STRH R5,[R3,#C]`, R5=24h/R3=80500100. Its registered L1AUDIO task/frame
retains the queued80500208/13h item. AM is12h/0/4/4 and the register queue is6/5;
the pending item remains unconsumed. The previous standalone VoiceOn callback
and all queue words are retained, with the actual subsequent AM state12h.
This software state is not evidence of physical audio completion.

The supplied original C around416100–416165 follows the same path: select
80500204, enqueue80500208/13h, then write8050010C=24h. Matching-family
`l1audio/afe2.c` distinguishes immediate analog controls from delayed queue
commands. The primary MIXED010Ch table documents R/W bias, ADC/DAC and buffer
controls. This supports recording the CPU command, with physical power,
readback, speech, samples and IRQ/completion still unknown.

The passive owner accepts an explicit two-key source containing only the
actual VoiceAFE and limiter snapshots. Its conditional
`standalone_voice_source` proof has tag
`native-standalone-voice-dac-route-v1`, voice-request/limiter-source/limiter-ancestry
hashes and their evidence hash. The old seven-key MIDI-backed source and
receipt shapes remain unchanged. Actual task, code, complete frame, queue,
registers, clocks and pre-output analog hash remain in the captured route.
Historical validation uses owned records rather than an expired live frame.
Unrelated writes return before taking source snapshots.

The shared8050010C latch already has three real microphone-bias20h/20h/0
receipts. Its validator accepts the later24h only with this real, separately
validated route owner, shared backing and a route timestamp after the actual
bias clear. It keeps all three bias receipts unchanged. It also preserves the
older unissued-bias foreign-owner behavior.

The installed original instruction executes once, reaching08184260 at
CPU209819802/device365871489. Ordinary RAM, contacts, IRQs, old MIDI budgets,
the standalone limiter, analog FF/1Ch/zero/FF histories and pending13 queue are
unchanged. The complete110018-node archive restores exactly:
`native-headset-standalone-voice-dac24-20261104-171500/actual-standalone24.ppst`,
SHA256 `422b6fbd6226c9556079a369c670afd26ce0553c89c0421190ee0380d4ad7ffb`.
The immutable source is recorded in that run, with `source_changes=[]`.

Validation passed32 new component/isolation checks plus34 original route
checks,12 installed/archive/creator/foreign-owner checks, the nine older
unissued-bias foreign-owner checks and the11+11 existing24h/13h reassertion
checks, all configured with external evidence and zero skips. An initial new
installed-test fixture returned `None` because of test indentation; the corrected
test rerun leaves production unchanged. Separate unconfigured and wrong-directory
optional reassert runs are not passing evidence.

The no-contact continuation next stops at an unsupported native H16
80500104=8C0h write, PC081B34AC, CPU209819940/device365871627. This intervenes
before the queued13 output. The new standalone13 consumer and any analog
publication remain unsupported until that actual native boundary is captured;
the existing no-SIM13 path is unchanged. This milestone adds no external input,
MIDI budget, physical read authority, call connection or sound claim.
