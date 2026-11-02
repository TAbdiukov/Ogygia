# Pending native AFE audio-start request

## Confirmed request and its limits

The unlocked firmware writes halfword1 to `80400020` at `081845A2`. This is
MCU output, not a recovered DSP response. `AFEPendingAudioStart` captures this
single request and its immediate configuration tail. Its intrinsic default is
disabled. It does not implement the audio engine, physical reset, samples,
periodic DSP servicing, interrupt delivery or playback acknowledgement.

**CONFIRMED primary:** MT6223 Rev2.10, printed page249, describes
`AFE_AMCU_CON0.AAFEON[0]` as R/W with reset0. Setting it starts audio operation,
issues a synchronous reset and enables periodic audio interrupts at one-sixth
the sampling frequency; clearing stops interrupt generation. No self-clear,
W1C, ready or completion property is specified. The table was visually checked
alongside the unstruck R/W configuration fields of `AFE_AMCU_CON1`.

**CONFIRMED primary:** printed page256 describes DSP audio data servicing,
including six samples written by the DSP per interrupt and the dependence on
sampling rate and bypass selection. The CIRQ source table on printed pages69–70
does not establish a direct AFE-to-MCU interrupt source. Physical DSP execution
and any later DSP-to-MCU interrupt protocol remain **UNKNOWN**; this owner emits
neither DSP nor MCU interrupts.

## Binary and C evidence

The complete external checkpoint is
`runs/cold-unlocked-bounded-gaps-20261103/pending-audio-to-afe-start-checkpoint`
under the external OT-208 artifact directory. Its diagnostic SHA256 is
`02cc4be355182e222840a961097e63e3264eb51217fb3108757e7c7ab9b4bf6a`.
It contains matching low RAM, SRAM and trace. The older capture labelled
`afe-bypass-to-next-receive-checkpoint` is invalid and is not used here.

At CPU184997295/device199311951 the pending native store has `R0=0`,
`R1=80400020`, `R2=R3=1`, `R4=0`, `R5=2`, `R6=R7=64`,
`SP=40005C14`, `LR=08184B37`. The prior operation word is0; configuration
`80400024` is the previously authored900. Voice operation remains0. All2220
captured receive commands remain pending; the already approved receive provider
has supplied6633 words. Frames3 and native-key count0 are unchanged evidence,
not Home or key acceptance.

**CONFIRMED raw:** `0818458C..081845B2` clears ordinary byte `45B78`, requests
the existing power gate through `1000@80000328`, reads audio operation0, ORs1
and writes it at `081845A2`. It then reads `80400024` at `081845A4`, retains
all but its low two frequency bits, adds the native argument's low two bits0,
and writes unchanged900 at `081845B0`. It returns to `08184B36` without
polling operation completion. The original supplied C `sub_D9148`, around
lines235777–235788, and the matching family `afe2.c` `AFE_TurnOnAudioClock`,
lines792–797, corroborate these operations. The raw native order governs.

**CONFIRMED raw/capture:** caller `08184AF8` consumes packed request `00020040`
through callback `08184AF9`. The ordinary audio queue has producer1/consumer1;
its first entry retains that callback and packed request. `080D9740..080D977C`
increments the CPU queue consumer before invoking the callback. Thus queue
consumption does not establish hardware completion. The callback's saved
dispatcher return at `SP+24` is `080D977F`. Its saved manager register at
`SP+14` is `45BAC`; unrelated stale stack locals and interrupted registers
are not used as provenance.

The immediately preceding [native FIR copy](dsp-upsample-fir-copy-evidence.md)
has sixteen complete, ordered MCU halfword outputs. The request owner checks
that actual history, including every address, width, source-derived value,
index and store PC; no coefficient table is embedded in the repository.

## Bounded implementation

`AFEPendingAudioStart(image, backing_dict, memory_read=..., registers=...,
fir_snapshot=..., enabled=False)` requires the exact externally loaded unlocked
image. It checks live helper/caller/dispatcher/enqueue bytes against that image,
the actual consumed request packet, saved callback frame, relevant operands,
the prior known-off controls, configuration900 and completed FIR-copy history.
It accepts only the halfword1 at `081845A2`.

The shared `AFEConfiguration` backing word becomes the actual authored1.
This is explicitly a pending request, never physical readback or known-off0.
Consequently existing off-state guards cannot accept further IIR/path activity
under a false idle assumption. The passive owner also refuses an overwrite of
this pending operation word, so a later zero cannot silently become a stop.

The same request token admits exactly one retained-configuration read at
`081845A4`, then one unchanged900 write at `081845B0`. Both recheck live code,
queue/frame/operands, FIR history and the pending operation word. Failed guards
do not consume the token or change backing state. The read supplies only the
already established R/W configuration; it supplies no operation state. The
request remains pending after the reassert.

Every later audio-operation read, stop, restart or repeated configuration
sequence is diagnostic. Disabling capture after a request retains those
retirement guards. Other ports delegate to their existing owners. The Board
must route this owner before generic passive AFE handling. Strict/default
construction supplies no new acceptance.

## Downstream essential boundary

**CONFIRMED raw/C:** MED later sets playback control `5800041C` to1 at
`08188108` and polls it for2 at `08188112..08188116`, with native sleep2 and a
bounded assertion path. The original supplied `sub_1883F0`, around
lines420301ff, corroborates that acknowledgement dependency. This owner does
not manufacture response2, complete any DSP command or suppress the assertion.
Whether this MED wait prevents further MMI/Home work remains **UNKNOWN** until
the unchanged runtime reaches it; earlier MMI message send yielded to a
higher-priority receiver rather than establishing a DSP wait.

## Validation

The component suite covers strict defaults, exact types/widths/PC/order,
relevant registers and packet/caller/code/FIR provenance, failed-token
atomicity, duplicate or missing follow-up operations, disabled pending guards,
unknown operation readback, future stop/restart and passive off-state rejection.
An external regression runs the complete unchanged native helper, including
its existing power output and initial operation read0, through request1,
configuration read900/reassert900 and return to `08184B36`. It verifies the
shared operation word remains1 and all captured DSP requests stay pending.

External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_AFE_START_CHECKPOINT`; absent evidence skips rather than passes.
The new component/native suite passes85 checks; combined with the existing
26 native bypass/configuration checks it passes111 with zero skips. This
validates request capture and strict boundaries, not engine execution,
playback, Home or a physical-key transition.
The unchanged AFE configuration, opaque guard integration and VLB masked-set
suites separately pass120 checks with zero skips, including the exhaustive
coefficient-discard check. In total these disjoint runs pass231 checks.

Three Machine integration checks additionally prove real callback/backing
bindings, strict profiles and the native request/read/reassert/return through
Board routing, preserving all2220 pending commands and IRQ/memory state.
The root combined AFE component/Board union passes234 checks with no skips or
deselections in16.17 seconds. Compilation and explicit whitespace checks pass.

The request packet's arguments remain raw2/0040 in the guards. Matching supplied
family `am.h` names them `ASP_TYPE_MELODY_16K` and `ASP_FS_32K`; `dspsyn.c`
passes those constants to `AM_AudioPlaybackOn`. Thus0040 is an encoded sampling
selection, not volume64 or a physical frequency measurement.
