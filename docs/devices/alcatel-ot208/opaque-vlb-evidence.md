# Guarded VLB masked echo with persistent unknown bit3

The unlocked native run reached halfword read `80400018` at `080D8D48`
after all45 discarded equalizer workaround reads completed. A prior native
store had requested8 at this address. The physical bit3 readback remains
UNKNOWN; this policy does not return that request as hardware state.

## Evidence and exact dependency

CONFIRMED raw unlocked instructions:

| PC | Operation |
| --- | --- |
| `080D8D48` | Load VLB halfword intoR0 throughR3=`80400018` |
| `080D8D4A/4C` | Load maskF7, then clear those bits fromR0 |
| `080D8D4E` | Echo R0 to the same VLB address |
| `080D8D50/52` | Load known literals intoR1 andR0 |
| `080D8D54` | Add40 to knownR1, overwriting NZCV |
| `080D8D56` | Next coefficient store, after opaque value/flags are dead |

The mask preserves bit3 and the upper byte; it clears the other low bits.
This is a same-address echo, not a complete discard at the store. Original
supporting C `sub_D8C8C`, lines235484ff, expresses it as `&=FF08`.
The fixed-revision manufacturer-family
[`afe2.c` AFE initialization](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/afe2.c#L2416)
contains the sameF7 clear. Neither establishes a physical bit3 value.

The [manufacturer AFE table, page248](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=248)
visually strikes out bit3's name, access/reset attributes and description.
Surviving PDF text extraction alone is insufficient evidence for that field.
Documented loopback controls0..2 and existing reserved-zero policy remain
separate from this unknown bit. The existing AFE model's knowledge maskFFF7
describes that bounded software policy, not a fully documented physical word.

CONFIRMED live frame: `SP=40007974`, saved native return `080E9601` at
`SP+36`, matching the40-byte push/local frame. The earlier equalizer return
at `SP+12` is stale and is not used for admission. R0 is `80400000`,
R2 is0 and R3 is the VLB address at the read.

## Explicit compatibility policy

`OpaqueAFEVLBControl` is disabled by default. When enabled, it admits only
the exact image/caller/frame/native-PC read, after one actual bit3 request and
all45 independently guarded coefficient reads have discarded their results.
Earlier fully known passive VLB reads delegate to the ordinary AFE model.

The sole representative is0. It travels under the common instruction/write
guard through the same-address masked echo. The Board callback records the
single partial update; the independent global write callback only verifies
that event. Either callback order is accepted, but duplicates, missing callbacks,
other writes or instruction/frame divergence stop diagnostically. The update
leaves the AFE knowledge maskFFF7 and unknown mask8 unchanged. It is not
counted as a full native zero overwrite, and generic later reads still trap.

R0's literal clobber alone is insufficient: the prior BIC's flags can depend
on the opaque bit. Release occurs only before `080D8D56`, when native execution
has produced R0=`7FFF`, R1=`80400040`, R2=0 and NZCV=`80000000`.
The address addition atD54 has discarded the uncertain flags. No opaque
register or flag then escapes, while bit3 remains unknown in the peripheral.

The exact composed-image SHA-256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Live helper/literals `080D8C9C..080D8E1F` must match the external image;
its SHA-256 is
`34c0bff1c39b4f0719d35fe4ac82cd2d8641b0ea1716e78d36e7b0ef5fac41a5`.
Caller `080E95F8..080E9603` has SHA-256
`c20d9417d7c374b2ab820aad2510f015b4917e6cecdd1da092e5305f9ea0803c`.

This policy supplies no physical0/8 readback, filter execution, calibration,
audio, readiness, completion or interrupt. It does not enable AFE operation.

## Validation

37 configured checks pass, including both callback orders, duplicate/missing
events, persistent unknown metadata, earlier passive-read delegation, strict
identity/caller/frame/state guards and final value/flag clobbers.
An external raw regression executes the actual tail for all16 low-nibble
inputs and16 initial NZCV combinations:256 executions share the exact PC
path and final register/flag state. Their sole store can differ only in the
same echoed unknown bit3 lane; known low controls are cleared.
A second external-image test runs the tail through the actual guard/AFE
callbacks and confirms that subsequent generic VLB readback stays diagnostic.
These are bounded-path checks, not evidence of a Home screen or key event.

Firmware, reference C and captures remain external. This component, its tests
and this evidence remain uncommitted under the user's milestone hold.
