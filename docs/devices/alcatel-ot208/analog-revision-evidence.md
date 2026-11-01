# Explicit virtual analog revision input

The physical handset's `80500004` analog revision value remains **UNKNOWN**.
`AnalogRevisionInput` supplies a value only when explicitly configured and only
to three verified native consumers in the exact supported external unlocked
image. Its general default `None` remains diagnostic. The user explicitly
approved virtual revision0 for the active unlocked profile; that input is
labelled in the CLI and diagnostics and does not identify the handset.

## Native consumers

| Unlocked halfword read PC | Original reference C function | Native use |
| --- | --- | --- |
| `080D8D6E` | `sub_D8C8C`, line 235542 | If `8C01`, set the low five AFE analog configuration bits to 15; otherwise clear them |
| `080EC38E` | `sub_EBE94`, lines 254692–254699 | If `8C01` or `8D00`, clear the low AFC analog configuration nibble |
| `08184372` | `sub_1840C0`, line 416195 | If `8C01`, select one audio configuration helper; otherwise use another |

**CONFIRMED raw:** these reads are Thumb `LDRH` instructions. Their live code
and associated base/revision/mask literals must match bytes copied from the
verified runtime image. The component checks the complete composed image hash
and then checks both live spans on every successful read. It reads only fixed
ordinary ROM extents and never patches guest state. Code and literal contents
remain external input. The component does not infer a revision from the presence
of a comparison branch or from a digital hardware-version register.

## Manufacturer and family evidence

The [MT6223 Rev2.10 manufacturer manual](https://d148k72crfmm2d.cloudfront.net/wp-content/uploads/2019/08/MT6223C.pdf)
maps the 16-bit MIXED block to `80500000` in Table 5 (page 41). Section 9.2
defines analog configuration registers starting at offset `0300`; it does not
provide an identity or reset value for offset `0004`. The digital `HW_VERSION`
at `80000000` is a separate register, so its documented reset does not establish
this analog input.

The external N65 family source is supporting evidence, with unverified phone
and release correspondence. At commit
`98370766a36fffb8b0dde1cc6dd144599ea184f6` of the public source mirror:

- [l1d_reg.h, line 1560](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L1560)
  names MIXED offset `0004` as `ACIF_AC_HW_VER`.
- [m12190.c, lines 1357–1374](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/m12190.c#L1357)
  labels `8C01` as C63216 and `8D00` as D63216. Its analogous AFC-nibble
  workaround is guarded for MT6228/MT6229-family targets, rather than MT6223.
- [drv_features_option.h, lines 355–363](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/interface/drv_def/drv_features_option.h#L355)
  selects a fixed ADC analog configuration for MT6223 without probing this ID.

These facts support the register's purpose and the meanings of legacy
workarounds. They establish neither the OT-208's physical analog revision nor
a default value for its emulator. The physical identities of the analog blocks
and their revision behavior therefore remain **UNKNOWN**.

## Boundary and checks

The API accepts `None` or an explicit unsigned halfword; there is no preferred
revision constant. An unknown caller, changed code/literal, incomplete memory
capture, write or wrong width stops diagnostically. Unrelated addresses remain
unowned. Diagnostics label a configured value as a virtual input and retain the
physical revision as unknown. No analog sample, calibration result, radio
response or completion status is produced.

Tests use independent synthetic inputs for explicit values, and an optional
`OT208_UNLOCKED_FIRMWARE` check validates the real external image and all three native
consumer spans. An explicit test value is not evidence of the handset's ID.
