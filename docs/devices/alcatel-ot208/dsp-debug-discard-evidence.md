# Disabled-trace DSP scalar discard

This component is **disabled by default** and wired only with the explicit
unlocked DSP boot peer. It supplies no DSP measurement, acknowledgement,
completion flag or physical reset value. Command7 measurements at `500000B0`,
`500000B6` and `500000B8` remain unsupported by this component. The separately
approved virtual failure inputs have their own explicit profile policy.

**CONFIRMED controlled continuation:** the cold-created nominal-clock machine
in `runs/cold-unlocked-debug-windows-20261102` completes this exact scalar
window after63-million-admission debug bring-up. It next reaches the native
slow-clock duration write at`0819C6CA`. Hot addition of the scalar guard is
controlled continuation evidence; a complete fresh run remains separate.

## Exact native evidence

**CONFIRMED raw:** the externally supplied ALNL1 unlocked image has composed
SHA256 `4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Its debug sampler begins at `080ED304`; the guarded `364`-byte region, including
its literal pool, has SHA256
`0a14e1b1c2122c3c3d264bcc80b62e2c2b0bb275520de6b37a1bff204a38a443`.
The original-image supporting C counterpart is `sub_ED180`, lines256184–185.
The C places the read inside the trace condition, but the actual native code
reads first, before testing that condition. The native instructions take
precedence:

| Native PC | Effect |
| --- | --- |
| `080ED5C6` | Load the known literal `58000160` into R0. |
| `080ED5C8` | Read H16 `58000172` into R0. |
| `080ED5CA` | Load known trace-byte address `5FA0` into R6. |
| `080ED5CC` | Shift R0 left30. |
| `080ED5CE` | Load the ordinary RAM trace byte into R1. |
| `080ED5D0` | Shift R0 right31, extracting original bit1. |
| `080ED5D2` | Compare known trace byte with1, replacing unknown flags. |
| `080ED5D4` | With trace byte0, branch to `080ED5E4`. |
| `080ED5E4` | Replace R0 with known AFC base literal `80240000`. |
| `080ED5E6` | Guard boundary before the next unrelated native read. |

There are eight executed native instructions from the H16 read through the
literal clobber, independent of the unknown H16. No memory store executes.
At the guard boundary R0=`80240000`, R1=0, R6=`5FA0`, NZCV=`80000000`; all
other registers retain their entry values. The physical word, its producer and
the meaning of bit1 remain **UNKNOWN**.

The live copied caller at `400017F0` must equal the external image's `0827DD80`
through the next40hex bytes; its SHA256 is
`097c33feada5c57663ce0a88bb032a33e67fce5bdb47536ef732f1df37d95eaf`.
The ARM veneer at `40004864` must equal the12-byte source at `08280DF4`, SHA256
`63864d5fd7e165c69bb6924e2f41b41b91a33e297e766bd697a3a7c0caea38f8`.
The saved return addresses at SP+`1C` and SP+`34` must remain `4000182B` and
`0819A267`. All provenance reads stay within bounded ordinary RAM/ROM.

## Narrow compatibility policy

**EMULATOR POLICY:** `OpaqueDSPDebugDiscard` may introduce representative0 only
for the first exact H16 read at `080ED5C8` by default, when authoritative SHERIF metadata
reports that `58000172` has no known bits. A fully known MCU-authored word
delegates to ordinary SHERIF; a partially known word remains diagnostic.
The exact verified unlocked input, unchanged helper/literals/caller, native
register/frame context, active known-MCU SHERIF, trace byte0 and empty native
diagnostic queue are prerequisites.

The common instruction gate admits only the seven following native instructions
and the final boundary check. Any changed path, context register, trace guard or
write traps before release. The final known register and flags clobbers must be
observed. No value is written into SHERIF, no known mask changes, and no RAM
taint is necessary because the scalar has no surviving architectural use.
There is no exception for another caller.

`configure_repeated_reads(enabled=True)` is a separate, default-disabled option
for later invocations of this same store-free path. It requires the prior
scalar/flags discard to have completed and repeats every image, live-code,
copied caller/veneer, current frame, register, trace-byte, empty-queue and
authoritative SHERIF mask check. Each invocation captures its current frame and
entry registers, then must pass the same eight-PC gate before another can be
admitted. The option cannot change during a pending sequence and does not reset
earlier evidence. Calling it without an argument disables future repeated
admissions. A fully known MCU-authored word still delegates to SHERIF, and a
partially known word still traps. The actual repeat stop was captured at
63,149,523 admissions in`cold-unlocked-frame-input-20261102`. The option is
now selected with the active virtual-frame-input profile. Controlled
continuation completes its second eight-instruction discard and reaches the
separate masked A4 echo read at40002D00. These observations do not establish
whole-frame or GUI acceptance.

Snapshots retain the original `issued` and
`discarded_register_and_flags_verified` fields. The latter describes the most
recent admitted sequence. Separate `admitted_reads` and `completed_discards`
counts preserve the number of requests and verified clobbers; the option is
reported as `repeated_reads_enabled`. No repetition changes word knowledge or
claims an additional DSP result.

This is a nonessential-read proof, not an implementation of the DSP field.
It does not establish a physical value, process a DSP algorithm or change the
strict result-mailbox policies.

## Validation

`tests/test_ot208_opaque_dsp_debug_discard.py` contains70 passing configured
checks. The native evidence test executes all65,536 H16 inputs using the external
image, with arbitrary initial R1 and flags, and verifies one identical final
architectural state with no guest writes. A second native test executes the
representative path through the actual guard, including three consecutive
invocations with different current frames and entry registers after explicit
repeat opt-in. The remaining checks reject
wrong widths, partial knowledge, changed helper/literals/caller/frame/context,
trace or queue changes, missing clobbers, repeated reads without the option,
repeat-configuration changes while a scalar is live and unexpected stores.
Fresh code/frame/trace/knowledge failures are tested again after one completed
read, and an IRQ during a later scalar tail remains diagnostic. The default
disabled model remains disabled even if its repeat option is configured.
No reference instruction bytes or firmware input are stored in these tests.
