# Native VAFEON request capture

The first observed native voice-operation request can now be retained without
pretending to implement a voice engine. The control word records the MCU's
request. No synchronous reset completion, 8kHz interrupt, sample, speech,
microphone result or physical audio output is supplied.

## Source and actual boundary

The external ALNL1 image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The genuine pre-store archive is
`runs/native-nosim-sos-pending-tone-pre-voice-20261104-161700/pre-voice.ppst`,
SHA256 `8a7574c7e22b5318897f4f91af57ad5be9c2cce78bf3161f52e308065fe80108`,
CPU206907332/device470189149. Its earlier native configuration operation
completed `900 OR 3C -> 93C`, and the fresh WT stop's seven notifications/42
reads and original cleanup had executed. The queued Yes contact had not yet
produced another UI callback; the comfort tone originated with the SOS prompt.
This request is not attributed to a call connection.

Raw helper `080D918C` reads the known passive voice control at `080D919C`,
sets bit0, and reaches original H16 store `080D91A2` with R0=1, R1=1 and
R2=`80400000`. That store was still unexecuted in the archive. The component
checks the original read/OR/store code, actual store registers, bounded stack,
previously authored zero and device clock before retaining the MCU word1.
It records the current return identity without a caller whitelist.

Manufacturer MT6223 Rev2.10 section6.2, printed page247, identifies
`80400000` as `AFE_VMCU_CON0`: VAFEON bit0 is R/W, reset0. Setting it requests
voice operation, including reset and periodic8kHz interrupts. Those engine
effects remain unimplemented. The manual is retained externally as
`research/MT6223C-primary-layout.txt`, lines13019 onward.

**Corrected look-ahead:** the immediate following literal at `080D91BC` is
`580003B6`, not analog power control `8050010C`. Instructions `080D91A6/A8/AA`
read that DSP shared word, OR1 and store it. This component supplies no value
for that read. Analog OUT0/BIAS requests require their own actual observations;
the separate headset mic-bias path is not enabled by this capture.

## Policy and retained ownership

`VoiceAFERequests` is intrinsically disabled. Enabled capture owns only the
first exact VAFEON1 store. Startup zero writes delegate to the existing passive
AFE owner. After capture, another stop/reassertion or operation read remains
diagnostic. The shared backing word1 is explicitly an authored request, not a
physical readback or completion indication.

The constructor declares only `enabled`, shared `backing` and the complete
`_voice_requests` list as model data. The external image and memory/register/
clock callbacks are host resources. No future analog records, request ages,
input credit or completion fields are invented. Snapshot copies are detached;
normal state validation requires a complete matching request if the shared
voice control is active. Machine/state integration and actual continuation
from the genuine archive are owned separately.

## Validation

With `OT208_UNLOCKED_FIRMWARE` set to the external unlocked package:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_voice_afe_requests.py
```

All26 focused cases pass with no skips. They cover atomic argument/source
failures, detached snapshots, retained-state corruption, startup delegation and
strict future read/stop behavior. One isolated positive CPU fixture executes
the original STRH and checks exactly one write, the resulting PC and absence of
a swallowed native hook exception. Its operands are an explicit unit fixture;
this is not a full-machine or SOS-call acceptance claim. Both changed Python
files compile. Actual native request execution and the next boundary must be
recorded separately.

The installed Machine now executes the genuine pending-tone STRH from the
complete pre-store archive. It records one request atCPU206907333/device470189150,
advances toD91A4, preserves ordinary RAM/SRAM, IRQ state and all earlier audio
budgets, and normally restores with exact graph equality. The29-case immutable
Machine/component gate passes with no skips (`checked-voice-core-v3-20261104`).
The initial migration needed a fresh-owner-only configuration alias rebind;
serialized split aliases remain rejected. A fixture timestamp was corrected to
the actual accepted MMIO tick. Both earlier failures remain in external logs.

The external `voice-request.ppst` archive has SHA256
`37261a717273d57bb96222d71d0c61715ee4d50d128952dd25e6e7d5872b32e9`.
The next native read atD91A6 targets unknown SHERIF580003B6. It supplies no
evidence of a physical limiter value or voice-engine completion.
