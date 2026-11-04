# Native voice-DAC route requests during the pending start

After the real [AAC_CON1240 selection](afe-audio-buffer-route.md), the native
AFE task has enqueued80500208=13h and is about to write8050010C=24h.
The complete pre-store archive is
`native-nosim-sos-buffer-to-vapdn-20261104-164100/pre-vapdn.ppst`, SHA256
`68a2814deeaa341c30c03fdfcb3e977cc7c812929eb547e2ecd05dd973ff283e`,
CPU206931204/device470671488. The actual producer/consumer is23/22;
slot2 contains80500208/13h. All route flags are zero. No queue value is
replaced with an older FF convention.

At0818425E the original instruction is `STRH R5,[R3,#C]`, with R5=24h
and R3=80500100. The registered L1AUDIO task and saved event frame retain
the local queued item80500208/13h. Supplied original C around416087 onward
and matching-family `l1audio/afe2.c` distinguish this voice-DAC source from
the headset microphone-bias20h route. The primary manual identifies MIXED010C
as voice analog power control;24h requests its bias and DAC fields. It is a
CPU request, with no physical power, ADC, sampling or speech result supplied.

The separate passive owner captures this native24h request and retains the
fresh Wood request/first-SleepCall, completed first-FIR/MED/operation/838,
stopped-player/independent-tone history and VAFEON/opaque-limiter receipts.
Its getter binds the originally captured tone request, rather than rebasing
to whichever audio epoch is current later. Unrelated traffic returns before
building source snapshots or reading CPU state.

The prepared queued13h consumer uses the original queue writer and copied
native local item. Only an actual subsequent H16 store at080D8EAA may append
its dedicated authority receipt. Original shutdown and zero/FF ledgers remain
untouched; only documented low5 control bits are retained as representative13h,
known mask1Fh and unknown maskFFE0h. Neither port receives a physical readback
value, IRQ, ready flag, sample or DSP result.

The34 component checks pass without skips. They include the original24h STRH
executed in isolation with captured native metadata, early-filter checks,
changed frame/code/source/width negatives and preservation of all old authority
records. The consumer13h positive fixture is explicitly synthetic software
metadata until the installed native continuation reaches it. Later-authority
metadata/representative changes preserve the old receipt and uncertainty;
historical validation does not reread an expired frame or reconstruct an old
whole snapshot from current mutable authority.

These leaf checks do not claim installed24h/13h execution or complete-state
acceptance for the new owner. The fresh start reply2 is still unused; native
Sleep2 return, outgoing SOS, connected speech, speakerphone and headset
acceptance remain distinct milestones.
