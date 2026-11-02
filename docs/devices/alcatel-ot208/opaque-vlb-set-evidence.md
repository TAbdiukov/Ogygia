# Native MED VLB OR8 request with unknown physical bit3

**CONFIRMED runtime:** controlled continuation of
`cold-unlocked-native-sleep-20261102` reaches halfword read `80400018` at
`0818552A`, after70,550,060 CPU admissions. The native MED task has completed
one runtime pair of45-halfword coefficient copies. At the read, R0=`8043`,
R1=3, R2=`80400018`, R3=0, R4=0, R5=`2D`, R6=`58000220`, R7=`8330`,
SP=`27FF4`, LR=`0819CD1F` and CPSR=`20000033`.
The previously established AFE metadata is known maskFFF7, unknown mask8,
representative bus word0, one native request, one masked clear and no full
native zero overwrite. Physical bit3 remains **UNKNOWN**.

Addresses and offsets below are hexadecimal; counts are decimal.

## MCU coefficient input provenance

The live native source base `[8330]` is `62374`. Raw caller `0810BCD8` forms
`base+11A+5A*input_index` and `base+336+5A*output_index`. Actual sources
`6248E/626AA` establish index0 for both. Each90-byte RAM buffer uniquely
matches a clear block in the supplied composed unlocked image:

| RAM source | External STUDYPARA_ROM address/offset | SHA256,90 bytes |
| --- | --- | --- |
| `6248E` | `083F8334`, file offset334 | `48d169052869db2269a493734eb000f294996ab83f196eac6cfdbcf9c72efba8` |
| `626AA` | `083F8550`, file offset550 | `94d4dda99ba3d1da8559eae9b698a951b25f28c806290e22563af075e8b69003` |

The byte identity is **CONFIRMED**; by itself it does not trace every earlier
storage copy. Related-family
[`aud_speech.c`, lines466–503](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/media/audio/src/aud_speech.c#L466)
names the six45-halfword input/output FIR banks, calls
`L1SP_Write_Audio_Coefficients` and then enables the FIR request. Original
supporting C `sub_10B36C`, lines289252–257, and `sub_19D374`, lines441748–752,
corroborate the pointer formulas and helper call. Original `sub_185934`,
lines417482–514, corroborates both45-halfword stores and the subsequent OR8.
The executable raw image remains the authority. These are MCU-authored
coefficient inputs and requests, never evidence of a DSP computation or reply.

## Short convergence proof

| PC | Actual native operation |
| --- | --- |
| `0818552A` | LDRH R0 from VLB through R2 |
| `0818552C` | MOVS R1,8 |
| `0818552E` | ORRS R0,R1 |
| `08185530` | STRH R0 to the same VLB address |
| `08185532` | First post-store boundary, before POP |

Only bit3 is unknown under the existing AFE policy; all other lanes are known0.
Thus both legal read values0 and8 converge to the same MCU-authored8 at5530,
before any store. MOVS and ORRS establish N=Z=0 and preserve C/V; the actual
native context has C=1,V=0. The gate therefore requires R0=8, R1=8,
R2=`80400018`, NZCV=`20000000`, unchanged SP and all unrelated registers.
There is no need to carry an opaque value through either function return.
Unknown values in other15 lanes are outside this proof and remain diagnostic.

The manufacturer AFE table on page248 strikes out bit3's name/access/reset
description; see the [earlier partial-clear evidence](opaque-vlb-evidence.md).
The accepted request store does not establish a physical bit3 readback.
Known other lanes retain the already explicit passive/reserved-zero policy;
they are not newly inferred physical reset values.

## Default-off guarded component

`OpaqueAFEVLBSet` is disabled by default and supports this single observed MED
visit. Its exact-image/live-code guards cover the coefficient helper and four
native caller windows. Ordinary-memory guards check the saved returns at
SP+0C/+14/+24/+2C/+4C, the source base, helper admission flags and the real
TASK magic/name/entry/stack bounds. The completed runtime-copy owner must
report the actual first90 stores with matching frame, source/destination
addresses and hashes of current ordinary source RAM.

The exact native read receives representative0 only within this guard. The
Board callback owns the single `record_vlb_masked_set(value=8,pc=08185530)`
mutation. The independent global write callback corroborates it and cannot
mutate the owner. Both callback orders are accepted; duplicate/missing events,
unrelated writes, changed registers/code/source/frame or widened unknown masks
trap. Board preflight rejects an unrelated write before another device owner
can perform a side effect.

The owner retains bus request8, increments native requests1→2 and masked sets
0→1, and leaves masked clears1 and full zero overwrites0. The physical
knowledge mask staysFFF7/unknown8. Generic future reads stay diagnostic;
repeated requests are outside this single-use guard. No audio/filter execution,
physical readback, sample, calibration, result, completion or IRQ is supplied.

API:

```python
guard = OpaqueAFEVLBSet(external_firmware_data,
    memory_read=diagnostic_memory_read,
    afe_snapshot=board.afe.snapshot,
    runtime_copy_snapshot=runtime_audio_copy.snapshot,
    record_partial=board.afe.record_vlb_masked_set,
    word_known_mask=board.afe.word_known_mask,
    registers=cpu.reg, enabled=False)
```

`read_override`, `observe_instruction`, `write_override`,
`observe_guest_write`, `sequence_pending` and `snapshot` use the common bounded
control interface. A new guard starts with no issued request; no held-object
state or native request is inferred/replayed.

## Identity and validation

The composed external image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Live code/literal spans must match that image:

| Span | SHA256 |
| --- | --- |
| `081854DC+68` | `b04830368d460a55564f431b78d641e49cad4dc97906af1678fa1395fdcd50bf` |
| `0819CD18+8` | `2c995b9e1f1e125154d3e3cad0ea921c3e91c1824559a0f6dcf8ca8e6092b1ee` |
| `0810BCD8+48` | `e15e3630b56303e7650c2ace10d7d0dee8e9255b0d30b6ed4be080baebfe3bf7` |
| `081B6E44+3C` | `0529d5d31bb234189444ab220a99cd734ea7ce0f6dd892c9a7d605032967a887` |
| `0810B918+58` | `c2092709fb6c5de404303632541c4e53121f073ed4909626535c46413141bc99` |

All59 configured cases in `tests/test_ot208_opaque_vlb_set.py` pass. The raw
external-image proof executes both legal read values across all16 initial NZCV
combinations:32 executions converge before the store for each fixed C/V pair.
It does not claim that the native sequence overwrites C/V. Two additional
native-tail cases use the actual AFE owner, exercise both callback orders,
record one request each and prove that generic VLB readback still traps.
The combined new guard and earlier partial-clear checks pass96 cases.

**CONFIRMED subsequent controlled continuation:** the actual VLB read passes
the OR8 convergence, exact native store, Board-owned mutation, independent
global observation and post-store gate. At the later SecSi checkpoint in the
same run, the guard reports completed=True, sequence_pending=False,
board_store_mutated=True, global_store_observed=True and known_maskFFF7.
The AFE owner retains unknown mask8. No physical readback was learned.
That checkpoint stops at copied PC `00002A88`, reading an unconfigured SecSi
byte at offset10A, after73,969,508 CPU admissions and85,494,588 device ticks.
The displayed frame is still the original logo; this acceptance does not claim
a Home frame or key transition.

Firmware, reference inputs and captures remain
external. No staging or commits are made under the user's milestone hold.
