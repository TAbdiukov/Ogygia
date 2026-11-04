# Native headset microphone configuration latch

After the [standalone voice-DAC24 request](standalone-voice-dac-route.md),
native execution next writes80500104=8C0h. The clean pre-store archive is
`native-headset-standalone-pre-gain-20261104-171600/pre-standalone-gain8c0.ppst`,
SHA256 `97cd6d3f67c53ed8c6087c73cc69c6b87bf08b4f75b248062b45d20affa94a84`,
CPU209819939/device365871626, PC081B34AC. Complete-state comparison preserves
110019 nodes exactly and the recorded immutable source has no changes.
Despite the capture's historical `gain` filename, this register is VAC_CON0,
an analog-circuit configuration register, not a returned gain measurement.

Actual code081B347C–081B34BE reads the previously authored40h from80500104,
masks it with307Fh, adds0880h and executes `STRH R0,[R4,#4]` at081B34AC.
R0=8C0h/R4=80500100. The supplied original C's equivalent `sub_1B3D58`
around466896–466921 has that expression. Matching-family `l1audio/afe2.c`
1822–1845 describes the0880h selection as headset-microphone routing in its
analog-die-specific configuration helper. This identifies the native command;
it does not establish a physical analog-die revision or electrical result.

The primary manual's MIXED0104h table documents R/W VCFG, VDSEND and VCALI
configuration fields. This command selects VCFG bits while retaining the
previous40h control; the VCALI low5 bits remain zero. No calibration result,
ADC measurement, audio sample, engine status or IRQ is supplied.

The model adds only8C0h to the existing passive halfword latch's accepted
values. Existing40h/4Fh/reset behavior, exact H16 width, diagnostic unknown
values and other register ownership remain unchanged. This implemented
ordinary configuration is available to every caller; there is no caller ACL,
new policy, source receipt, persistent field or input budget.

The99 configured checks pass without skips:12 new checks, including the
actual native instruction and complete save/restore, plus87 existing AFE
checks. The instruction changes only the authored VAC_CON0 latch. Ordinary
RAM, the pending13 queue, route/limiter/voice/analog receipts, contacts and IRQs
remain unchanged. Three following original instructions read80500108=84h,
OR40h, and reach the next STRH at081B34BC with R0=C4h. That following output
is still diagnostic in this slice; the queued13 consumer has not yet arrived.

The separate clean following boundary is
`native-headset-standalone-pre-vac1-v2-20261104-171700/pre-vac-con1-c4.ppst`,
SHA256 `4de9f0392a381a96ef2f30814622eab26440492394006ea132d51b992308000c`,
CPU209819943/device365871630. It is saved before that STRH, without accepting C4h.
