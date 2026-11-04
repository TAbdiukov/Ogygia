# Native VAC_CON1 resistor-routing request

The native [headset microphone selection](afe-headset-microphone-config.md)
next reaches the real H16 store80500108=C4h at081B34BC. Its complete pre-store
archive is
`native-headset-standalone-pre-vac1-v2-20261104-171700/pre-vac-con1-c4.ppst`,
SHA256 `4de9f0392a381a96ef2f30814622eab26440492394006ea132d51b992308000c`,
CPU209819943/device365871630. The immutable capture has no source changes,
new contacts, input values or reconstructed histories.

Actual081B34AE loads the previously authored84h through R2=80500108;
081B34B0 ORs40h and081B34B2 branches to the store. At081B34BC the original
instruction is `STRH R0,[R2]`, R0=C4h. The supplied original C's equivalent
`sub_1B3D58` around466896–466921 retains the same OR40h. Matching-family
`l1audio/afe2.c`1822–1845 calls this resistor-string configuration for the
headset input path. The primary MIXED0108h table documents this R/W field.
This identifies an authored configuration request, not physical resistor,
microphone, ADC, gain, audio or status evidence.

OnlyC4h is added to the existing80500108 passive halfword latch. The original
84h value remains supported; unknown values, byte/word accesses and an
unestablished reset word remain diagnostic. No actor history, policy, field,
caller restriction, interrupt or external-input credit is added. The actual
VAPDN24 source and pending80500208/13h item retain their original ownership.

The111 configured checks pass without skips:12 newC4 checks,12 microphone
configuration checks and87 original AFE checks. The actual STRH executes
once, changing only80500108, and its complete state restores exactly.
The native output archive is
`native-headset-standalone-vac1-to13-20261104-171800/actual-vac-con1-c4.ppst`,
SHA256 `fbe255489ea073db223ed5151d8fd138a8008894ae082a17a92f0d80940f11b0`,
CPU209819944/device365871631.

No-contact continuation reaches the genuine queued13 consumer at080D8EAA,
CPU209823310/device366029061. Its clean pre-store archive
`pre-standalone-queued13.ppst` in that run has SHA256
`d7c64a68e482184b67660bb2ad5eaef309baa4e036ec3224aed95d62d79b3d00`.
The native consumer cursor is now6/6, with the same pending item's local copy
and AM12h/0/4/4 retained. That13h has not executed or gained authority yet.
