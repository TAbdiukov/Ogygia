# OT-208 runtime discoveries

Device findings and confidence are maintained in
[the OT-208 evidence](../docs/devices/alcatel-ot208/runtime-discoveries.md).
This requested reconnaissance entry point is retained alongside the repository's
device-owned documentation structure.

## Intake — 2026-11-01

- CONFIRMED: external firmware is 4 MiB, SHA-256
  `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`.
- CONFIRMED: supplied scanner was rerun against the original image and C export.
- CONFIRMED: prepared C copy adds a policy preamble and differs from original C;
  this is not a different firmware image.
- UNKNOWN: CPU revision, chipset, RTOS, physical memory map, LCD and keys.
- Runtime execution has not yet been used to promote any platform hypothesis.

## Accepted startup frame — 2026-11-01

The original image now produces its authentic 128x128 ALCATEL logo through
native LCD transfer and integrated PNG/raw capture. See
[first-frame acceptance](../docs/devices/alcatel-ot208/first-frame.md) for the
command, exact source/frame hashes, assertions and limits. Native key-event/UI
transition acceptance remains open; the strict continuation stops at the
Security Engine rather than fabricating transformed output.

## Explicit unlocked continuation — 2026-11-01

The newly supplied directory matches the earlier unlocked package. Its explicit
hash-guarded scatter profile now executes its own bootstrap/logo and801 native
volatile NOR program halfwords, then requests enabled mode14 decryption. The
original image retains its separate mode2 boundary. See
[native continuation and cipher-call evidence](../docs/devices/alcatel-ot208/runtime-discoveries.md#native-storage-continuation-and-exact-cipher-call-capture--2026-11-01).

Disproved hypotheses: the alternate folder adds original-chip outputs; its
placeholder signature block avoids all later cipher use; an odd requested mode
can enable passthrough despite native code clearing DIS. Actual call inputs,
source digests and zero returned output words are retained without reading
device outputs. Native key/frame-transition acceptance remains open.
