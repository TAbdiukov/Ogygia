# DSP patch configuration and separate execution boundary

**CONFIRMED:** `80310000` is PATCH1, not a shared command mailbox. The
[manufacturer Table5](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=41)
lists SHARE1/SHARE2 at `80300000/80320000` and PATCH1/PATCH2 at
`80310000/80330000`, with16-bit peripheral data width.

**CONFIRMED raw/runtime:** unlocked `081978DC` with nonzero argument loads four
table pointers through `081D31E4`. The live structure at `F824` points to
`0823342C/0823348C/082334EC/0823354C`. The routine writes four descriptors:
four halfwords at four-byte spacing,16bytes per descriptor, covering
`80310000..8031003C`. The first actual store at `081978FC` writes `4000`.
The descriptor data remains runtime firmware input and is not embedded in the
model. The final halfword at `80310100` is computed as
`(control[0]<<8)|(control[1]<<9)|control[2]|(control[3]<<1)`.
The live four control entries are1, producing `0303`. This nonzero-argument
branch performs no patch-register polling or DSP command acknowledgement.
Original reference `sub_197D10`, lines436277ff, supports the raw sequence.

The alternate zero-argument branch sends `1111` through `5000008A` and waits
for it to clear. That is a separate DSP execution/completion request, whose
essential response remains **UNKNOWN** and unsupported.

**CONFIRMED additional fresh-boot form:** `081D3270/3276/3280/3286` use STR,
not STRH, to initialize16 descriptors through `803100FC`. Each source is loaded
or explicitly reduced to16bits before its32-bit store. The initial component
mistakenly supported only the later four-descriptor halfword sequence; a fresh
native regression stopped at `081D3270` on word `4000@80310000`. The model now
accepts these zero-extended word fields, while refusing nonzero upper halves
and nonzero word stores to the control register.

`DSPPatchConfiguration` preserves the native65 word-spaced initialization
locations at `80310000..80310100`. All64 descriptor fields support the proved
zero-extended word writes; subsequent descriptor/control halfword writes retain
the high half of their existing word. Configuration readback is halfword-only
and requires a prior native write; no reset contents are invented. Address gaps
and neighboring registers remain unowned and diagnostic through the board.
The control retains only the four native enable-bit positions and never clears
itself or generates a DSP response. This is passive configuration retention;
DSP execution, patch application and boot completion are not implemented.

Validation:24 independent component cases pass, and a fresh configured unlocked
native bootstrap reaches its first authentic frame again. This corrects the
earlier word-store regression without claiming any DSP response.
