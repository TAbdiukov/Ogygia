# Native frame-control progress check

**CONFIRMED runtime:** the unlocked continuation reaches the real firmware
assertion at `0819748A`, entering assertion routine `081D3EAC` with LR
`0819748F`, source `l1\l1d\m12160.c`, line3912. This occurs at63,148,764
instruction admissions in `cold-unlocked-debug-windows-20261102`, after the
bounded calibration-failure/restore continuation. No assertion was bypassed.
The retained image is still the startup logo; Home and a host-key UI transition
remain unaccepted.

"Heartbeat" is a descriptive label for this frame-progress check, not a proven
hardware register name. Addresses, offsets, literal values and spans below are
hexadecimal; source lines and instruction counts are decimal.

## MCU producer and essential consumer

**CONFIRMED copied native producer:** `400032AE` loads R0=1 and `400032B0`
stores that exact halfword to `50000232`. The preceding read at `40003292`
is covered only by the existing
[bounded nonessential marker guard](opaque-frame-marker-evidence.md).
The native overwrite establishes a fully known MCU-authored word1 in
`KnownMCUSherif`; the earlier opaque representative does not become a persistent
DSP value. Original C `sub_27F89C`, lines600907–600911, corroborates the store.

**CONFIRMED raw consumer:** routine `08197418` uses `LDRSH` at `0819741E`
to read the exact halfword at `50000232`. Its control flow is:

- Value1234 returns after an optional debug callback.
- Value0 returns without the assertion.
- Any other nonzero value reaches the context test at `08197454`.
  With bit0 of ordinary RAM halfword `B9E36` clear, it invokes assertion3912
  at `0819748A`. Setting that context bit would suppress this assertion, but
  the emulator does not write it.

The optional debug bytes are `5FA0/5FA1`. In the actual capture both are0,
the context halfword `B9E36` is0, and the SHERIF word retains the native store1.
This matches the observed assertion. Original reference C `sub_197788`,
lines435955–435984, supports the consumer; raw code and the actual run establish
the current path. This is an essential consumer and is outside the earlier
discarded-marker guard.

The full consumer span `08197418+98`, including all required literals through
`081974AF`, has SHA256
`30822799d72fb9bf75974893e66ea886c2423d0a5074e54fb266db42e7041cf5`.
Its literal base is50000220, the access displacement is12, and the accepted
magic literal is1234. The external unlocked ROM SHA256 is
`bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9`.

## What is known about the other writer

**CONFIRMED source scope:** the supplied decompiler C's only explicit store to
`50000232` is the MCU store1 above. The other direct references are the two
native consumers. No MCU clear or1234 producer has been established. This is a
bounded search result, not proof that every computed-address writer is absent.

**STRONG INFERENCE:** another execution context normally changes this shared
frame-control word between the MCU store and later progress check. DSP software
is a plausible producer because this path schedules DSP TDMA activity, but
the exact writer, word name and transition semantics remain **UNKNOWN**.
The [manufacturer section7.1, page259](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=259)
states that DTIRQ triggers the DSP to read shared commands for the current
frame. It does not define `50000232`, select0 versus1234, or give an update
deadline for this word. Its software-defined halfword index119 within the
observed50000000 window is an address calculation, not an identified symbol.

The matching public family source snapshot contains hardware/shared-bank
definitions but no supplied `m12160.c` implementation or established field
definition for this word. A bounded C/H/INC/ASM/S search found no relevant
literal50000232, DPRAM index119/281 or named heartbeat/frame-done symbol.
Targeted public searches for the exact literal and source assertion likewise
established no field-specific producer contract. These are search results,
not proof that such a producer or document does not exist. A generic SHERIF
bank definition does not supply contents or an acknowledgement algorithm.
Public-symbol research remains open.

The prior hypothesis that helper `080EA954` cleared this marker was separately
[disproved by raw execution](opaque-frame-marker-evidence.md#disproved-preceding-clear-hypothesis):
its clears target `50000210..21E`, not this word. That failed hypothesis cannot
justify a zero response here.

## Model boundary and verification

The MCU-authored request/marker1 can be retained and counted without DSP
execution. That behavior already exists in the known-MCU SHERIF owner.
A request-only virtual peer extension could record the same outstanding store;
it could not satisfy this consumer without adding an output transition.

**Unsupported:** clearing the word, writing1234, toggling the context bypass
bit, skipping the assertion or forcing a return. Values0 and1234 are accepted
by the CPU guard, but acceptance alone is not evidence of which producer should
write either value or when. No DSP acknowledgement, processing completion,
measurement, IRQ or new shared-memory reset is supplied by this investigation.

The independent external-image regression
`tests/test_ot208_native_frame_handshake.py` executes the real MCU store into
the authoritative known-word owner, then executes this real consumer and
observes the actual assertion arguments. Isolated comparison cases exercise
the accepted values/context branch to characterize the original code; none
enables an alternate live value or compatibility policy. Further runtime
continuation requires new evidence for a real producer or an explicitly
defined separate compatibility policy, not an inferred success response.

Validation: all five native-handshake checks pass with the supplied external
unlocked image. Together with the known-MCU SHERIF and existing opaque-marker
suites,164 checks pass. These checks preserve the essential assertion for the
real MCU-authored1; the comparison inputs are isolated test fixtures.

The [native power-on timer](power-on-timer-evidence.md) is still pending at the
current checkpoint. Its future queue/NVRAM/MMI route is separate from this
essential frame-control boundary. The assertion itself neither proves a radio
measurement failed nor establishes that the timer requires radio readiness.
