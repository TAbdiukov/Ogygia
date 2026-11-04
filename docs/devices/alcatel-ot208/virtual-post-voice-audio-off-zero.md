# Finite virtual post-voice audio-off zero

After the [real queued VAPDN25 output](vapdn-queued25-native-output.md),
the genuine native helper reads80500208 at `080D8EE8`. The actual prior
CPU zero establishes low5=`0`, with known mask001Fh and unknown maskFFE0h.
It does not establish a physical all-zero halfword. The complete pre-read
archive is `native-nosim-cancel-pre-low2-20261104-174100/`
`pre-native-analog-low2.ppst`, SHA256
`2752d2776178504e55b6368b94c5a1b3d14c7454e1c0be70bb452f332256a1cc`.

The raw instructions are `LDRH R1,[R1,#8]`, `CMP R1,0`, then `BNE`.
All2048 counterfactual reserved-bit assignments were checked in an isolated
original-code CPU. Only0000h takes `080D8EEE`; the other2047 values take
`080D8F02`. Confinement fails at this essential branch. The earlier known
nonzero13h/1Ch proofs cannot supply this read. MT6223C printed page311
documents only the five R/W AAPDN controls; the supplied family C
`sub_D8E10`, lines235633–235642, corroborates the conditional cleanup.

The explicit policy is `voice_audio_off_policy="virtual-post-voice-zero"`,
with intrinsic/default `strict`. It supplies exactly one deliberately
virtual full-zero sample to this genuine fresh request, under the user's
delegated bring-up decisions. This is a test convention selecting the native
zero branch, not a measurement, recovered reserved value, readiness response,
acknowledgement or physical completion. The existing001Fh/FFE0h authority
masks and all earlier budgets remain unchanged. No IRQ or extra clock tick
is generated.

`VirtualVoiceAudioOffZero` requires the actual native13/zero receipts,
validated queued25 producer/consumer, unchanged frame/task/queues/flags and
verified native code. The compact source view comes from the real primary
owner. Before queued25 exists, it delegates earlier contexts to their existing
owners. Its only retained input state is one `_request`, containing actual
registers/frame/code hashes, source identities and the observed input tick.
It neither reconstructs an earlier request age nor copies growing source
histories. Repeated input, damaged context or dropped source receipts reject.
Retained validation reads the owned records without rereading expired frames.

The selected isolated policy fixture executes the unchanged native H16
clock-gate command1000h to80000318 at `080D8EF2`, then stops **before** the
80400020 read at `080D8EF8`. The clock-gate command is software control,
not a board-off acknowledgement. No AFE operation readback, sample, DSP
result or physical route is provided by this policy. Normal selected-profile
save/load and installed native execution are separate integration gates.

## Installed selected-profile acceptance

The native run first confirms strict rejection with no supplied input. It
then loads a fresh copy of the original checkpoint, explicitly selects the
virtual policy and saves before execution. The unchanged CPU banks, RAM,
clocks, input history and earlier receipts roundtrip under that selected
profile. The one actual virtual read advances exactly one admission to
`080D8EEA`, CPU215908243/device610989067. Ordinary RAM and the001Fh/FFE0h
authority remain unchanged.

The next seven admissions execute the original H16 clock-gate write1000h
and stop before `080D8EF8`, CPU215908250/device610989074. The following
80400020 word remains authored1 and its physical read is still diagnostic.
All three archives in `native-nosim-virtual-audio-zero64-20261104-174500/`
restore exactly:

| Archive | SHA256 | Graph nodes |
|---|---|---:|
| `selected-before-input.ppst` | `4f86c128a9adb2b7f5cbf3e648f77ea2fa3edabf9389c111dd96607fdffb948c` | 24803 |
| `actual-selected-zero-input.ppst` | `861f4e67addbe70a88802f510ba3e32ec28c7adf367df39db4978179eeb0db49` | 24807 |
| `pre-native-afe-operation-read.ppst` | `9bed0eeeff46fbdbbe6fddbbc5288709ca3887f0dcaec0f9251e2cb7544e008b` | 24807 |

Source hashes do not change. No new contacts, native key callbacks, guest
patches or reconstructed history occur. The selected input receipt survives
ordinary load and cannot supply a second sample. At supported post-read
boundaries, the state adapter also rejects a deleted receipt, preventing
erasure of the finite budget. Future accepted AFE cleanup must retain and
join this same input receipt as its own source.

The32 component cases pass without skips, including all2048 divergent
counterfactuals. The initial exact core API group has46 passing cases
(component plus14 profile/migration checks). After adding the missing-budget
causal join, the final installed/API group has25 passes without skips
(11 installed plus the same14 profile/migration checks). These overlapping
groups are separate validation scopes. Home return and physical operation,
sound or connected speech remain unestablished here.
