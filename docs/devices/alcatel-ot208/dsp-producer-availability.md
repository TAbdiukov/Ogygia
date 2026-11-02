# Availability of the DSP calibration producer

The current evidence does **not** establish the DSP command7 implementation
or its physical measurement results. This is a producer-availability finding,
not permission to supply zero, old patch bytes, a guessed error code or a
calibration result. No runtime policy is changed by this document.

## Primary hardware facts

These are **CONFIRMED document facts** from the manufacturer MT6223
Rev2.10 datasheet. Applying every undocumented internal detail to the exact
selected device would require additional evidence; the observed register
interfaces corroborate the family, but a filename alone does not identify a
DSP instruction set or silicon revision.

- [Page13](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=13)
  describes two DSP cores handling modem algorithms and advanced audio, with
  accompanying memory and controllers. Page14 shows separate patch/trap units.
- [Page271](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=271)
  documents DSPROMPD controls for on-chip DSP CM-ROM pages0–5 and PM-ROM
  pages6–10. It also describes wake-up timing for that ROM. This establishes
  physical baseline ROM; it does not provide its bytes or command dispatcher.
- [Page259](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=259)
  describes DTIRQ causing the DSP to read shared commands for current-frame
  activities. MCU CTIRQ1/2 are separate timing signals.
- [Page225](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=225)
  describes BFE conversion between mixed-signal I/Q paths and DSP data.
  [Page232](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=232)
  explains ADC channel dumps to the DSP, including bypass/filter selection.
  Firmware and coefficients alone do not establish those physical ADC samples.

## What the supplied external image actually provides

**CONFIRMED raw/runtime:** there is more DSP-related input than44 patch
records. The selected unlocked image has48 patch-table slots at
`0823342C/0823348C/082334EC/0823354C`. Four are selected for the later hardware
patch setup, and44 are serialized by the native software loader; the tables
include disabled/zero entries. The record upload and its causal virtual boot
acknowledgements do not establish execution of the patched instructions.

Native bootstrap also transfers two additional streams. With native arguments
bank0, address`3C00`, count`400`, helpers select source entries1..1023 from
the4KiB containers at`0823360C` and`0823460C`. Their first word is written to
`6000F000/6800F000` and remaining words to`60310000/68310000`. The two streams
contain1023 architectural32-bit stores each; their data is padded to24bits.
These bytes remain external input. The emulator currently records the writes
without decoding or executing them. Original C `sub_1D3354`, lines500868–
500900, and helpers at lines500905–500965 support the native transfer shape.

Family [IDMA definitions](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L559)
name `60000000/60100000/60200000` IDMA_CM0/IDMA_PM0/IDMA_DM0 and expose
corresponding second-core banks. The header does **not** expand CM/PM/DM.
In particular, the earlier expansion of PM as "program memory" was not
supported and is withdrawn. The24-bit shape of patch fields is supported by
the same header's low16/high8
[patch-register definitions](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L1445).
Neither fact identifies a DSP ISA.

**UNKNOWN:** whether command7's producer is wholly in baseline ROM, partly
patched, or present within one of the opaque transferred code/data payloads.
No complete selected-device DSP ROM image, decoded command dispatcher or
command7 algorithm has been identified. The five explicit scatter sections
are application ROM, customer pack, study parameters, jump table and secure
data; none is identified as a DSP mask-ROM dump. This does not prove that no
relevant code can exist inside an unidentified binary data block.

The examined public N65 family checkout at commit
`98370766a36fffb8b0dde1cc6dd144599ea184f6` contains dynamic-download
[declarations](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/dsp_ram/dsp_dll.h)
and a prebuilt MT6225 DSP-download library with audio modules. No selected
MT6223 command7 dispatcher or applicable measurement implementation was
identified there. That different-part library is supporting evidence only;
it is not substituted for the supplied runtime image.

## Command7 output remains an essential unknown

**CONFIRMED native consumer:** initial setup writes command7 to`5000008A`
at`080EBC20`, then0 to`58000038` at`080EBC28`. The next-state callback reads
`500000B0/B6/B8` at`080EB408/EB410/EB414` and treats them as numeric
measurement inputs. Previously retained MCU patch-staging bytes at those
locations do not establish a new DSP response. A request changes their
provenance interpretation; old data cannot stand in for measured output.

No documented command7 failure/error response was found in the supplied
analysis/C, the inspected family sources or the cited manufacturer register
documentation. This is a bounded negative finding, not a claim that hardware
can never report an error. No special numeric sample can be selected as an
error response without further evidence.

Even identifying the producer algorithm would leave its analog/ADC inputs
unestablished: the supplied image and current captures contain no physical
ADC sample trace for this request. A future executable solution needs an
identified producer and input model, or authenticated request/result evidence.
An explicitly defined virtual input policy would be a separate compatibility
choice, not a recovered physical measurement. DSP ISA, physical ROM contents,
command7 algorithm and physical samples therefore remain **UNKNOWN**.

Validation for this finding was read-only inspection of external inputs,
native access paths, public family artifacts and primary documentation.
No firmware/reference payload was added to the source tree and no runtime
response was enabled. Changes remain uncommitted under the milestone freeze.
