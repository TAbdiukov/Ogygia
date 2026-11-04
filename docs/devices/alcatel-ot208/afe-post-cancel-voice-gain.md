# Native post-cancel VAG_CON1677 command

The speakerphone-on no-SIM native cancel path next writes the ordinary
80500100 voice gain-control latch. The clean pre-store archive is
`native-nosim-cancel-pre-gain61-20261104/pre-gain1677.ppst`, SHA256
`03d7ce88fe4693de47e267a006b90624cc56d204925ae1f1b079c9e592dfa6ab`,
CPU215750549/device610831373, PC08183EA0. The captured full24701-node state
restores exactly. No contacts or new policy inputs are introduced by this
continuation.

Actual08183E92–08183EA0 reads the software gain table, shifts the microphone
control16h into bits12:8, duplicates output control7 into77h, and executes
`STRH R2,[R5]`: R2=1677h/R5=80500100. The actual stack is40007964.
Supplied original C around415963 and matching-family `l1audio/afe2.c`
1622–1633 `UpdateVGain` corroborate the expression
`(mic_volume << 8) | amp_gain | (amp_gain << 4)`.

The primary MIXED0100h table documents VUPG and downlink PGA R/W control
fields. The command changes the software-requested input gain field from7
to16h and keeps the previous output-control77h. It is not a returned or
measured gain, physical dB assertion, ADC value, successful speech path,
sample, network reply or engine completion.

Only1677h is appended to the existing passive80500100 halfword latch's
accepted values. Original777h/reset behavior, exact H16 widths and diagnostic
unknown values/read semantics remain unchanged. No caller ACL, policy,
history field, audio result or virtual-input budget is added. Publisher
methods in the shared AFE file are untouched.

The98 configured checks pass without skips:11 new checks, including the real
one-instruction store and complete save/restore, plus87 original AFE checks.
Only the authored gain latch changes; ordinary RAM, previous route/analog and
stop histories, contacts and IRQs remain unchanged.
The external actual output archive is
`native-nosim-cancel-gain1677-20261104-172000/actual-gain1677.ppst`, SHA256
`b92b17e53007e6297deaee2b38765a959cd511e95536ad4bcf9e2393827d42a7`,
CPU215750550/device610831374. Its immutable source has no changes.

No-contact continuation next stops on the previously unsupported H16
80500208 read at08183F62, CPU215750595/device610831419. Native frame68
remains unchanged; a Home return has not yet been accepted. The existing
known low13h/unknown upper11 ancestry does not grant a different native
consumer a full physical read. Its instruction/dataflow proof is a separate
next slice.
